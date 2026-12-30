"""Is DxO PhotoLab running right now? One job: answer that, cheaply, on Windows
and macOS.

Why SpeciesViewer needs to know (tested live 2026-09-29, see
docs/plans/photolab_sidecar_fight.md): any .dop SV writes wakes a running
PhotoLab, which then writes its own database out over the .xmp. When that
database is behind — a colour set in SV that PhotoLab has not read yet — the
colour is replaced by PhotoLab's old one. So while PhotoLab runs, SV holds its
.dop edits back and hands them over at "Open in PhotoLab".

A failed check answers False ("not running"): that is the old behaviour, and
it keeps SV usable on a machine without PhotoLab or without tasklist/pgrep.
"""
import logging
import subprocess
import sys
import time

logger = logging.getLogger(__name__)

_WIN_IMAGE = "DxO.PhotoLab.exe"
# The process is "DXOPhotoLab9" for an app installed by dragging (2026-12-03),
# "DxO PhotoLab" in older installs: any case, with or without the space.
_MAC_PATTERN = "dxo ?photolab"


def photolab_running() -> bool:
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {_WIN_IMAGE}", "/NH", "/FO", "CSV"],
                capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return _WIN_IMAGE.lower() in out.lower()
        if sys.platform == "darwin":
            return subprocess.run(["pgrep", "-if", _MAC_PATTERN],
                                  capture_output=True, timeout=5).returncode == 0
    except Exception as e:
        logger.warning(f"photolab_running: could not check ({e}); assuming not running")
    return False


_lately = (float("-inf"), False)      # (when asked, the answer)


def photolab_running_lately(seconds: float = 5.0) -> bool:
    """photolab_running(), asked at most once per `seconds`: the question takes about
    0.3 s on Windows, too long for every step through the pictures. For what is SHOWN
    only; before a write, ask photolab_running() itself."""
    global _lately
    if time.monotonic() - _lately[0] > seconds:
        _lately = (time.monotonic(), photolab_running())
    return _lately[1]


def photolab_command(exe, picture) -> list[str]:
    """The command that opens `picture` in THIS PhotoLab. On Windows the one PhotoLab
    registered for the file type itself ('"…\\DxO.PhotoLab.exe" --mode=openwith "%1"'):
    that is what Explorer runs, and it brings the filmstrip with the whole folder; the
    bare program opened the one picture. Asking Windows to open the file is not
    enough: a Windows update can hand CR3 and ARW to Photos (2026-12-17)."""
    exe, picture = str(exe), str(picture)
    if sys.platform.startswith("win"):
        import os
        import re
        import winreg
        ext = os.path.splitext(picture)[1].lower()
        for version in range(30, 0, -1):
            key = rf"DxO.PhotoLab{ext}.{version}\shell\open\command"
            try:
                said = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, key)
            except OSError:
                continue
            m = re.match(r'\s*"([^"]+)"\s*(.*)$', said)
            if m and os.path.normcase(m[1]) == os.path.normcase(exe):
                options = [a for a in m[2].split() if "%" not in a]
                return [exe, *options, picture]
    return [exe, picture]
