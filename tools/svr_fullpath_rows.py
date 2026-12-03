"""How many master file rows hold a FULL path instead of a path relative to the master?
READ-ONLY: reads metadata/active/data_files.csv, writes nothing.

    python tools/svr_fullpath_rows.py [master_root]

Why: most rows store the two path columns (WindowsFileName, File:Directory)
relative to the master ("/biota/aves/…"), so the master can move — to a new
disk, or from Windows to the Mac. The master moves (re-file to another species,
add to master) wrote FULL paths ("D:\\naturedb\\biota\\…"); those rows only work
while the master stays where it is. This counts them, as the dry run before
making those writes relative (docs/plans/mac_port.md, item 5).

Kinds, per column:
  relative          "/biota/…", "biota/…"                      — fine
  full, in master   full path that starts with this master    — can be made relative
  full, elsewhere   full path outside this master (old drive) — look at these by hand
  empty             no value
"""

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath

COLUMNS = ("WindowsFileName", "File:Directory")
EXAMPLES = 5


def _master_root() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    sv = Path(__file__).resolve().parents[1] / "speciesviewer"
    sys.path.insert(0, str(sv))
    from configparser import ConfigParser
    from utils import ini_io
    from utils.runtime_files import svconfig_path
    cfg = ConfigParser(interpolation=None)
    ini_io.read_ini(cfg, svconfig_path())
    return Path(cfg.get("master", "masterbiotadatabase"))


def _norm(p: str) -> str:
    """Forward slashes, lower case, no trailing slash: for comparing only."""
    return p.replace("\\", "/").rstrip("/").lower()


def kind(value: str, roots: set[str]) -> str:
    if not value.strip():
        return "empty"
    v = _norm(value)
    if any(v == r or v.startswith(r + "/") for r in roots):
        return "full, in master"
    if PureWindowsPath(value).drive or value.startswith("\\\\"):
        return "full, elsewhere"
    top = value.replace("\\", "/").lstrip("/").split("/")[0]
    if value.startswith("/") and top and Path("/" + top).is_dir():
        return "full, elsewhere"            # "/Users/…", "/Volumes/…": a top folder of this disk
    return "relative"


def main():
    root = _master_root()
    roots = {_norm(str(root)), _norm(str(root.resolve()))}
    src = root / "metadata" / "active" / "data_files.csv"
    counts = {c: Counter() for c in COLUMNS}
    examples = defaultdict(list)
    total = 0
    with src.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            total += 1
            for c in COLUMNS:
                k = kind(row.get(c) or "", roots)
                counts[c][k] += 1
                if k.startswith("full") and len(examples[(c, k)]) < EXAMPLES:
                    examples[(c, k)].append(row.get(c))
    print(f"{src}\n{total} file rows\n")
    kinds = ("relative", "full, in master", "full, elsewhere", "empty")
    print(f"{'kind':18}" + "".join(f"{c:>18}" for c in COLUMNS))
    for k in kinds:
        print(f"{k:18}" + "".join(f"{counts[c][k]:>18}" for c in COLUMNS))
    for (c, k), ex in sorted(examples.items()):
        print(f"\n{c} — {k}, first {len(ex)}:")
        for e in ex:
            print(f"  {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
