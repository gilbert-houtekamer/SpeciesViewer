#!/usr/bin/env python3
"""Repair a trip's file lists after the two Mac bugs of 20 Dec 2026.

ONE JOB: in every list under <repository>/metadata (data_files, data_pictures,
their frozen copies), remove what the Mac bugs put there:
  1. rows of a Mac shadow file ('._X.ORF.dop'): Read & Summarize took them in
     as DxO recipes. In a picture list: the '._x' picture, and '._' names in a
     picture's Files list;
  2. glued paths: a full Mac path joined onto the trip folder
     ('/Volumes/T7/Trips/gambiadb/Volumes/T7/CurrentPictures/…'). Put back to
     the real path ('/Volumes/T7/CurrentPictures/…'); the row that then equals
     another row of the same file is dropped.

INVARIANT: report first (default); --apply writes, each changed list after a
copy beside it (<name>.pre-macrepair-<stamp>). A list is never written down to
0 rows. Rows are otherwise kept exactly as they are (same columns, same order).

    python tools/svr_repair_mac_rows.py H:/SpeciesViewerData/Trips/gambiadb [...] [--apply]
"""
from __future__ import annotations

import argparse
import ast
import csv
import re
import shutil
import time
from pathlib import Path

SYSTEM_TOPS = "Volumes|Users|home|mnt|media"
# a full Mac/Linux path that holds a SECOND full path: keep the second
GLUED = re.compile(rf"^/(?:{SYSTEM_TOPS})/.+?(/(?:{SYSTEM_TOPS})/.+)$")
PATH_COLUMNS = ("WindowsFileName", "File:Directory", "SourceFile")


def unglue(value: str) -> str:
    m = GLUED.match(value or "")
    return m.group(1) if m else value


def is_shadow(name: str) -> bool:
    return (name or "").strip().startswith("._")


def repair_rows(header, rows):
    """(new rows, {"shadow": n, "glued": n, "duplicates": n, "files_names": n})"""
    idx = {h: i for i, h in enumerate(header)}
    stats = {"shadow": 0, "glued": 0, "duplicates": 0, "files_names": 0}
    name_col = idx.get("File:FileName", idx.get("UniquePictureName"))
    out, seen = [], set()
    for r in rows:
        r = list(r)
        if name_col is not None and name_col < len(r) and is_shadow(r[name_col]):
            stats["shadow"] += 1
            continue
        for col in PATH_COLUMNS:
            i = idx.get(col)
            if i is not None and i < len(r):
                fixed = unglue(r[i])
                if fixed != r[i]:
                    r[i] = fixed
                    stats["glued"] += 1
        i = idx.get("Files")
        if i is not None and i < len(r) and "._" in r[i]:
            try:
                names = ast.literal_eval(r[i])
                if isinstance(names, list):
                    keep = [n for n in names if not is_shadow(str(n))]
                    stats["files_names"] += len(names) - len(keep)
                    r[i] = str(keep)
            except (ValueError, SyntaxError):
                pass
        key = tuple(r)
        if key in seen:
            stats["duplicates"] += 1
            continue
        seen.add(key)
        out.append(r)
    return out, stats


def repair_file(path: Path, apply: bool, stamp: str) -> dict | None:
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh, delimiter=";"))
    if len(rows) < 2:
        return None
    header, body = rows[0], rows[1:]
    new, stats = repair_rows(header, body)
    if not any(stats.values()):
        return None
    stats["rows"] = (len(body), len(new))
    if not new:
        stats["refused"] = "would leave 0 rows — not written"
        return stats
    if apply:
        shutil.copy2(path, path.with_name(f"{path.name}.pre-macrepair-{stamp}"))
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter=";", lineterminator="\n")
            w.writerow(header)
            w.writerows(new)
        tmp.replace(path)
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repositories", nargs="+", type=Path)
    ap.add_argument("--apply", action="store_true", help="write (default: report only)")
    a = ap.parse_args()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for repo in a.repositories:
        print(f"== {repo}")
        n = 0
        for f in sorted((repo / "metadata").rglob("*.csv")):
            if is_shadow(f.name):
                continue                # the Mac's own '._' copy of a list
            st = repair_file(f, a.apply, stamp)
            if st:
                n += 1
                print(f"  {f.relative_to(repo)}: rows {st['rows'][0]} -> {st['rows'][1]}"
                      f"  (._ rows {st['shadow']}, glued paths {st['glued']}, "
                      f"duplicates {st['duplicates']}, ._ in Files {st['files_names']})"
                      + (f"  ⚠ {st['refused']}" if st.get("refused") else ""))
        print(f"  {n} list(s) {'repaired' if a.apply else 'to repair'}")
    if not a.apply:
        print("REPORT ONLY — nothing written. Run again with --apply.")


if __name__ == "__main__":
    main()
