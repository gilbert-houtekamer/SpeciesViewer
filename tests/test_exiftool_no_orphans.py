"""An exiftool started by SpeciesViewer stops when SpeciesViewer stops — also
when it is killed (utils.child_guard, 22 Dec 2026)."""

import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

SV = Path(__file__).resolve().parent.parent / "speciesviewer"


def _exiftool_available() -> bool:
    sys.path.insert(0, str(SV))
    from utils.exiftool_path import exe
    e = exe()
    return bool(Path(e).is_file() or shutil.which(e))


def _alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                             capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers kill(0); ps knows better.
    st = subprocess.run(["ps", "-p", str(pid), "-o", "stat="],
                        capture_output=True, text=True).stdout.strip()
    return bool(st) and not st.startswith("Z")


CHILD = textwrap.dedent("""
    import os, sys
    sys.path.insert(0, {sv!r})
    from utils.exiftool_path import exe
    import exiftool
    et = exiftool.ExifToolHelper(executable=exe(), check_execute=False)
    et.run()
    pids = [et._process.pid]
    if os.name == "nt":
        from utils.child_guard import _children
        pids += _children(et._process.pid)
    print(" ".join(map(str, pids)), flush=True)
    os._exit(3)        # like a debugger stop: no atexit, no terminate()
""")


@pytest.mark.skipif(not _exiftool_available(), reason="exiftool not installed")
def test_killed_parent_leaves_no_exiftool():
    r = subprocess.run([sys.executable, "-c", CHILD.format(sv=str(SV))],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 3, r.stderr
    pids = [int(p) for p in r.stdout.split()]
    assert pids
    deadline = time.time() + 10           # the Mac watcher looks every 2 s
    while time.time() < deadline and any(_alive(p) for p in pids):
        time.sleep(0.5)
    left = [p for p in pids if _alive(p)]
    for p in left:                        # never leave our own test behind
        subprocess.run(["taskkill", "/F", "/PID", str(p)] if os.name == "nt"
                       else ["kill", str(p)], capture_output=True)
    assert not left, f"exiftool process(es) {left} outlived their parent"


def test_guard_never_breaks_a_dead_or_missing_process():
    sys.path.insert(0, str(SV))
    from utils.child_guard import tie_to_this_process
    tie_to_this_process(None)
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    tie_to_this_process(p)                # finished already: nothing to do
