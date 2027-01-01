"""What does a camera maker's program do to a RAW? A before/after probe.

ONE JOB: record a test folder before you edit its pictures in another program
(Canon DPP, Nikon NX Studio, OM Workspace, Sony Imaging Edge, ...), and after,
then say exactly what changed: which files changed and how, which files or
folders appeared, which metadata tags were added, removed or changed — with
anything that looks like a crop shown first.

INVARIANT: read-only on the test folder. The snapshot and the report are
written NEXT TO the folder (never in it), so they do not show up as "new".

    python tools/svr_raw_tool_probe.py before "D:/claude/work/probe/canon"
    ... open the pictures in the program, crop one, save, close the program ...
    python tools/svr_raw_tool_probe.py after "D:/claude/work/probe/canon" --label "Canon DPP 4.21"

Work on COPIES of RAWs, in a folder of their own. The report goes to
<folder>.<label>.report.md; run "before" again to start a new round.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "speciesviewer"))

# Tags whose name says "this could be a crop or an edit". Shown first.
HINTS = ("crop", "trim", "angle", "rotat", "straight", "recipe", "vrd", "dr4",
         "aspect", "orientation", "edit", "history", "nksc", "adjust", "develop",
         "processing", "software", "preview", "thumbnail")
# Tags that change by looking at a file, not by editing it.
NOISE = {"System:FileAccessDate", "System:FileInodeChangeDate", "System:FileCreateDate",
         "System:Directory", "SourceFile", "ExifTool:ExifToolVersion"}
TEXT_LIKE = {".nksc", ".xmp", ".dop", ".dr4", ".vrd", ".xml", ".txt", ".ini", ".json"}
TEXT_LIMIT = 4_000_000


def _exiftool() -> str:
    try:
        from utils.exiftool_path import exe
        return exe()
    except Exception:
        return "exiftool"


def _tags(files: list[Path]) -> dict[str, dict]:
    """{relative-free path: {group:tag: value}} via one ExifTool run."""
    if not files:
        return {}
    out = {}
    for i in range(0, len(files), 50):
        chunk = files[i:i + 50]
        res = subprocess.run([_exiftool(), "-j", "-a", "-u", "-G1", "-s", "-n",
                              "-charset", "filename=utf8", *map(str, chunk)],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace")
        try:
            rows = json.loads(res.stdout or "[]")
        except ValueError:
            rows = []
        for row in rows:
            src = os.path.normcase(os.path.normpath(row.get("SourceFile", "")))
            out[src] = {k: (v if isinstance(v, (int, float, str)) else json.dumps(v))
                        for k, v in row.items() if k not in NOISE}
    return out


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def snapshot(folder: Path) -> dict:
    files, dirs = {}, []
    for root, dnames, fnames in os.walk(folder):
        for d in dnames:
            dirs.append(str(Path(root, d).relative_to(folder)))
        for n in fnames:
            p = Path(root, n)
            st = p.stat()
            files[str(p.relative_to(folder))] = {
                "size": st.st_size,
                "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "sha256": _sha(p)}
    tags = _tags([folder / r for r in files])
    for rel, info in files.items():
        info["tags"] = tags.get(os.path.normcase(os.path.normpath(str(folder / rel))), {})
    return {"folder": str(folder), "taken": datetime.now().isoformat(timespec="seconds"),
            "files": files, "dirs": sorted(dirs)}


def _hinted(tag: str) -> bool:
    t = tag.lower()
    return any(h in t for h in HINTS)


def _short(v, n=90) -> str:
    s = str(v)
    return s if len(s) <= n else s[:n] + f"… ({len(s)} chars)"


def _text_hints(path: Path) -> list[str]:
    """Lines of a small text-like file that mention a crop or an angle."""
    try:
        if path.stat().st_size > TEXT_LIMIT:
            return []
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return []
    return [ln.strip()[:160] for ln in text.splitlines()
            if any(h in ln.lower() for h in ("crop", "trim", "angle", "rotat", "aspect"))][:40]


def compare(before: dict, after: dict, label: str) -> str:
    folder = Path(after["folder"])
    bf, af = before["files"], after["files"]
    L = [f"# What {label} did to {folder.name}", "",
         f"Before: {before['taken']} · after: {after['taken']} · folder: `{folder}`", ""]

    new_dirs = sorted(set(after["dirs"]) - set(before["dirs"]))
    gone_dirs = sorted(set(before["dirs"]) - set(after["dirs"]))
    new = sorted(set(af) - set(bf))
    gone = sorted(set(bf) - set(af))
    changed = sorted(r for r in set(af) & set(bf) if af[r]["sha256"] != bf[r]["sha256"])
    touched = sorted(r for r in set(af) & set(bf)
                     if af[r]["sha256"] == bf[r]["sha256"] and af[r]["mtime"] != bf[r]["mtime"])
    same = len(set(af) & set(bf)) - len(changed) - len(touched)

    L += ["## Summary", "",
          f"- Files changed (content): **{len(changed)}**",
          f"- Files with only a new date: {len(touched)}",
          f"- Files unchanged: {same}",
          f"- New files: **{len(new)}** · new folders: **{len(new_dirs)}**",
          f"- Files gone: {len(gone)} · folders gone: {len(gone_dirs)}", ""]

    if new_dirs or new:
        L += ["## New", ""]
        L += [f"- folder `{d}`" for d in new_dirs]
        for r in new:
            L.append(f"- `{r}` — {af[r]['size']:,} bytes")
            hint_tags = {k: v for k, v in af[r]["tags"].items() if _hinted(k)}
            for k, v in sorted(hint_tags.items()):
                L.append(f"    - {k} = {_short(v)}")
            if Path(r).suffix.lower() in TEXT_LIKE or not hint_tags:
                for ln in _text_hints(folder / r):
                    L.append(f"    - text: `{ln}`")
        L.append("")
    if gone or gone_dirs:
        L += ["## Gone", ""] + [f"- `{r}`" for r in gone_dirs + gone] + [""]
    if touched:
        L += ["## Same content, new date", ""]
        L += [f"- `{r}`: {bf[r]['mtime']} → {af[r]['mtime']}" for r in touched] + [""]

    for r in changed:
        b, a = bf[r], af[r]
        L += [f"## Changed: `{r}`", "",
              f"- size {b['size']:,} → {a['size']:,} bytes ({a['size'] - b['size']:+,})",
              f"- modified {b['mtime']} → {a['mtime']}", ""]
        bt, at = b["tags"], a["tags"]
        added = sorted(set(at) - set(bt))
        removed = sorted(set(bt) - set(at))
        diff = sorted(k for k in set(at) & set(bt) if at[k] != bt[k])
        for title, keys, fmt in (
                ("Tags added", added, lambda k: f"{k} = {_short(at[k])}"),
                ("Tags changed", diff, lambda k: f"{k}: {_short(bt[k], 50)} → {_short(at[k], 50)}"),
                ("Tags removed", removed, lambda k: f"{k} (was {_short(bt[k], 50)})")):
            if not keys:
                continue
            first = [k for k in keys if _hinted(k)]
            rest = [k for k in keys if not _hinted(k)]
            L.append(f"### {title}: {len(keys)}")
            L += [f"- **{fmt(k)}**" for k in first]
            L += [f"- {fmt(k)}" for k in rest[:200]]
            if len(rest) > 200:
                L.append(f"- … and {len(rest) - 200} more")
            L.append("")
    if not (changed or new or new_dirs or gone or gone_dirs or touched):
        L += ["Nothing changed. Did the program save? Some save only on close.", ""]
    return "\n".join(L)


def _snap_path(folder: Path) -> Path:
    return folder.parent / f"{folder.name}.before.json"


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=("before", "after"))
    ap.add_argument("folder", type=Path)
    ap.add_argument("--label", default="the program",
                    help='the program and version, e.g. "Canon DPP 4.21"')
    args = ap.parse_args(argv)
    folder = args.folder.resolve()
    if not folder.is_dir():
        print(f"Not a folder: {folder}")
        return 2
    snap = _snap_path(folder)
    if args.step == "before":
        data = snapshot(folder)
        snap.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        n = len(data["files"])
        print(f"Recorded {n} file(s) in {folder}.\nNow edit them in the program, save, "
              f"close it, and run:\n  python {Path(__file__).name} after \"{folder}\" "
              f"--label \"<program and version>\"")
        return 0
    if not snap.exists():
        print(f"No 'before' record for this folder ({snap}). Run 'before' first.")
        return 2
    before = json.loads(snap.read_text(encoding="utf-8"))
    report = compare(before, snapshot(folder), args.label)
    safe = "".join(c if c.isalnum() or c in " .-_" else "_" for c in args.label).strip()
    out = folder.parent / f"{folder.name}.{safe or 'after'}.report.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nReport written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
