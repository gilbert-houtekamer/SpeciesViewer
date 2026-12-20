#!/usr/bin/env python3
"""Make a master's file paths relative, so the master can move (another drive, the Mac).

ONE JOB: rewrite the two path columns of metadata/active/data_files.csv
(WindowsFileName, File:Directory) from a full path inside this master
("E:/Dropbox/naturedb/biota/aves/…") to the same path relative to it
("/biota/aves/…"). Nothing else in the file changes, and no picture is touched.
Also admin/master_commits.csv (which trips were merged): each trip's picture
folder relative to the CurrentPictures folder ("2026/Brazil"), so the menu still
knows a trip was merged once the master and its pictures sit on another drive.

    python tools/svr_relativize_master_paths.py [master_folder]           # dry run
    python tools/svr_relativize_master_paths.py [master_folder] --apply

Without a folder: the master in the settings. Close SpeciesViewer first.

INVARIANTS
  * Dry run by default: counts, examples and a check that every converted row
    still finds its file. --apply writes; nothing else does.
  * Before writing: a copy of data_files.csv beside it,
    data_files_<time>_pre-relative.csv. Written to a temporary file, then put in
    place; read back afterwards (same number of rows, every path the same file).
  * Refuses when a row holds a full path OUTSIDE this master (an old drive): the
    list would end up mixed. Run Refresh Master Database first.
  * Never fewer rows out than in.

After --apply only SpeciesViewer versions from 19 Dec 2026 on (step 1 of
docs/plans/master_relative_paths_plan.md) may open this master: an older one
resolves relative rows against its pictures folder. Update every machine first.
The master's SQLite cache rebuilds by itself (the file's time changed).
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
from datetime import datetime
from pathlib import Path, PureWindowsPath

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "speciesviewer"))

from utils.paths import relative_to_root, to_fs_path   # noqa: E402

COLUMNS = ("WindowsFileName", "File:Directory")
EXAMPLES = 3


def _settings():
    from configparser import ConfigParser
    from utils import ini_io
    from utils.runtime_files import svconfig_path
    cfg = ConfigParser(interpolation=None)
    ini_io.read_ini(cfg, svconfig_path())
    return cfg


def master_from_settings() -> Path:
    return Path(_settings().get("master", "masterbiotadatabase"))


def pictures_from_settings() -> str:
    return _settings().get("currentpictures", "rootdirectory", fallback="").strip()


def kind(value: str, root: Path) -> str:
    """relative | full | elsewhere | empty, for one stored path."""
    if not value.strip():
        return "empty"
    if relative_to_root(value, root) != value:
        return "full"
    if PureWindowsPath(value).drive or value.startswith("\\\\"):
        return "elsewhere"
    top = value.replace("\\", "/").lstrip("/").split("/")[0]
    if value.startswith("/") and top and not (root / top).is_dir() and Path("/" + top).is_dir():
        return "elsewhere"                  # "/Users/…" of another master folder
    return "relative"


def plan(root: Path):
    """(header, rows, counts, examples, converted, missing) — reads, writes nothing."""
    src = root / "metadata" / "active" / "data_files.csv"
    with open(src, encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh, delimiter=";")
        header = next(reader)
        rows = list(reader)
    idx = {c: header.index(c) for c in COLUMNS if c in header}
    counts = {c: dict.fromkeys(("relative", "full", "elsewhere", "empty"), 0) for c in idx}
    examples = {}
    converted, missing = [], []
    for row in rows:
        changed = False
        for c, i in idx.items():
            v = row[i] if i < len(row) else ""
            k = kind(v, root)
            counts[c][k] += 1
            if k != "relative" and len(examples.setdefault((c, k), [])) < EXAMPLES:
                examples[(c, k)].append(v)
            if k == "full":
                new = relative_to_root(v, root)
                row[i] = new
                changed = True
        if changed:
            converted.append(row)
            wi = idx.get("WindowsFileName")
            if wi is not None and wi < len(row) and row[wi]:
                if not to_fs_path(row[wi], str(root)).exists():
                    missing.append(row[wi])
    return src, header, rows, counts, examples, converted, missing


def report(src, rows, counts, examples, converted, missing) -> None:
    print(f"{src}\n{len(rows)} file rows\n")
    print(f"{'kind':12}" + "".join(f"{c:>18}" for c in counts))
    for k in ("relative", "full", "elsewhere", "empty"):
        print(f"{k:12}" + "".join(f"{counts[c][k]:>18}" for c in counts))
    for (c, k), vals in examples.items():
        if k in ("full", "elsewhere"):
            print(f"\n{c}, {k}, e.g.:")
            for v in vals:
                print(f"  {v}")
    print(f"\n{len(converted)} rows would be made relative.")
    if missing:
        print(f"{len(missing)} of them name a file that is not there now (already so before; "
              f"the conversion does not change that). E.g.:")
        for v in missing[:EXAMPLES]:
            print(f"  {v}")


def apply(root: Path, src: Path, header, rows) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = src.with_name(f"data_files_{stamp}_pre-relative.csv")
    shutil.copy2(src, backup)
    tmp = src.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(header)
        w.writerows(rows)
    with open(tmp, encoding="utf-8", newline="") as fh:
        written = sum(1 for _ in fh) - 1
    if written < len(rows):
        tmp.unlink()
        raise SystemExit(f"Refused: {written} rows written for {len(rows)} read. "
                         f"Nothing was changed.")
    from utils.atomic_replace import replace_with_retry
    replace_with_retry(tmp, src)
    return backup


def verify(root: Path, src: Path, backup: Path) -> list:
    """Every row of the new file names the same file as the backup's row."""
    def read(p):
        with open(p, encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh, delimiter=";"))
    old, new = read(backup), read(src)
    problems = []
    if len(old) != len(new):
        problems.append(f"{len(new)} rows now, {len(old)} before")
    for a, b in zip(old, new):
        for c in COLUMNS:
            if a.get(c) and to_fs_path(a[c], str(root)) != to_fs_path(b.get(c, ""), str(root)):
                problems.append(f"{a.get('File:FileName')}: {a[c]} -> {b.get(c)}")
                break
        if len(problems) > 10:
            break
    return problems


def data_files_step(root: Path, do_apply: bool) -> None:
    src, header, rows, counts, examples, converted, missing = plan(root)
    report(src, rows, counts, examples, converted, missing)
    elsewhere = sum(counts[c]["elsewhere"] for c in counts)
    if elsewhere:
        raise SystemExit(f"\nRefused: {elsewhere} path(s) point outside this master (see above). "
                         f"Run Master ▸ Refresh Master Database first. Nothing was changed.")
    if not converted:
        print("\nNothing to do: every path is relative already.")
        return
    if not do_apply:
        print("\nDRY RUN — nothing was changed. Close SpeciesViewer, then add --apply.")
        return
    backup = apply(root, src, header, rows)
    problems = verify(root, src, backup)
    if problems:
        shutil.copy2(backup, src)
        raise SystemExit("Read-back found differences; the original was put back:\n  "
                         + "\n  ".join(problems))
    print(f"\nDone: {len(converted)} rows made relative. Backup: {backup.name}")


def commits_step(root: Path, pictures: str, do_apply: bool) -> None:
    from engine import master_commits
    path = Path(master_commits.commits_path(str(root)))
    print(f"\n{path}")
    if not path.is_file():
        print("No merged trips recorded: nothing to do.")
        return
    if not pictures:
        print("No CurrentPictures folder in the settings (give --pictures): skipped.")
        return
    changed, total = master_commits.relativize(str(root), pictures, apply=False)
    for r in master_commits.read_rows(str(root)):
        old = (r.get("picture_directory") or "").strip()
        new = master_commits.stored_form(old, pictures)
        print(f"  {old}" + (f"  ->  {new}" if new != old else "  (stays)"))
    print(f"{changed} of {total} merged trips would be made relative "
          f"to {pictures}.")
    if not changed:
        return
    if not do_apply:
        print("DRY RUN — nothing was changed.")
        return
    backup = path.with_name(f"master_commits_{datetime.now():%Y%m%d_%H%M%S}_pre-relative.csv")
    shutil.copy2(path, backup)
    master_commits.relativize(str(root), pictures, apply=True)
    print(f"Done. Backup: {backup.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("master", nargs="?", type=Path, help="master folder (default: settings)")
    ap.add_argument("--pictures", help="CurrentPictures folder (default: settings)")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    a = ap.parse_args()
    root = (a.master or master_from_settings()).resolve()
    data_files_step(root, a.apply)
    commits_step(root, a.pictures or pictures_from_settings(), a.apply)


if __name__ == "__main__":
    main()
