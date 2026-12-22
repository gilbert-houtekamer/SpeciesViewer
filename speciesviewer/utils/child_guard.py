"""Stop a helper program when SpeciesViewer stops — also when it is killed.

ONE JOB: tie a child process (and whatever it starts itself) to this process,
so it cannot outlive SpeciesViewer.

⚠ WHY. ExifTool in -stay_open mode keeps reading its input even after the
program that started it has gone ("keep reading … even after reaching the end
of file", ExifTool's own documentation). SpeciesViewer stops its helpers on a
normal exit, but a debugger stop, a crash, Task Manager or a test run skips
that — and every such exit left one or two exiftool processes behind: ~70 on
BigBoy by 22 Dec 2026 (Strawberry's exiftool.exe starts a second copy of
itself). They hold folders open: one blocked moving the Demo master.

HOW
- Windows: a job object that kills its processes when its last handle closes.
  The handle lives only in this process, so Windows closes it — and the job
  ends its members — however SpeciesViewer ends. The child is put in the job
  right after it started, then every process it has started meanwhile; what
  any of them starts later joins by itself.
- macOS (and other non-Linux Unix): a tiny `sh` watcher per child: when
  SpeciesViewer is gone it stops the child. It checks the child is still an
  exiftool/perl before it stops anything, so a reused process number is never
  hit, and it ends by itself when the child ends normally.
- Linux: pyexiftool already asks the kernel for this (PR_SET_PDEATHSIG).

Never raises: a guard that cannot be set up is logged, and the helper runs as
before.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys

logger = logging.getLogger("speciesviewer")

_job = None              # Windows job handle, kept for the life of the process


def tie_to_this_process(popen) -> None:
    """Make `popen`'s process stop when this process stops."""
    try:
        if popen is None or popen.poll() is not None:
            return
        if sys.platform.startswith("win"):
            _tie_windows(popen.pid)
        elif sys.platform.startswith("linux"):
            return
        else:
            _tie_posix(popen.pid)
    except Exception as e:                      # never break the helper itself
        logger.debug(f"child_guard: could not tie process {getattr(popen, 'pid', '?')}: {e}")


# ── Windows ────────────────────────────────────────────────────────────────
def _windows_job():
    global _job
    if _job is not None:
        return _job
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    job = k32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), "CreateJobObject")

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                    ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    JobObjectExtendedLimitInformation = 9
    info = EXTENDED()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int,
                                            wintypes.LPVOID, wintypes.DWORD)
    if not k32.SetInformationJobObject(job, JobObjectExtendedLimitInformation,
                                       ctypes.byref(info), ctypes.sizeof(info)):
        raise OSError(ctypes.get_last_error(), "SetInformationJobObject")
    _job = job
    return job


def _assign(pid: int) -> None:
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    PROCESS_SET_QUOTA, PROCESS_TERMINATE = 0x0100, 0x0001
    h = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
    if not h:
        return                                    # gone already
    try:
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        if not k32.AssignProcessToJobObject(_windows_job(), h):
            logger.debug(f"child_guard: AssignProcessToJobObject({pid}) failed: "
                         f"{ctypes.get_last_error()}")
    finally:
        k32.CloseHandle(h)


def _children(pid: int) -> list[int]:
    """Every process started by `pid`, and by those, as Windows lists them now."""
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    parent_of = {}
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            parent_of[e.th32ProcessID] = e.th32ParentProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        kids = [c for c, par in parent_of.items() if par == p and c != p and c not in out]
        out += kids
        todo += kids
    return out


def _tie_windows(pid: int) -> None:
    _assign(pid)                     # from now on, what it starts joins by itself
    for child in _children(pid):     # what it started before that
        _assign(child)


# ── macOS / Unix ───────────────────────────────────────────────────────────
_WATCH = (
    'while kill -0 "$1" 2>/dev/null && kill -0 "$2" 2>/dev/null; do sleep 2; done; '
    'if ! kill -0 "$1" 2>/dev/null && ps -p "$2" -o comm= 2>/dev/null | grep -qiE "exiftool|perl"; '
    'then kill "$2" 2>/dev/null; fi')


def _tie_posix(pid: int) -> None:
    subprocess.Popen(["/bin/sh", "-c", _WATCH, "sv-watch", str(os.getpid()), str(pid)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
