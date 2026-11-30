"""Does each master picture's keyword still name the species it is filed under?
REPORT ONLY: reads the master's lists; writes nothing.

    python tools/svr_master_keywords_check.py [--csv OUT] [--show N]

The folder (WetSoortNaam) is the truth. The keyword (XMP:Subject) is what
SpeciesViewer, PhotoLab and Lightroom read from the picture itself, and what a
website build reads again. A species-list change can leave them apart: the
October 2026 conversion re-filed pictures but kept their keywords, so
"intermediate egret" (now three species) names none any more, and a build logs
'"intermediate egret" does not name one species; keeping ardea brachyrhyncha'.

Each picture gets one verdict, by resolving its keyword the way a build does
(SpeciesClassification.getKnownSpecies, offline — never GBIF):
  ok          the keyword names the species it is filed under
  no species  the keyword names no species any more (a split gave the name
              away, or two species share it) → rewrite the keyword to the
              scientific name, keeping the sex/age words
  related     the keyword names the species' subspecies, or the species of a
              subspecies it is filed under → nothing to do
  other       the keyword names ANOTHER species than its folder → look at it:
              the folder or the keyword is wrong
  empty       no keyword, or a non-species blog word (landscape) → nothing

ONE JOB: report. INVARIANT: nothing is written except the --csv you name.
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))

from utils.config import _config  # noqa: E402
from engine.speciesclassification import SpeciesClassification  # noqa: E402

ACTIVE = Path("metadata") / "active"
OK, NO_SPECIES, RELATED, OTHER, EMPTY = "ok", "no species", "related", "other", "empty"


def _rows(path: Path):
    csv.field_size_limit(10_000_000)
    with open(path, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter=";")


def load_list(master: Path) -> SpeciesClassification:
    sc = SpeciesClassification(None)
    sc.readSpeciesCollection(str(master / ACTIVE / "speciescollection.csv"), False)
    return sc


def _related(sc, a: str, b: str) -> bool:
    """One is a level above the other (a subspecies and its species). A
    subspecies row names its species in SubspeciesOf; its Up is the family."""
    for x, y in ((a, b), (b, a)):
        if ((sc.sc_dict.get(x) or {}).get("SubspeciesOf") or "").strip().lower() == y:
            return True
        up = (sc.sc_dict.get(x) or {}).get("Up", "")
        for _ in range(3):
            if not up:
                break
            if up == y:
                return True
            up = (sc.sc_dict.get(up) or {}).get("Up", "")
    return False


def verdict(sc, subject: str, filed: str) -> tuple[str, str]:
    """(verdict, what the keyword names)."""
    subject = (subject or "").strip()
    filed = (filed or "").strip().lower()
    if not subject or subject in ("[]", "''") or sc.isBlogExtra(subject):
        return EMPTY, ""
    means = sc.getKnownSpecies(subject.lower(), False, LookUpInGBIF=False) or ""
    if means == filed:
        return OK, means
    if not means:
        return NO_SPECIES, ""
    if _related(sc, means, filed):
        return RELATED, means
    return OTHER, means


def check(master: Path, sc=None):
    """[(upn, filed, subject, verdict, means)] for every master picture."""
    sc = sc or load_list(master)
    out = []
    for r in _rows(master / ACTIVE / "data_pictures.csv"):
        filed = (r.get("WetSoortNaam") or "").strip().lower()
        v, means = verdict(sc, r.get("subject", ""), filed)
        out.append((r.get("UniquePictureName", ""), filed, r.get("subject", ""), v, means))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    ap.add_argument("--csv", help="write every picture that is not ok to this file")
    ap.add_argument("--show", type=int, default=40, help="lines per verdict (default 40)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    master = Path(a.master or _config.get("master", "masterbiotadatabase",
                                          fallback="").strip().strip('"'))
    if not (master / ACTIVE / "data_pictures.csv").is_file():
        sys.exit(f"No master pictures list in {master}")
    rows = check(master)
    count = Counter(v for *_, v, _ in rows)
    print(f"Keywords against folders in {master}: {len(rows)} pictures — "
          + ", ".join(f"{v} {count[v]}" for v in (OK, NO_SPECIES, RELATED, OTHER, EMPTY)))
    for v, what in ((NO_SPECIES, "the keyword names no species any more"),
                    (OTHER, "the keyword names ANOTHER species than the folder")):
        groups = defaultdict(list)
        for upn, filed, subject, vv, means in rows:
            if vv == v:
                groups[(subject.strip(), filed, means)].append(upn)
        if not groups:
            continue
        print(f"\n── {v}: {what} ({count[v]} pictures, {len(groups)} keyword(s)) ──")
        for (subject, filed, means), upns in sorted(groups.items(),
                                                    key=lambda kv: -len(kv[1]))[:a.show]:
            print(f"  {len(upns):5}  “{subject}”  filed {filed}"
                  + (f"  — keyword means {means}" if means else "")
                  + f"   e.g. {upns[0]}")
        if len(groups) > a.show:
            print(f"  … {len(groups) - a.show} more keyword(s) (--show, --csv)")
    if a.csv:
        with open(a.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["UniquePictureName", "WetSoortNaam", "subject", "verdict", "means"])
            w.writerows(r for r in rows if r[3] not in (OK, EMPTY))
        print(f"\nWritten: {a.csv}")
    print("\nNothing was changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
