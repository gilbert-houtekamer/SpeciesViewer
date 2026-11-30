"""Give master pictures whose keyword names no species any more the keyword of
the species they are filed under.

    python tools/svr_master_keywords_repair.py                  # dry run: the plan
    python tools/svr_master_keywords_repair.py --other "Striated Heron"
    python tools/svr_master_keywords_repair.py --two-species
    python tools/svr_master_keywords_repair.py --apply [--other …] [--two-species]
                                                   # SpeciesViewer CLOSED

Finds the pictures the way svr_master_keywords_check.py does (its verdicts).
The folder (WetSoortNaam) is the truth; the keyword's species name is replaced
by the folder's scientific name and the words after it (sex, age, plumage,
certainty) are kept — exactly what a move to another species writes
(master_mutate._subject_with_name): "Clapper Rail, juvenile" filed rallus
obsoletus → "rallus obsoletus, juvenile".

Repaired: every "no species" picture, except
  - a keyword with "ssp" in it (ophrys … ssp heldreichii): rewriting it would
    lose the subspecies — left alone, listed;
  - a folder name the species list does not know — listed.
"other" pictures (the keyword names ANOTHER species) only for the keywords you
name with --other: those you have checked, where the folder is right (the
striated heron split). The rest of "other" stays for you to look at.

--two-species: a keyword that names the folder's species AND another one
(two species in the picture: "American Avocet, snow goose" filed anser
caerulescens) keeps only the folder's species: the other species' names go,
the words that name no species (male, juv, vogel, ssp emigratus) stay, and so
does a subspecies of the folder's species. "brilduiker, wilde zwaan, male"
filed cygnus cygnus → "cygnus cygnus, male".

Per picture, on --apply:
  1. XMP:Subject of its sidecar and JPGs (the persistent ExifTool writer, which
     raises on a refused write), and Lightroom's two keyword fields where they
     name the old name;
  2. all files read back: each must carry the new keyword;
  3. only then the master's own copy (pictures.subject, files XMP:Subject),
     one journaled write per picture (MasterDB.apply_qualifiers).
A picture whose files did not all take the keyword keeps its old keyword in the
master lists, and is listed as a problem.

The plan, with each picture's old and new keyword, is written to
<app data>/reports/master_keywords_repair_<time>.csv on every run — the record
of what was there before.

ONE JOB: rewrite keywords to the folder's species. INVARIANT: no file moves,
no folder or species changes; the master lists change only for pictures whose
files were verified.
"""

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SV = HERE.parent / "speciesviewer"
sys.path.insert(0, str(SV))
sys.path.insert(0, str(HERE))

from utils.config import _config  # noqa: E402
import svr_master_keywords_check as kc  # noqa: E402

SSP = re.compile(r"\b(ssp|subsp|var)\b\.?", re.I)


def _name_part(subject: str) -> str:
    """The species-name part of a keyword (before the first comma)."""
    from engine.filepicture import format_subject_for_xmp
    return format_subject_for_xmp(subject or "").split(",", 1)[0].strip()


def _parts(subject: str) -> list[str]:
    from engine.filepicture import format_subject_for_xmp
    return [x.strip() for x in format_subject_for_xmp(subject or "").split(",") if x.strip()]


def folder_only(sc, subject: str, filed: str):
    """For a keyword naming the folder's species and another species: (the
    keyword with only the folder's species, [the names that go]). None when it
    is not such a keyword."""
    parts = _parts(subject)
    if len(parts) < 2:
        return None
    means = [(x, sc.getKnownSpecies(x.lower(), False, LookUpInGBIF=False) or "") for x in parts]
    mine = [m for _, m in means if m and (m == filed or kc._related(sc, m, filed))]
    others = [x for x, m in means if m and m != filed and not kc._related(sc, m, filed)]
    if not mine or not others:
        return None
    keep = [filed]
    gone = list(others)
    for x, m in means:
        if not m or (m != filed and kc._related(sc, m, filed)):
            keep.append(x)                  # male, vogel, ssp …; a subspecies
        elif m == filed:
            gone.append(x)                  # the folder species by another name
    return ", ".join(dict.fromkeys(keep)), [g for g in gone if g.lower() != filed]


def plan(rows, sc, other=(), two_species=False) -> tuple[list[dict], list[dict]]:
    """From check() rows: (to repair, left alone with the reason)."""
    from db.master_mutate import _subject_with_name
    other = {o.strip().lower() for o in other}
    todo, held = [], []
    for upn, filed, subject, v, means in rows:
        if two_species and v in (kc.OK, kc.RELATED, kc.OTHER):
            fo = folder_only(sc, subject, filed)
            if fo:
                todo.append({"upn": upn, "filed": filed, "old": subject, "new": fo[0],
                             "name": "two species", "olds": fo[1], "verdict": "two species"})
                continue
        if v not in (kc.NO_SPECIES, kc.OTHER):
            continue
        name = _name_part(subject)
        item = {"upn": upn, "filed": filed, "old": subject, "name": name, "verdict": v}
        if v == kc.OTHER and name.lower() not in other:
            continue                                  # stays for the report tool
        if SSP.search(subject):
            held.append({**item, "why": "names a subspecies (ssp)"})
            continue
        if not filed or sc.getKnownSpecies(filed, False, LookUpInGBIF=False) != filed:
            held.append({**item, "why": "the folder species is not in the species list"})
            continue
        item["new"] = _subject_with_name(subject, filed)
        todo.append(item)
    return todo, held


def _norm(s) -> str:
    vals = s if isinstance(s, list) else [s]
    return re.sub(r"\s+", " ", ", ".join(str(v) for v in vals if v not in (None, ""))
                  ).strip().lower()


def _read_subjects(paths) -> dict[str, str]:
    from engine.exif_writer import run_exiftool_files
    out = {}
    for i in range(0, len(paths), 400):
        res = run_exiftool_files(["-j", "-XMP:Subject"], [str(p) for p in paths[i:i + 400]])
        try:
            for d in json.loads(res.stdout or "[]"):
                out[str(Path(d["SourceFile"])).lower()] = _norm(d.get("Subject", ""))
        except ValueError:
            pass
    return out


def apply(db, master: Path, todo, log=print) -> tuple[int, list[str]]:
    """Write, verify, then the master lists. (pictures repaired, problems)."""
    from db.master_mutate import (_abs_path, _carries_keyword, _collect_files,
                                  _write_keyword)
    from db.master_mutate import fix_lightroom_keywords
    done, problems = 0, []
    for n, it in enumerate(todo, 1):
        upn = it["upn"]
        try:
            picture, files = _collect_files(db, upn)
        except Exception as e:
            problems.append(f"{upn}: {e}")
            continue
        paths = {}
        for fname, fr in files.items():
            p = _abs_path(master, picture, fr)
            if _carries_keyword(fname) and p is not None and p.exists():
                paths[fname] = p
        failed = _write_keyword(paths.values(), it["new"])
        olds = [o for o in (it.get("olds") or [it["name"]]) if o and o.lower() != it["filed"]]
        if olds:
            _, lr_bad = fix_lightroom_keywords(paths.values(), olds, it["filed"])
            failed += lr_bad
        back = _read_subjects(list(paths.values())) if paths else {}
        wrong = [f for f, p in paths.items() if back.get(str(p).lower()) != _norm(it["new"])]
        if failed or wrong:
            problems.append(f"{upn}: keyword not written to "
                            f"{', '.join(sorted(set(failed) | set(wrong)))} — "
                            "the master lists keep the old keyword")
            continue
        db.apply_qualifiers(upn, subject=it["new"],
                            malefemale=picture.get("malefemale", "") or "",
                            ageintext=picture.get("ageintext", "") or "",
                            summerwinter=picture.get("summerwinter", "") or "",
                            file_updates={f: {"XMP:Subject": it["new"]} for f in paths})
        if (db.picture(upn) or {}).get("subject") != it["new"]:
            problems.append(f"{upn}: the master list did not take the new keyword")
            continue
        done += 1
        if n % 50 == 0:
            log(f"  {n}/{len(todo)}")
    return done, problems


def write_report(todo, held) -> Path:
    from utils.cache_paths import app_data_dir
    out = app_data_dir() / "reports" / f"master_keywords_repair_{datetime.now():%Y%m%d-%H%M%S}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["action", "picture", "filed under", "old keyword", "new keyword", "why"])
        for it in todo:
            w.writerow(["rewrite", it["upn"], it["filed"], it["old"], it["new"], it["verdict"]])
        for it in held:
            w.writerow(["left alone", it["upn"], it["filed"], it["old"], "", it["why"]])
    return out


def _sv_running() -> bool:
    try:
        from PyQt6.QtCore import QCoreApplication
        from utils.single_instance import _name, _other_running
        _app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
        return _other_running(_name())
    except Exception:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    ap.add_argument("--other", action="append", default=[],
                    help='also rewrite "other" pictures with this keyword name '
                         '(checked: the folder is right); may be repeated')
    ap.add_argument("--two-species", action="store_true",
                    help="a keyword naming the folder's species and another: keep only "
                         "the folder's")
    ap.add_argument("--apply", action="store_true", help="write (SpeciesViewer closed)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    t0 = time.time()
    master = Path(a.master or _config.get("master", "masterbiotadatabase",
                                          fallback="").strip().strip('"'))
    if not (master / kc.ACTIVE / "data_pictures.csv").is_file():
        sys.exit(f"No master pictures list in {master}")
    sc = kc.load_list(master)
    todo, held = plan(kc.check(master, sc), sc, a.other, a.two_species)
    report = write_report(todo, held)

    groups = {}
    for it in todo:
        groups.setdefault((it["name"], it["filed"]), []).append(it)
    print(f"Master: {master}\nKeywords to rewrite: {len(todo)} pictures, "
          f"{len(groups)} keyword(s); left alone: {len(held)}")
    for (name, filed), its in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(its):5}  “{name}” → {filed}     e.g. “{its[0]['old']}” → “{its[0]['new']}”")
    whys = {}
    for it in held:
        whys.setdefault(it["why"], []).append(it)
    for why, its in whys.items():
        print(f"  left alone, {why}: {len(its)} — e.g. “{its[0]['old']}”")
    print(f"Report: {report}")

    if not a.apply:
        print("\nDry run: nothing changed. Close SpeciesViewer, then run again with --apply.")
        return 0
    if _sv_running():
        print("\nSpeciesViewer is running — close it first. Nothing changed.")
        return 1
    from db.master_db import MasterCheckpointWorker, MasterDB
    db = MasterDB(master)
    db.ensure_fresh()
    print(f"\nRewriting {len(todo)} keywords ...", flush=True)
    done, problems = apply(db, master, todo)
    MasterCheckpointWorker.get(master).flush()          # the CSVs, now
    from engine.exif_writer import close_persistent_writer
    close_persistent_writer()
    print(f"Rewritten and checked: {done} pictures. Problems: {len(problems)}")
    for p in problems:
        print(f"  PROBLEM {p}")
    print(f"({time.time() - t0:.0f} s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
