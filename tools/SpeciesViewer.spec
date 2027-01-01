# PyInstaller recipe for the release ZIP: Windows (one folder) and macOS (an .app).
#
#   python tools/svr_build_zip.py        <- builds with this file, adds exiftool
#                                           and "Read me first.txt", and zips it
#
# The two licence build rules (reasoning in docs/licensing_background.md):
#   1. one FOLDER, never one file — Qt6, LibRaw (raw_r.dll), libheif stay
#      replaceable files, which is what their LGPL licences ask for;
#   2. no libx265 — that HEIC *encoder* is GPLv2; SpeciesViewer only decodes
#      HEIC, so it uses pi-heif, which has no encoder (since 2026-12-29:
#      pillow-heif's libheif does not load without libx265, so leaving only that
#      file out broke HEIC on Windows). On a Mac the library is left out WHOLE;
#      macOS reads HEIC itself (utils/heic_read.py).
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent            # repo root (this file is in tools/)
SV = ROOT / "speciesviewer"

# SpeciesViewer.py puts speciesviewer/ on sys.path, so its packages are
# top-level (gui, engine, …). Include every module: a few are imported by
# name at run time (gui.place_sync, gui.connection_status, …) and PyInstaller
# cannot see those.
OWN_PACKAGES = ["gui", "engine", "utils", "db", "widgets", "settings",
                "dialogs", "batch"]
# collect_submodules imports by name, so speciesviewer/ must be on the path
# HERE (pathex below only helps the Analysis). Without it every package came
# back EMPTY, silently: the 0.5.1.dev package lacked gui.master_move_undo and
# gui.connection_status, and died after the splash (laptop, 2026-11-28).
import sys
if str(SV) not in sys.path:
    sys.path.insert(0, str(SV))
hidden = []
for p in OWN_PACKAGES:
    found = collect_submodules(p)
    if len(found) < 2:
        raise SystemExit(f"collect_submodules({p!r}) found {len(found)} module(s): "
                         f"is speciesviewer/ on the path?")
    hidden += found

# Resources the code finds relative to the speciesviewer/ folder
# (Path(__file__).parent.parent / "dist", …). In the build that folder is
# _internal/, so each goes to the same relative place.
datas = [
    (str(SV / "assets"), "assets"),
    (str(SV / "HTMLtemplates"), "HTMLtemplates"),
    (str(SV / "dist" / "installation files"), "dist/installation files"),
    (str(SV / "dist" / "includes web"), "dist/includes web"),
    (str(SV / "gui" / "sv_exiftool.config"), "gui"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "NOTICE.md"), "."),
]
# Help ▸ Reference Manual: the one-page manual, built by svr_build_zip.py just
# before this runs (utils/manual_path.py looks in _internal/manual/).
MANUAL = ROOT / "docs" / "manual" / "SpeciesViewer_Manual.html"
if MANUAL.is_file():
    datas.append((str(MANUAL), "manual"))
# Help ▸ Getting Started: its page and pictures (utils/manual_path.py looks in
# _internal/manual/getstarted/).
GETSTARTED = ROOT / "docs" / "manual" / "getstarted"
if (GETSTARTED / "get-started.html").is_file():
    datas.append((str(GETSTARTED / "get-started.html"), "manual/getstarted"))
    datas.append((str(GETSTARTED / "images"), "manual/getstarted/images"))

# On macOS a release leaves the HEIC library out (macOS reads HEIC itself, 26 of 26 test files the
# same, 2026-12-04). tools/svr_build_zip.py --internal (SV_KEEP_X265=1) keeps
# it, for a build that is not handed out.
import os
_MAC_HEIF_OUT = (["pi_heif"] if sys.platform == "darwin"
                 and os.environ.get("SV_KEEP_X265") != "1" else [])

a = Analysis(
    [str(SV / "SpeciesViewer.py")],
    pathex=[str(SV), str(ROOT)],
    datas=datas,
    hiddenimports=hidden,
    # Development-only packages that may be installed in the venv, and
    # pillow-heif, which pi-heif replaced (rule 2); on a Mac also pi-heif.
    excludes=["pillow_heif", "pytest", "black", "ruff", "bm3d", "PyInstaller"] + _MAC_HEIF_OUT,
)
if os.environ.get("SV_KEEP_X265") != "1":
    _out = ("libx265",) + (("pi_heif", "libheif", "libde265") if _MAC_HEIF_OUT else ())
    a.binaries = [b for b in a.binaries if not any(o in b[0].lower() for o in _out)]
    a.datas = [d for d in a.datas if not any(o in d[0].lower() for o in _out)]

pyz = PYZ(a.pure)
MAC = sys.platform == "darwin"
ICON = SV / "assets" / "icon" / ("speciesviewer.icns" if MAC else "speciesviewer.ico")
# svr_build_zip.py --sign (Mac): the certificate to sign with, and the exceptions
# the app needs under Apple's stricter runtime, which only a real signature
# switches on. Without --sign: ad hoc, as before.
SIGN = (os.environ.get("SV_SIGN_IDENTITY") or None) if MAC else None
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="SpeciesViewer",
    icon=str(ICON),             # the .exe in File Explorer / the app in Finder
    # No console window for users. For a crash hunt, set True and rebuild:
    # the traceback then shows instead of vanishing.
    console=False,
    codesign_identity=SIGN,
    entitlements_file=str(ROOT / "tools" / "entitlements.plist") if SIGN else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SpeciesViewer")

# macOS: an .app bundle around the same folder. Its name is what the menu bar
# shows (from source it says "Python", docs/plans/mac_port.md item 3).
if MAC:
    from utils.version import __version__
    app = BUNDLE(
        coll,
        name="SpeciesViewer.app",
        icon=str(ICON),
        bundle_identifier="com.speciesviewer.app",
        info_plist={
            "CFBundleName": "SpeciesViewer",
            "CFBundleDisplayName": "SpeciesViewer",
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "15.0",
            # F1 (gui/help_f1.py) moves the manual tab already open in Safari or
            # Chrome. Without this text macOS refuses without asking, and F1
            # falls back to a new tab each time. Shown in macOS's question.
            "NSAppleEventsUsageDescription":
                "F1 opens the SpeciesViewer manual at the part about the window "
                "you are in, reusing the manual tab already open in your browser.",
        },
    )
