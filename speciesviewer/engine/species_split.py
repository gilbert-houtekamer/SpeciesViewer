"""Splitting a species in the master — the work behind Master ▸ Split a Species….

ONE JOB: for one OLD species and the NEW species it is split into, (1) say what
still names the old one (the check), (2) group the old species' pictures by
place so a rule can send each to a new species, (3) move them — files, rows,
keywords (qualifiers kept, the Lightroom fields too) — as ONE undoable group,
(4) decide the other names that pointed at the old species. The procedure and
the reasons: docs/plans/species_split_procedure.md.

INVARIANTS
  - check(), pictures_by_place(), name_suggestions() and species_count() only
    read.
  - Every move goes through db.master_mutate.move_picture_to_species (files,
    rows, counters, keyword — never overwrite, undoable); all pictures of one
    split share one `group`, so Master ▸ Undo Last Species Move… puts all of
    them back.
  - A keyword write that ExifTool refuses is reported, never counted as done.
  - Other names are never deleted: removing marks the row Removed
    (engine.species_aliases), re-pointing is a remove plus an add.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

logger = logging.getLogger("speciesviewer")
csv.field_size_limit(2 ** 31 - 1)

ACTIVE = Path("metadata") / "active"
XMP_FIELDS = ("dc:subject", "lr:hierarchicalSubject", "lr:weightedFlatSubject",
              "photoshop:", "Iptc4xmpExt:")
OK, TODO, NOTE = "OK", "TO DO", ""
NO_COUNTRY = "(no country)"


def _low(v) -> str:
    return (v or "").strip().lower()


def _rows(path: Path):
    try:
        with path.open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f, delimiter=";")
    except (OSError, UnicodeDecodeError):
        return


def _xmp_fields_naming(text: str, name: str) -> list[str]:
    """Which XMP blocks of a sidecar contain `name` (case-insensitive)."""
    low = text.lower()
    hits = []
    for m in re.finditer(re.escape(name), low):
        before = text[:m.start()]
        opened = [(before.rfind(f"<{f}"), f) for f in XMP_FIELDS]
        pos, field = max(opened)
        hits.append(field.rstrip(":") if pos >= 0 else "elsewhere")
    return sorted(set(hits))


# ── 1 / 6 — the check ───────────────────────────────────────────────────────

def check(master, old: str, new: list[str], trips_root: str = "",
          albums_root: str = "") -> list[tuple[str, str, str]]:
    """What still names `old` after (or before) a split into `new`:
    [(section, OK / TO DO / "" for a note, text)]. Only reads."""
    master = Path(master)
    old, new = _low(old), [_low(n) for n in new]
    out: list[tuple[str, str, str]] = []
    sec = [""]

    def say(level, text):
        out.append((sec[0], level, text))

    sc = {_low(r.get("ScientificName")): r for r in _rows(master / ACTIVE / "speciescollection.csv")}
    sp = {_low(r.get("ScientificName")): r for r in _rows(master / ACTIVE / "species.csv")}
    every = [old] + new

    sec[0] = "1  Species list"
    for s in every:
        r = sc.get(s)
        if r is None:
            say(TODO if s in new else OK,
                f"{s}: not in the species list" + ("" if s in new else " (gone)"))
            continue
        nl, en = (r.get("DutchName") or "").strip(), (r.get("EnglishName") or "").strip()
        if s in new and not (nl and en):
            say(TODO, f"{s}: missing a name — Dutch {nl!r}, English {en!r}")
        else:
            say(OK, f"{s}: {nl or '—'} / {en or '—'}" + ("   (the old species)" if s == old else ""))
    for s in every:
        r = sp.get(s)
        if s == old:
            continue                     # its counter is checked in 2, against its pictures
        if r is None:
            say(TODO, f"{s}: not in species.csv yet (it comes with its first picture)")
        elif not (r.get("DutchName") or "").strip() and (sc.get(s, {}).get("DutchName") or "").strip():
            say(TODO, f"{s}: species.csv has no Dutch name, the species list does "
                      f"({sc[s]['DutchName']!r}) — the Dutch website shows none")

    sec[0] = "2  Pictures in the master"
    per = defaultdict(Counter)
    stale_names = defaultdict(int)
    files_of = defaultdict(list)
    staying = []                         # UPNs of the pictures still on the old species
    for r in _rows(master / ACTIVE / "data_pictures.csv"):
        s = _low(r.get("WetSoortNaam"))
        if s not in every:
            continue
        if s == old:
            staying.append(_low(r.get("UniquePictureName")))
        per[s][(r.get("Country") or "").strip() or NO_COUNTRY] += 1
        files_of[s].append((r.get("TargetPath") or "", r.get("Files") or ""))
        if s in new:
            want = sc.get(s, {})
            for col, src in (("NLSoortNaam", "DutchName"), ("EngSoortNaam", "EnglishName")):
                if _low(want.get(src)) and _low(r.get(col)) != _low(want.get(src)):
                    stale_names[(s, col)] += 1
    left_n = sum(per[old].values()) if per.get(old) else 0
    if left_n:
        where = ", ".join(f"{c} {n}" for c, n in per[old].most_common())
        if old in sc:
            # the old name is still a species: what stays is meant to stay
            say(OK, f"{old} keeps {left_n} picture(s): {where} — it is still a species")
        else:
            say(TODO, f"{old} still has {left_n} picture(s): {where} — and it is no "
                      f"longer in the species list")
    else:
        say(OK, f"{old}: no pictures left")
    r = sp.get(old)
    counted = 0
    if r is not None:
        try:
            counted = int(float(r.get("iPictureCollectionCount") or 0))
        except ValueError:
            counted = -1
    if counted != left_n:
        say(TODO, f"species.csv counts {counted} picture(s) for {old}, the master has "
                  f"{left_n} → Recount Species Counters")
    for s in new:
        if not per.get(s):
            say(TODO, f"{s}: no pictures yet")
            continue
        say(OK, f"{s}: {sum(per[s].values())} picture(s) — "
                + ", ".join(f"{c} {n}" for c, n in per[s].most_common()))
        if per[s].get(NO_COUNTRY):
            say(NOTE, f"{per[s][NO_COUNTRY]} without a country: placed by hand? Look at them once.")
    for (s, col), n in sorted(stale_names.items()):
        what = "Dutch" if col == "NLSoortNaam" else "English"
        say(TODO, f"{s}: the {what} name on {n} picture row(s) is not the species list's "
                  f"→ tools/svr_species_name_copies.py")

    sec[0] = "3  Folders and sidecars"
    parents = {(master / tp).parent for s in every for tp, _ in files_of[s] if tp}
    old_dirs = [p / old for p in parents if (p / old).is_dir()]
    left = [f for d in old_dirs for f in d.iterdir() if f.is_file()]
    old_listed = {n.lower() for _, files in files_of[old]
                  for n in re.findall(r"'([^']+)'", files)}
    stray = [f for f in left if f.name.lower() not in old_listed]
    if stray:
        say(TODO, f"{len(stray)} file(s) in the old folder belong to no picture of it: "
                  + ", ".join(f.name for f in stray[:5]) + (" …" if len(stray) > 5 else ""))
    else:
        say(OK, "no stray files in an old species folder" if old_dirs else "no old species folder")
    by_field, naming, read = Counter(), 0, 0
    for s in new:
        for tp, files in files_of[s]:
            folder = master / tp
            for name in re.findall(r"'([^']+\.xmp)'", files, flags=re.I):
                try:
                    text = (folder / name).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                read += 1
                fields = _xmp_fields_naming(text, old)
                if fields:
                    naming += 1
                    by_field.update(fields)
    if naming:
        say(TODO, f"{naming} of {read} sidecar(s) of the new species still name {old}: "
                  + ", ".join(f"{f} {n}" for f, n in by_field.most_common())
                  + " — PhotoLab, Lightroom and Photo Mechanic show those keywords")
    elif new:
        say(OK, f"none of the {read} sidecars of the new species names {old}")

    sec[0] = "4  Other names (speciesnames.csv)"
    pointing = [r for r in _rows(master / ACTIVE / "speciesnames.csv")
                if _low(r.get("PointsTo")) == old and not _low(r.get("Removed"))]
    if not pointing:
        say(OK, f"no other name points at {old}")
    for r in pointing:
        say(TODO, f"“{r.get('Name')}” ({r.get('Language')}) still means {old}")

    sec[0] = "5  Websites"
    web_old = [p for p in (master / "web" / q.relative_to(master) / old for q in parents)
               if p.is_dir()]
    if web_old:
        say(NOTE, f"the master site still has the old species' page folder "
                  f"({web_old[0]}) — no rebuild removes it; harmless once nothing links to it")
    if albums_root and Path(albums_root).is_dir():
        found = albums_naming(albums_root, old, staying)
        hits = [(a, k) for a, k, shows_staying in found if not shows_staying]
        kept = [a for a, k, shows_staying in found if shows_staying]
        if kept:
            say(OK, "album pages that name it show a picture that stays "
                    f"{old}: {', '.join(kept)}")
        if hits:
            say(TODO, "album pages still name it: "
                      + ", ".join(f"{a} ({n})" for a, n in hits)
                      + " — Master ▸ Rebuild Websites…, albums, with the blogs")
        elif not kept:
            say(OK, "no album page names it")

    sec[0] = "6  Trips"
    if trips_root and Path(trips_root).is_dir():
        hits = []
        for d in sorted(Path(trips_root).iterdir()):
            review = d / "metadata" / "review"
            if not review.is_dir():
                continue
            n = sum(1 for f in review.glob("*/data_pictures.csv") for r in _rows(f)
                    if _low(r.get("WetSoortNaam")) == old)
            if n:
                hits.append((d.name, n))
        if hits:
            say(TODO, "trips whose own pictures still say it: "
                      + ", ".join(f"{t} ({n} pictures)" for t, n in hits)
                      + " — change the keyword in the trip before it goes to the master")
        else:
            say(OK, "no trip names it")
    return out


def check_text(lines) -> str:
    """The check as plain text, one block per section."""
    out, sec = [], None
    for s, level, text in lines:
        if s != sec:
            out.append(f"\n── {s} ──")
            sec = s
        out.append(f"  {level or '':6} {text}")
    n = sum(1 for _, level, _ in lines if level == TODO)
    out.append(f"\n{'Nothing left to do.' if not n else f'{n} thing(s) to do.'}")
    return "\n".join(out).lstrip("\n")


# ── 2 — the pictures by place ───────────────────────────────────────────────

def pictures_by_place(db, old: str) -> dict[str, list[dict]]:
    """The old species' pictures, grouped by country (NO_COUNTRY for none):
    {country: [{"upn", "date", "place"}]}, each list by date."""
    con = db._connect()
    out: dict[str, list[dict]] = defaultdict(list)
    for r in con.execute('SELECT * FROM pictures WHERE LOWER("WetSoortNaam")=?', (_low(old),)):
        r = dict(r)
        place = ", ".join(x for x in ((r.get("Location") or "").strip(),
                                       (r.get("City") or "").strip(),
                                       (r.get("State") or "").strip()) if x)
        out[(r.get("Country") or "").strip() or NO_COUNTRY].append(
            {"upn": r["UniquePictureName"], "date": (r.get("DateTimeOriginal") or "")[:16],
             "place": place})
    for v in out.values():
        v.sort(key=lambda p: p["date"])
    return dict(out)


def plan_moves(by_place: dict, rule: dict, by_hand: dict) -> list[tuple[str, str]]:
    """[(upn, target)] — `rule` {country: target or ""}, `by_hand` {upn: target
    or ""} overriding it; "" = the picture stays."""
    moves = []
    for country, pics in by_place.items():
        for p in pics:
            target = by_hand.get(p["upn"], rule.get(country, ""))
            if target:
                moves.append((p["upn"], target))
    return moves


# ── 3 — the moves ───────────────────────────────────────────────────────────

def move_pictures(db, master_root, moves, old: str, *, progress=None,
                  stopped=None) -> dict:
    """Move each (upn, target) with master_mutate.move_picture_to_species, all
    in ONE undo group, then put the new name in the Lightroom keyword fields
    that still say `old`. {"moved": {target: n}, "failed": [(upn, why)],
    "keyword_failed": [file], "lr_fixed": n, "group", "stopped"}."""
    from db import master_mutate as mm
    group = f"split_{int(time.time() * 1000)}"
    moved, failed, kw_failed, dests = Counter(), [], [], defaultdict(list)
    for i, (upn, target) in enumerate(moves, 1):
        if stopped and stopped():
            break
        try:
            row = db.species_row(target) or {"sci": target}
            r = mm.move_picture_to_species(db, master_root, upn, row, group=group)
            moved[r["target"]] += 1
            kw_failed += r.get("keyword_failed") or []
            dests[r["target"]] += r.get("moved") or []
        except Exception as e:
            logger.warning(f"Split: {upn} → {target} failed: {e}")
            failed.append((upn, str(e)))
        if progress:
            progress(i, len(moves), upn, target)
    lr_fixed, lr_failed = 0, []
    for target, paths in dests.items():
        n, bad = fix_lightroom_keywords(paths, old, target)
        lr_fixed += n
        lr_failed += bad
    return {"moved": dict(moved), "failed": failed, "keyword_failed": kw_failed + lr_failed,
            "lr_fixed": lr_fixed, "group": group, "stopped": bool(stopped and stopped())}


LR_TAGS = ("XMP-lr:HierarchicalSubject", "XMP-lr:WeightedFlatSubject")


def fix_lightroom_keywords(paths, old: str, new: str) -> tuple[int, list[str]]:
    """In the sidecars and JPGs among `paths`, replace `old` by `new` inside
    Lightroom's two keyword fields (move_picture_to_species writes dc:subject
    only; these kept the old name in the giraffe split). Only files whose
    fields name `old` are written; each write is read back. (files fixed,
    files that failed)."""
    from engine.exif_writer import exiftool_write, run_exiftool_files
    cands = [str(p) for p in paths
             if Path(p).suffix.lower() in (".xmp", ".jpg", ".jpeg") and Path(p).exists()]
    if not cands:
        return 0, []
    # whole words only: "vogel" must not turn "Vogels" into "aves s"
    want = re.compile(r"(?<!\w)" + re.escape(old) + r"(?!\w)", re.I)

    def read(files):
        res = run_exiftool_files(["-j"] + [f"-{t}" for t in LR_TAGS], files)
        try:
            return {Path(d["SourceFile"]).name.lower(): d for d in json.loads(res.stdout or "[]")}
        except ValueError:
            return {}

    def as_list(v):
        return [str(x) for x in (v if isinstance(v, list) else [v])] if v not in (None, "") else []

    before = read(cands)
    todo = {}
    for f in cands:
        d = before.get(Path(f).name.lower(), {})
        for t in LR_TAGS:
            vals = as_list(d.get(t.split(":")[1]))
            if any(want.search(v) for v in vals):
                todo.setdefault(f, {})[t] = [want.sub(new, v) for v in vals]
    fixed, bad = 0, []
    for f, tags in todo.items():
        args = []
        for t, vals in tags.items():
            # On a list field the FIRST -TAG=v of a command replaces the list
            # and the next ones add. "-TAG=" then "-TAG+=v" does NOT replace:
            # ExifTool kept the old name beside the new (giraffe fix, 2026-11-30).
            args += [f"-{t}={v}" for v in dict.fromkeys(vals)]
        try:
            exiftool_write(f, args)
            fixed += 1
        except Exception as e:
            logger.error(f"Split: Lightroom keywords not written to {Path(f).name}: {e}")
            bad.append(Path(f).name)
    if todo:
        after = read(list(todo))
        for f in todo:
            d = after.get(Path(f).name.lower(), {})
            if any(want.search(v) for t in LR_TAGS for v in as_list(d.get(t.split(":")[1]))):
                if Path(f).name not in bad:
                    bad.append(Path(f).name)
                    fixed -= 1
    return fixed, bad


def albums_naming(albums_root, old: str, staying=()) -> list[tuple[str, int, bool]]:
    """[(album folder name, pages, shows_staying)] of the albums whose web
    pages still name `old`. shows_staying: one of those pages shows a picture
    whose UPN is in `staying` (it stays the old species) — then the album names
    it rightly. The others are what a split must rebuild (with their blogs)."""
    pat = re.compile(re.escape(old).replace(r"\ ", r"(?:\s|%20|_)"), re.I)
    hits = []
    if not albums_root or not Path(albums_root).is_dir():
        return hits
    for d in sorted(Path(albums_root).iterdir()):
        web = d / "web"
        if not web.is_dir():
            continue
        texts = [t for t in (f.read_text(encoding="utf-8", errors="replace").lower()
                             for f in web.rglob("*.html")) if pat.search(t)]
        if texts:
            hits.append((d.name, len(texts),
                         any(u and u in t for u in staying for t in texts)))
    return hits


# ── 4 — the other names ─────────────────────────────────────────────────────

KEEP, REMOVE = "keep", "remove"


def name_suggestions(master_root, old: str, moved: dict, left_on_old: int) -> list[dict]:
    """Every other name pointing at `old`, with a suggestion: all pictures went
    to ONE species and none stayed → point it there (the 100 % case); pictures
    went to several, or some stayed → remove it (it would mean more than one
    species). [{"name", "language", "points_to", "suggest": KEEP / REMOVE /
    a scientific name}]."""
    from engine.species_aliases import alias_path, read_aliases, is_removed
    _h, rows = read_aliases(alias_path(str(master_root)))
    targets = [t for t, n in (moved or {}).items() if n]
    out = []
    for r in rows:
        if is_removed(r) or _low(r.get("PointsTo")) != _low(old):
            continue
        if len(targets) == 1 and not left_on_old:
            suggest = targets[0]
        elif not targets:
            suggest = KEEP
        else:
            suggest = REMOVE
        out.append({"name": (r.get("Name") or "").strip(),
                    "language": (r.get("Language") or "").strip(),
                    "points_to": (r.get("PointsTo") or "").strip(), "suggest": suggest})
    return out


def apply_names(master_root, decisions: list[dict]) -> dict:
    """Carry out [{"name","language","points_to","choice": KEEP / REMOVE / sci}]
    on the master's table. Re-pointing = mark the old row Removed, add the new."""
    from engine.species_aliases import alias_path, remove_aliases, add_alias
    path = alias_path(str(master_root))
    removed = repointed = 0
    for d in decisions:
        choice = d.get("choice", KEEP)
        if choice == KEEP:
            continue
        key = (d["name"], d["language"], d["points_to"])
        removed += remove_aliases([path], [key])
        if choice != REMOVE:
            if add_alias([path], d["name"], choice, language=d["language"] or "local",
                         kind="after a split", source="Split a Species"):
                repointed += 1
    return {"removed": removed - repointed, "repointed": repointed}


# ── 5 — the count ───────────────────────────────────────────────────────────

def species_count(db) -> int:
    """Species with pictures in the master, by THE counting rule
    (engine.species_count.counts_as_species) — what the all-species page shows
    after a master rebuild."""
    from engine.species_count import counts_as_species
    con = db._connect()
    names = {_low(r[0]) for r in con.execute('SELECT DISTINCT "WetSoortNaam" FROM pictures')}
    return sum(1 for n in names if counts_as_species(n))
