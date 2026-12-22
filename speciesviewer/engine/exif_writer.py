import logging
import os
import re
import subprocess
from utils import no_window
import tempfile
import threading
from pathlib import Path
from typing import Iterable, Union
from utils.exiftool_path import exe as exiftool_exe

logger = logging.getLogger("speciesviewer")

# exiftool's own summary line, e.g. "1 image files updated" / "0 image files
# updated". The COUNT is what matters: the first check here asked only whether
# the word "updated" appeared, which "0 image files updated" satisfies — so a
# refused write read as a successful one, the caller recorded a colour that was
# never on disk, and the CSV quietly disagreed with the sidecar from then on.
# That is how 184 pictures on one trip came to claim a colour their .xmp did not
# have. Count, never substring.
_COUNT_RE = re.compile(r"(\d+)\s+image files\s+(?:updated|created)")


def _reports_success(out: str) -> bool:
    """True only when exiftool says it actually wrote something and reports no
    failure. "created" counts: writing the first tag to a picture with no sidecar
    makes one, and exiftool then says "1 image files created"."""
    if not out:
        return False
    written = sum(int(n) for n in _COUNT_RE.findall(out))
    refused = ("weren't updated" in out
               or "due to errors" in out
               or out.strip().startswith("Error"))
    return written > 0 and not refused

# On Windows the Perl wrapper transcodes argv through the active ANSI code page
# before exiftool's own -charset directive can interpret it, so non-ASCII values
# in command-line args (e.g. ü) are silently replaced with '?'. Passing the same
# args via -@ argfile avoids the transcode: exiftool reads the file's raw bytes
# and respects -charset utf8.
# ── persistent writer ─────────────────────────────────────────────────────────
# Starting exiftool costs ~270 ms; the write itself costs almost nothing. That is
# invisible in a batch (one spawn for the lot) but it IS the delay felt when
# culling one picture at a time in the large viewer — colour, next, colour, next.
# One stay_open process, kept for the life of the app, removes it.
#
# encoding="utf-8" is not optional. The argfile below exists because Windows
# transcodes argv through the ANSI code page and silently turns "ü" into "?";
# stay_open passes arguments over a pipe instead, and this is what makes that
# pipe UTF-8. Same protection, different route.
#
# Mirrors gui/preview_extract's reader: a lock, a lazy start, and a drop on any
# failure so the next call restarts clean.
_writer_lock = threading.Lock()
_writer = None


def _get_writer():
    """A running ExifToolHelper for writing. Caller must hold _writer_lock."""
    global _writer
    if _writer is not None and _writer.running:
        return _writer
    import exiftool
    _writer = exiftool.ExifToolHelper(
        executable=exiftool_exe(),
        common_args=["-charset", "utf8", "-charset", "filename=utf8"],
        encoding="utf-8", check_execute=False)
    _writer.run()
    return _writer


def _drop_writer():
    """Tear down a wedged writer. Caller must hold _writer_lock."""
    global _writer
    try:
        if _writer is not None and _writer.running:
            _writer.terminate()
    except Exception:
        pass
    _writer = None


def close_persistent_writer():
    """Shut the shared writer down (app exit). Safe to call when none is open."""
    with _writer_lock:
        _drop_writer()


# Also at interpreter exit: the main window closes it on a normal quit, but a
# test run or a script never opens that window, and left one exiftool behind
# per run (22 Dec 2026). A killed process is covered by utils.child_guard.
import atexit as _atexit
_atexit.register(close_persistent_writer)


def _write_via_persistent(filepath, args) -> bool:
    """One write through the shared process. False means 'not done' — the
    caller then falls back to a fresh subprocess, so a broken helper can never
    turn into a lost edit."""
    with _writer_lock:
        try:
            et = _get_writer()
            out = et.execute(*args, str(filepath)) or ""
        except Exception as e:
            logger.warning(f"persistent exiftool write failed for "
                           f"{Path(filepath).name}: {e}")
            _drop_writer()
            return False
        # check_execute=False, so a failure is reported in the text rather than
        # raised. "0 image files updated" is a failure with a zero exit code —
        # exactly the kind that would otherwise pass unnoticed. See _reports_success.
        if not _reports_success(out):
            logger.warning(f"persistent exiftool write did not update "
                           f"{Path(filepath).name}: {out.strip()[:200]}")
            return False
        return True


def exiftool_write(
    filepath: Union[str, Path],
    exif_args: Iterable[str],
    *,
    overwrite_original: bool = True,
    persistent: bool = True,
) -> None:
    args = list(exif_args)
    if overwrite_original:
        args.append("-overwrite_original")

    if persistent and _write_via_persistent(filepath, args):
        return

    fd, tmp_path = tempfile.mkstemp(prefix="exiftool_args_", suffix=".txt", text=False)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as tmp:
            for arg in args:
                tmp.write(arg + "\n")
        cmd = [
            exiftool_exe(),
            "-charset", "utf8",
            "-charset", "filename=utf8",
            "-@", tmp_path,
            str(filepath),
        ]
        res = no_window.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            text=True,
            encoding="utf-8",
        )
        # check=True only catches a non-zero exit. A refused write exits ZERO and
        # says so in its output ("0 image files updated"), so the same count check
        # the persistent path uses has to run here too — otherwise the fallback,
        # which exists to rescue a failed write, becomes a second way to lose one
        # silently.
        if not _reports_success(res.stdout):
            raise RuntimeError(
                f"exiftool did not write {Path(filepath).name}: "
                f"{(res.stdout or res.stderr or '').strip()[:200]}")
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def exiftool_read_json(option_args, files) -> list[dict]:
    """Read tags of a few `files` as exiftool -j gives them, through the shared
    stay-open process (no ~270 ms start per call — a master move reads a
    picture's Lightroom fields this way). Falls back to a fresh process."""
    import json
    files = [str(f) for f in files]
    if not files:
        return []
    with _writer_lock:
        try:
            out = _get_writer().execute("-j", *option_args, *files) or ""
            return json.loads(out) if out.strip() else []
        except Exception as e:
            logger.warning(f"persistent exiftool read failed: {e}")
            _drop_writer()
    res = run_exiftool_files(["-j"] + list(option_args), files)
    try:
        return json.loads(res.stdout or "[]")
    except ValueError:
        return []


def exiftool_write_batch(items, *, overwrite_original: bool = True) -> int:
    """Write DIFFERENT tags to many files in ONE exiftool run.

    `items` is [(filepath, [args…]), …]. run_exiftool_files covers the common
    case where every file gets the SAME value; this covers the other one — a GPS
    backfill gives each picture its own coordinates, so there is nothing to
    share.

    Uses -@ argfile with -execute between commands: exiftool runs each command
    in sequence inside a single process. Spawning exiftool costs ~270 ms and the
    write itself almost nothing, so N files go from N spawns to one.

    Everything travels in the argfile, which is also what keeps a long file list
    clear of the Windows command-line limit. Returns the number of commands sent.
    """
    items = [(str(f), list(a)) for f, a in items if a]
    if not items:
        return 0

    fd, tmp_path = tempfile.mkstemp(prefix="exiftool_batch_", suffix=".txt", text=False)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as tmp:
            for filepath, args in items:
                for arg in args:
                    tmp.write(arg + "\n")
                if overwrite_original:
                    tmp.write("-overwrite_original\n")
                tmp.write(filepath + "\n")
                tmp.write("-execute\n")
        cmd = [exiftool_exe(), "-charset", "utf8", "-charset", "filename=utf8",
               "-@", tmp_path]
        proc = no_window.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding="utf-8")
        if proc.returncode:
            logger.warning(
                f"exiftool batch write: {len(items)} command(s), exit "
                f"{proc.returncode}: {(proc.stderr or '').strip()[:300]}")
        return len(items)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def run_exiftool_files(option_args, files, *, pre_args=None, timeout=None):
    """Run exiftool with `option_args` over many `files`, passing EVERYTHING
    (options + file paths) through a -@ argfile. This avoids the OS command-line
    length limit (~32 KB on Windows) that silently breaks a single exiftool call
    over hundreds of files — the cause of '0 sidecars' on a big card. `pre_args`
    go on the command line BEFORE -@ (e.g. ["-config", path]). `timeout` is passed
    to subprocess (None = wait, as a batch write should); give it a value when the
    caller is the GUI thread, where a wedged exiftool would freeze the window.
    Returns the CompletedProcess (stdout/stderr captured)."""
    files = [str(f) for f in files]
    fd, arg_path = tempfile.mkstemp(prefix="exiftool_files_", suffix=".txt", text=False)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            for token in list(option_args) + files:
                f.write(token + "\n")
        cmd = ([exiftool_exe()] + list(pre_args or [])
               + ["-charset", "utf8", "-charset", "filename=utf8", "-@", arg_path])
        return no_window.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding="utf-8", timeout=timeout)
    finally:
        try:
            os.remove(arg_path)
        except OSError:
            pass


def run_exiftool_files_parallel(option_args, files, *, pre_args=None, timeout=None):
    """run_exiftool_files split over several exiftool processes at once — the same
    options on every chunk. exiftool handles its file list one file at a time, so a
    batch WRITE of a few hundred sidecars (~20 ms each) is CPU-bound in a single
    process; chunks across the physical cores (auto_worker_count, as the reads do)
    cut 300 sidecars from ~6 s to ~1.2 s on SmallBoy. Small lists stay one process.
    Returns one CompletedProcess per chunk, in chunk order (a JSON read gives one
    array per chunk — parse each)."""
    return run_exiftool_groups_parallel([(option_args, files)], pre_args=pre_args,
                                        timeout=timeout)[0]


def run_exiftool_groups_parallel(groups, *, pre_args=None, timeout=None):
    """Several (option_args, files) groups — e.g. one per distinct set of tags to
    write — in ONE pool of exiftool processes, so the groups run side by side
    instead of one after another (two groups in turn cost ~2 s extra on 300
    sidecars). Workers come from the TOTAL file count; each group gets a share of
    them in proportion to its size. Returns, per group, its list of CompletedProcess."""
    from concurrent.futures import ThreadPoolExecutor
    from engine.exifcache import auto_worker_count
    groups = [(list(a), [str(f) for f in fs]) for a, fs in groups]
    total = sum(len(fs) for _, fs in groups)
    if not total:
        return [[] for _ in groups]
    n = auto_worker_count(total)
    jobs = []                                   # (group index, args, chunk)
    for gi, (args, fs) in enumerate(groups):
        if not fs:
            continue
        k = max(1, min(len(fs), round(n * len(fs) / total)))
        jobs += [(gi, args, fs[i::k]) for i in range(k)]
    with ThreadPoolExecutor(max(1, min(n, len(jobs)))) as ex:
        done = list(ex.map(lambda j: run_exiftool_files(
            j[1], j[2], pre_args=pre_args, timeout=timeout), jobs))
    out = [[] for _ in groups]
    for (gi, _, _), r in zip(jobs, done):
        out[gi].append(r)
    return out
