#!/usr/bin/env python3
"""Golden website test: build the demo's websites, keep them, compare two builds.

ONE JOB: prove that a code change leaves the website exactly as it was (or shows
exactly what changed). Made for the second-language work
(docs/plans/second_language_plan.md §7), useful for any website change.

    python tools/svr_site_golden.py copy  --demo "K:/SpeciesViewer Demo" --work D:/sv-golden
        once: copies the demo set to <work>/demo (the original is only READ)
    python tools/svr_site_golden.py build before --work D:/sv-golden
        rebuilds the master site and every album site (pages and blogs) of the
        copy and keeps the result as snapshot "before"
    python tools/svr_site_golden.py compare before after --work D:/sv-golden
        lists what was added, removed and changed, with the first lines of each change

A build runs in a child process with its OWN settings folder (<work>/appdata-<name>,
made fresh), so your real settings, masters and local website are never touched.
The network is switched off in that process: nothing is published to a server,
and no live translation or name lookup can make two builds differ. The website is
written to the local website of that settings folder and copied from there.

Not covered: trip websites. A trip's pages are made by its days' steps and are
only re-sent by a rebuild, so they would compare old files with old files.

INVARIANTS
  * Only <work> is written. The demo set and your own settings are only read.
  * A snapshot is never overwritten: build into a new name.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SV = REPO / "speciesviewer"
TEXT = {".html", ".htm", ".css", ".js", ".json", ".xml", ".txt", ".csv", ".ini"}
PARTS = ("Master", "Albums", "Trips", "CurrentPictures")   # what a build reads
# Parts of a file that differ between two builds of the same code: when it was
# built. Masked before comparing (the files kept in a snapshot stay as built).
VOLATILE = [re.compile(rb"\b20\d\d-\d\d-\d\d \d\d[-:]\d\d(?:[-:]\d\d)?\b")]


def _normal(data: bytes) -> bytes:
    for rx in VOLATILE:
        data = rx.sub(b"<time>", data)
    return data


def _copy(demo: Path, work: Path) -> int:
    dest = work / "demo"
    if dest.exists():
        print(f"{dest} is there already; nothing copied. Remove it to copy again.")
        return 1
    missing = [p for p in PARTS if not (demo / p).is_dir()]
    if missing:
        print(f"{demo} has no {', '.join(missing)}: is this the demo set?")
        return 1
    t0 = time.time()
    for part in PARTS:
        print(f"copying {part} …", flush=True)
        shutil.copytree(demo / part, dest / part)
    print(f"copied in {time.time() - t0:.0f}s to {dest}")
    return 0


# ── the child: one build in a sandbox ─────────────────────────────────────────

def _offline():
    """No network in this process: every connection attempt fails at once."""
    import socket

    def refuse(*_a, **_k):
        raise OSError("offline: golden website build")
    socket.create_connection = refuse
    socket.socket.connect = refuse
    socket.getaddrinfo = refuse


def _child(work: Path, name: str) -> int:
    master = work / "demo" / "Master"
    sys.path[:0] = [str(SV), str(REPO)]
    os.chdir(SV)
    _offline()

    import logging
    logging.basicConfig(filename=str(work / f"build-{name}.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")

    from engine import master_transfer as mt
    import utils.config as uc
    plan = mt.open_plan(master)
    if plan["problems"]:
        print("The demo copy is not complete:\n  " + "\n  ".join(plan["problems"]))
        return 1
    mt.write_settings(Path(uc.CONFIG_PATH), mt.settings_for(plan))
    uc._config.read(uc.CONFIG_PATH, encoding="utf-8")

    import batch.svrRebuildAllWebsites as rebuild

    class Args:
        config = ""
        apply = True
        master = True
        albums = True
        trips = False
        blogs = True
        website = True
        only = ""
        album_names = None
        only_species = None
        from_window = False

    return rebuild.main(Args(), uc._config)


# ── the parent: build, keep, compare ──────────────────────────────────────────

def _site_root(appdata: Path) -> Path:
    env = {**os.environ, "LOCALAPPDATA": str(appdata), "USERPROFILE": str(appdata),
           "HOME": str(appdata), "XDG_DATA_HOME": str(appdata)}
    env.pop("SV_MASTER", None)
    out = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, r'%s'); "
         "from utils.cache_paths import app_data_dir; print(app_data_dir())" % SV],
        env=env, capture_output=True, text=True, check=True)
    return Path(out.stdout.strip()) / "website"


def _build(work: Path, name: str) -> int:
    snap = work / "snapshots" / name
    if snap.exists():
        print(f"Snapshot {name} exists already; choose another name.")
        return 1
    if not (work / "demo" / "Master").is_dir():
        print(f"No demo copy in {work}: run the copy command first.")
        return 1
    appdata = work / f"appdata-{name}"
    shutil.rmtree(appdata, ignore_errors=True)
    appdata.mkdir(parents=True)
    env = {**os.environ, "LOCALAPPDATA": str(appdata), "USERPROFILE": str(appdata),
           "HOME": str(appdata), "XDG_DATA_HOME": str(appdata),
           "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    env.pop("SV_MASTER", None)
    t0 = time.time()
    print(f"building {name} (log: {work / f'build-{name}.log'}) …", flush=True)
    rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "_child", name,
                         "--work", str(work)], env=env).returncode
    print(f"build finished in {time.time() - t0:.0f}s, exit {rc}")
    site = _site_root(appdata)
    if not site.is_dir():
        print(f"No website was written ({site}).")
        return 1
    files = {}
    for p in sorted(site.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(site).as_posix()
        data = p.read_bytes()
        text = p.suffix.lower() in TEXT
        files[rel] = {"size": len(data),
                      "sha1": hashlib.sha1(_normal(data) if text else data).hexdigest()}
        if text:
            target = snap / "files" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    snap.mkdir(parents=True, exist_ok=True)
    (snap / "manifest.json").write_text(json.dumps(files, indent=1), encoding="utf-8")
    n_text = sum(1 for r in files if Path(r).suffix.lower() in TEXT)
    print(f"kept snapshot {name}: {len(files)} files, {n_text} of them text, in {snap}")
    return rc


def _compare(work: Path, a: str, b: str, show: int) -> int:
    snaps = work / "snapshots"
    ma = json.loads((snaps / a / "manifest.json").read_text(encoding="utf-8"))
    mb = json.loads((snaps / b / "manifest.json").read_text(encoding="utf-8"))
    added = sorted(set(mb) - set(ma))
    removed = sorted(set(ma) - set(mb))
    changed = sorted(r for r in set(ma) & set(mb) if ma[r]["sha1"] != mb[r]["sha1"])
    print(f"{a}: {len(ma)} files   {b}: {len(mb)} files")
    print(f"added {len(added)}, removed {len(removed)}, changed {len(changed)}")
    for title, rows in (("ADDED", added), ("REMOVED", removed)):
        if rows:
            print(f"\n{title}:")
            for r in rows[:show]:
                print(f"  {r}")
            if len(rows) > show:
                print(f"  … and {len(rows) - show} more")
    if changed:
        print("\nCHANGED:")
        for r in changed[:show]:
            fa, fb = snaps / a / "files" / r, snaps / b / "files" / r
            if not (fa.is_file() and fb.is_file()):
                print(f"  {r}  (binary: {ma[r]['size']} → {mb[r]['size']} bytes)")
                continue
            la = _normal(fa.read_bytes()).decode("utf-8", "replace").splitlines()
            lb = _normal(fb.read_bytes()).decode("utf-8", "replace").splitlines()
            diff = [d for d in difflib.unified_diff(la, lb, lineterm="", n=0)
                    if not d.startswith(("---", "+++", "@@"))]
            print(f"  {r}  ({len(diff)} lines differ)")
            for d in diff[:6]:
                print(f"      {ascii(d[:160])[1:-1]}")
        if len(changed) > show:
            print(f"  … and {len(changed) - show} more")
    same = not (added or removed or changed)
    print("\nIDENTICAL." if same else "")
    return 0 if same else 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("copy", "build", "compare", "_child"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--demo", type=Path)
    ap.add_argument("--show", type=int, default=30, help="how many files to list per kind")
    a = ap.parse_args()
    work = a.work.resolve()
    if a.command == "copy":
        if not a.demo:
            ap.error("copy needs --demo")
        work.mkdir(parents=True, exist_ok=True)
        return _copy(a.demo, work)
    if a.command == "build" and len(a.names) == 1:
        return _build(work, a.names[0])
    if a.command == "_child" and len(a.names) == 1:
        return _child(work, a.names[0])
    if a.command == "compare" and len(a.names) == 2:
        return _compare(work, *a.names, a.show)
    ap.error("build takes one name, compare takes two")
    return 2


if __name__ == "__main__":
    sys.exit(main())
