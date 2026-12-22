"""Which exiftool SpeciesViewer runs — one answer for every caller.

ONE JOB: the program to start, in this order:
  1. chosen — [Global] exiftool_path, set with Setup Checklist ▸ exiftool ▸ Locate…;
     FIRST, so a newer exiftool can be installed without a new SpeciesViewer;
  2. shipped — the exiftool folder beside SpeciesViewer.exe in the download
     (tools/svr_build_zip.py puts the pinned official version there);
  3. the PATH — by NAME: "exiftool.exe" on Windows, "exiftool" elsewhere.

Step 3 must be exactly pyexiftool's own default (constants.DEFAULT_EXECUTABLE),
which is what every caller got before this module existed. On Windows that is
"exiftool.EXE", not "exiftool": the bare name lets pyexiftool's lookup find a
.BAT wrapper first (Strawberry Perl ships one in site/bin), and the -stay_open
handshake through a batch file never answers — the app hangs on the first read.
Found by testing, 2026-10-11. Subprocess calls are unaffected either way:
Windows appends .exe to a bare name itself.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_EXE = "exiftool.exe" if sys.platform.startswith("win") else "exiftool"


def shipped() -> Path | None:
    if not getattr(sys, "frozen", False):
        return None
    p = Path(sys.executable).parent / "exiftool" / _EXE
    return p if p.is_file() else None


def chosen() -> Path | None:
    from utils.config import _config
    value = _config.get("Global", "exiftool_path", fallback="").strip()
    return Path(value) if value and Path(value).is_file() else None


# macOS: an app started from Finder gets only /usr/bin:/bin:/usr/sbin:/sbin as
# its PATH, not the Terminal's — so the ExifTool package (/usr/local/bin) and
# Homebrew (/opt/homebrew/bin) are looked for by place too (mac_port.md item 4).
_MAC_PLACES = ("/usr/local/bin/exiftool", "/opt/homebrew/bin/exiftool")


def mac_installed() -> Path | None:
    if sys.platform != "darwin" or shutil.which(_EXE):
        return None
    return next((Path(p) for p in _MAC_PLACES if Path(p).is_file()), None)


def exe() -> str:
    """What to start: a full path when shipped or chosen, else the name."""
    found = chosen() or shipped() or mac_installed()
    return str(found) if found else _EXE


def describe() -> tuple[str | None, str]:
    """(the program that will run, or None; where it comes from) — for the
    Setup Checklist. For the PATH this is what Windows itself would start."""
    if chosen():
        return str(chosen()), "chosen by you"
    if shipped():
        return str(shipped()), "shipped with SpeciesViewer"
    if mac_installed():
        return str(mac_installed()), "installed on this Mac"
    on_path = shutil.which(_EXE)
    return (on_path, "found on the PATH") if on_path else (None, "")


def _guard_pyexiftool() -> None:
    """Every exiftool that pyexiftool starts is tied to SpeciesViewer, so it
    stops when SpeciesViewer stops — also on a debugger stop, a crash or a test
    run, which skip the normal shutdown (utils.child_guard, 22 Dec 2026). Done
    here because every caller asks this module what to start; once per process."""
    try:
        import exiftool
    except ImportError:
        return
    base = exiftool.ExifTool
    if getattr(base.run, "_sv_guarded", False):
        return
    original = base.run

    def run(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        from utils.child_guard import tie_to_this_process
        tie_to_this_process(getattr(self, "_process", None))
        return result

    run._sv_guarded = True
    base.run = run


_guard_pyexiftool()
