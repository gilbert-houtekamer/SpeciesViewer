#!/usr/bin/env python3
"""Build the SpeciesViewer ZIP (0.4 order, 2026-10-11).

ONE JOB: PyInstaller one-folder build from tools/SpeciesViewer.spec, the pinned
official exiftool beside the .exe, then one ZIP of that folder, named after the
version. Everything lands in build/ (git-ignored); the source tree is not
touched.

    python tools/svr_build_zip.py [--exiftool-zip PATH]
    python tools/svr_build_zip.py --sign      # Mac, to hand out: signed, checked by Apple

exiftool: the official Windows 64-bit package from exiftool.org, pinned in
tools/exiftool_pin.json (version + SHA-256). The download itself is not in git;
it is looked for in build/vendor/ and in your Downloads folder, or given with
--exiftool-zip. Any other file is refused — the ZIP ships the version we
tested. It lands in <SpeciesViewer>/exiftool/, where utils/exiftool_path.py
finds it (a copy chosen with Locate… still wins, for upgrades).
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
PIN = json.loads((ROOT / "tools" / "exiftool_pin.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ROOT / "speciesviewer"))
from utils.version import __version__  # noqa: E402


def find_exiftool_zip(given: str | None) -> Path:
    candidates = [Path(given)] if given else [
        BUILD / "vendor" / PIN["zip"], Path.home() / "Downloads" / PIN["zip"]]
    for c in candidates:
        if c.is_file():
            return c
    raise SystemExit(
        f"FAILED: {PIN['zip']} not found (looked in: "
        f"{', '.join(str(c) for c in candidates)}).\n"
        f"Download exiftool {PIN['version']}, Windows 64-bit, from exiftool.org.")


def check_exiftool_zip(zip_path: Path) -> None:
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if digest != PIN["sha256"]:
        raise SystemExit(
            f"FAILED: {zip_path} is not the pinned exiftool {PIN['version']} "
            f"(SHA-256 {digest}, expected {PIN['sha256']}). A newer version: test "
            f"it, then update tools/exiftool_pin.json.")


def install_exiftool(zip_path: Path, app_folder: Path) -> str:
    """Unpack into <app>/exiftool/, rename exiftool(-k).exe → exiftool.exe as
    exiftool.org instructs, and return the version it reports."""
    target = app_folder / "exiftool"
    if target.exists():
        shutil.rmtree(target)
    with zipfile.ZipFile(zip_path) as z:
        top = z.namelist()[0].split("/")[0]          # exiftool-13.59_64/
        for member in z.namelist():
            rel = member[len(top) + 1:]
            if not rel or member.endswith("/"):
                continue
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(member))
    (target / "exiftool(-k).exe").rename(target / "exiftool.exe")
    out = subprocess.run([str(target / "exiftool.exe"), "-ver"],
                         capture_output=True, text=True, timeout=60)
    return out.stdout.strip()


OWN_PACKAGES = ("gui", "engine", "utils", "db", "widgets", "settings", "dialogs", "batch")


def missing_own_modules(pyz_toc: Path) -> list[str]:
    """Our own modules (speciesviewer/<package>/*.py) that are not in the
    build's PYZ table of contents."""
    import re
    text = pyz_toc.read_text(encoding="utf-8", errors="replace")
    have = set(re.findall(r"'((?:%s)(?:\.[A-Za-z_0-9]+)*)'" % "|".join(OWN_PACKAGES), text))
    sv = ROOT / "speciesviewer"
    want = set()
    for pkg in OWN_PACKAGES:
        for f in (sv / pkg).rglob("*.py"):
            parts = f.relative_to(sv).with_suffix("").parts
            if "__pycache__" in parts:
                continue
            if parts[-1] == "__init__":
                parts = parts[:-1]
            want.add(".".join(parts))
    return sorted(want - have)


def heic_reader_problem(internal: Path) -> str:
    """Can Windows load the HEIC library from the build itself? "" when it can.
    Up to 0.6.4b5 it could not (a DLL it needs was left out), while everything
    worked from source, so no HEIC opened in any release and nobody noticed."""
    libs = list(internal.glob("libheif*.dll"))
    if not libs or not list(internal.glob("_pi_heif*.pyd")):
        return "the HEIC library is not in the build"
    # In a process of its own, looking only in the build's folder and Windows'.
    code = "import ctypes, sys; ctypes.WinDLL(sys.argv[1], winmode=0x1100)"
    r = subprocess.run([sys.executable, "-I", "-c", code, str(libs[0].resolve())],
                       capture_output=True, text=True)
    return "" if r.returncode == 0 else r.stderr.strip().splitlines()[-1]


def finish_mac(dist: Path, work: Path, manual_name: str, t0: float,
               internal: bool = False, signed: bool = False,
               sent: str | None = None) -> int:
    """macOS: the same build rules checked inside SpeciesViewer.app, then one
    ZIP made with ditto — it keeps the symbolic links inside Qt's frameworks,
    which a plain ZIP turns into copies (and a broken app). The bundle is not
    changed after PyInstaller signed it: a change breaks the signature. With
    `signed` Apple checks the app first, and its approval is attached (that is
    allowed) BEFORE the app goes into the ZIP (tools/svr_mac_sign.py).
    No exiftool inside: on a Mac it is installed with its own package
    (utils/exiftool_path.py also looks in /usr/local/bin and /opt/homebrew/bin)."""
    app = dist / "SpeciesViewer.app"
    if not app.is_dir():
        print(f"FAILED: {app} was not made")
        return 1
    x265 = [p.name for p in app.rglob("*x265*")] + [
        p.name for p in app.rglob("*pi*_heif*")]
    if x265 and not internal:
        print(f"FAILED: libx265 / a HEIC library found in the build: {x265[:5]}. On a "
              f"Mac macOS reads HEIC; --internal builds one with them for own testing.")
        return 1
    if not any(app.rglob(f"manual/{manual_name}")):
        print("FAILED: the reference manual is missing from the build")
        return 1
    missing = missing_own_modules(work / "SpeciesViewer" / "PYZ-00.toc")
    if missing:
        print(f"FAILED: {len(missing)} of our own module(s) not in the build: "
              f"{', '.join(missing)}")
        return 1
    check = subprocess.run(["codesign", "--verify", "--deep", str(app)],
                           capture_output=True, text=True)
    if check.returncode:
        print(f"FAILED: the app's signature does not verify: {check.stderr.strip()}")
        return 1
    if signed:
        import svr_mac_sign as mac_sign
        try:
            mac_sign.verify(app)
            mac_sign.notarise(app, work, sent=sent)
        except mac_sign.SignError as e:
            print(f"FAILED: {e}\nNo ZIP was made.")
            return 1
    # The ZIP holds one folder, as on Windows: the app with "Read me first.txt"
    # (ExifTool, the Mac's first-start block, first steps), LICENSE and NOTICE
    # beside it. The app is copied with ditto, which keeps its links and its
    # signature; the app itself is not touched.
    # Its own place: PyInstaller's dist/SpeciesViewer folder sits beside the app.
    folder = BUILD / "mac-package" / "SpeciesViewer"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    rc = subprocess.call(["ditto", str(app), str(folder / app.name)])
    if rc:
        print(f"FAILED: ditto could not copy the app ({rc})")
        return rc
    shutil.copy2(ROOT / "tools" / "Read me first (Mac).txt", folder / "Read me first.txt")
    for name in ("LICENSE", "NOTICE.md"):
        shutil.copy2(ROOT / name, folder / name)
    zip_path = BUILD / f"SpeciesViewer-{__version__}-macos{'-internal' if internal else ''}.zip"
    zip_path.unlink(missing_ok=True)
    rc = subprocess.call(["ditto", "-c", "-k", "--keepParent", str(folder), str(zip_path)])
    if rc:
        print(f"FAILED: ditto could not zip the app ({rc})")
        return rc
    files = sum(1 for p in app.rglob("*") if p.is_file())
    size = zip_path.stat().st_size / 1e6
    print(f"OK {zip_path}\n  {folder}\n  {files} files, {size:.0f} MB zipped, "
          f"Read me first.txt beside the app, "
          f"no exiftool (installed separately on a Mac) - {time.time() - t0:.0f} s")
    if internal:
        print("  INTERNAL build: contains the HEIC library - for own testing")
    if not signed:
        print("  NOT SIGNED: other Macs refuse it at the first start - for own testing")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--exiftool-zip", help=f"path to {PIN['zip']}")
    ap.add_argument("--internal", action="store_true",
                    help="macOS: a build for own testing, not to hand out — keeps "
                         "libx265, which the Mac's HEIC reader is linked to")
    ap.add_argument("--sign", action="store_true",
                    help="macOS: sign the app and have Apple check it, for a ZIP to "
                         "hand out (docs/plans/mac_signing_plan.md)")
    ap.add_argument("--sent", metavar="NUMBER",
                    help="with --sign: do not build; finish the app that was built and sent "
                         "to Apple before, under this number")
    args = ap.parse_args()
    import os
    if args.sent and not args.sign:
        print("FAILED: --sent goes with --sign")
        return 1
    sys.path.insert(0, str(ROOT / "tools"))
    os.environ.pop("SV_SIGN_IDENTITY", None)
    if args.sign:                    # fail fast: before the long PyInstaller run
        if sys.platform != "darwin" or args.internal:
            print("FAILED: --sign is for a Mac build to hand out, not with --internal")
            return 1
        import svr_mac_sign as mac_sign
        try:
            os.environ["SV_SIGN_IDENTITY"] = mac_sign.check_ready()
        except mac_sign.SignError as e:
            print(f"FAILED: {e}")
            return 1
        # Signing and Apple's check take a while; a Mac that sleeps does neither.
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    if args.internal:
        os.environ["SV_KEEP_X265"] = "1"
    t0 = time.time()
    windows = sys.platform.startswith("win")
    if windows:                      # fail fast: before the long PyInstaller run
        exiftool_zip = find_exiftool_zip(args.exiftool_zip)
        check_exiftool_zip(exiftool_zip)

    dist, work = BUILD / "pyinstaller-dist", BUILD / "pyinstaller-work"
    # Help ▸ Reference Manual ships the one-page manual. It must work offline
    # (no CDN on a trip), so the diagrams' script has to be inlined.
    import svr_manual_build as manual
    if args.sent:
        return finish_mac(dist, work, manual.DEFAULT_OUT.name, t0, signed=True,
                          sent=args.sent)
    if not manual.MERMAID_LOCAL.is_file():
        print("FAILED: the manual's diagram script is not vendored, so Help > "
              "Reference Manual would need internet.\n"
              "  Run once: python tools/svr_manual_build.py --vendor-mermaid")
        return 1
    manual.build(manual.MANUAL_DIR, manual.DEFAULT_OUT)
    print(f"Manual built: {manual.DEFAULT_OUT}")
    import svr_md_preview as md_preview             # Help ▸ Getting Started
    print(f"Getting Started built: {md_preview.build_getstarted()}")

    rc = subprocess.call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                          "--distpath", str(dist), "--workpath", str(work),
                          str(ROOT / "tools" / "SpeciesViewer.spec")])
    if rc:
        print(f"PyInstaller failed ({rc})")
        return rc
    if sys.platform == "darwin":
        return finish_mac(dist, work, manual.DEFAULT_OUT.name, t0, args.internal,
                          args.sign)
    folder = dist / "SpeciesViewer"
    # Build rule 2 (NOTICE.md): the GPLv2 HEIC encoder must not ship.
    x265 = [p.name for p in folder.rglob("*x265*")]
    if x265:
        print(f"FAILED: libx265 found in the build: {x265}")
        return 1
    if not (folder / "_internal" / "manual" / manual.DEFAULT_OUT.name).is_file():
        print("FAILED: the reference manual is missing from the build")
        return 1
    if windows and (problem := heic_reader_problem(folder / "_internal")):
        print(f"FAILED: HEIC pictures would not open in this build: {problem}")
        return 1
    if not (folder / "_internal" / "manual" / "getstarted" / "get-started.html").is_file():
        print("FAILED: the Getting Started guide is missing from the build")
        return 1
    # Build rule 3: every module of our own packages is in the build — some are
    # only imported by name at run time, and one missing (gui.master_move_undo,
    # 2026-11-28) killed the program right after the splash.
    missing = missing_own_modules(work / "SpeciesViewer" / "PYZ-00.toc")
    if missing:
        print(f"FAILED: {len(missing)} of our own module(s) not in the build: "
              f"{', '.join(missing)}")
        return 1
    # matplotlib comes along only because pygbif imports it; its demo pictures
    # (grace_hopper.jpg, …) are no use to anyone and look odd in the folder.
    shutil.rmtree(folder / "_internal" / "matplotlib" / "mpl-data" / "sample_data",
                  ignore_errors=True)
    exiftool_note = "no exiftool (not Windows: install it with the system)"
    if windows:
        version = install_exiftool(exiftool_zip, folder)
        if version != PIN["version"]:
            print(f"FAILED: the shipped exiftool reports {version!r}, "
                  f"expected {PIN['version']}")
            return 1
        exiftool_note = f"exiftool {version}"
    # "Read me first.txt": start, the Windows warning, first steps.
    shutil.copy2(ROOT / "tools" / "Read me first.txt", folder / "Read me first.txt")
    for name in ("LICENSE", "NOTICE.md"):      # beside the .exe, where people look
        shutil.copy2(ROOT / name, folder / name)
    platform = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
    zip_base = BUILD / f"SpeciesViewer-{__version__}-{platform}"
    zip_path = shutil.make_archive(str(zip_base), "zip", root_dir=dist, base_dir="SpeciesViewer")
    files = sum(1 for p in folder.rglob("*") if p.is_file())
    size = Path(zip_path).stat().st_size / 1e6
    # ASCII only: this output is often redirected, and a Windows code page
    # cannot encode a check mark.
    print(f"OK {zip_path}\n  {files} files, {size:.0f} MB zipped, no libx265, "
          f"{exiftool_note} - {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
