#!/usr/bin/env python3
"""Sign the Mac app and have Apple check it (docs/plans/mac_signing_plan.md).

ONE JOB: what tools/svr_build_zip.py --sign needs from Apple's tools: find the
certificate, send the signed app to Apple, attach Apple's approval to the app.
INVARIANT: an app that Apple did not approve is never reported as good, and no
certificate, password or team ID is written to a file here.

    python tools/svr_mac_sign.py        # is this Mac ready? Builds and sends nothing

The signing itself is PyInstaller's work (tools/SpeciesViewer.spec): it signs
every library inside the app with the certificate and tools/entitlements.plist.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

CERTIFICATE = "Developer ID Application"
# The name under which the Apple ID and its app-specific password are kept in
# this Mac's keychain: xcrun notarytool store-credentials speciesviewer
PROFILE = "speciesviewer"


class SignError(Exception):
    """Signing cannot go on; the text says why and what to do."""


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def _said(r) -> str:
    return (r.stderr or r.stdout or "").strip()


def find_identity(run=_run) -> str:
    """The SHA-1 of the one valid Developer ID Application certificate."""
    r = run(["security", "find-identity", "-v", "-p", "codesigning"])
    found = dict(re.findall(r'\b([0-9A-F]{40})\s+"(' + CERTIFICATE + r':[^"]*)"', r.stdout))
    if not found:
        raise SignError(f'no "{CERTIFICATE}" certificate with its private key in this '
                        f"Mac's keychain. Make it at developer.apple.com, on this Mac.")
    if len(found) > 1:
        raise SignError(f"{len(found)} different {CERTIFICATE} certificates in the "
                        f"keychain. Remove the old one in Keychain Access.")
    return next(iter(found))


def check_ready(run=_run) -> str:
    """Everything signing needs, before the long build. Returns the certificate."""
    identity = find_identity(run)
    for tool in ("notarytool", "stapler"):
        if run(["xcrun", "--find", tool]).returncode:
            raise SignError(f"Apple's {tool} is missing. Install or update the command "
                            f"line tools: xcode-select --install")
    r = run(["xcrun", "notarytool", "history", "--keychain-profile", PROFILE])
    if r.returncode:
        raise SignError(f"Apple does not accept the sign-in kept as '{PROFILE}'. Once: "
                        f"xcrun notarytool store-credentials {PROFILE}\n{_said(r)}")
    return identity


def verify(app: Path, run=_run) -> None:
    """The signature is whole, and made with the certificate, not ad hoc."""
    r = run(["codesign", "--verify", "--deep", "--strict", str(app)])
    if r.returncode:
        raise SignError(f"the app's signature does not verify: {_said(r)}")
    r = run(["codesign", "-dvv", str(app)])
    if f"Authority={CERTIFICATE}" not in r.stdout + r.stderr:
        raise SignError(f"the app is not signed with the {CERTIFICATE} certificate")


def _json(r) -> dict:
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = None
    return d if isinstance(d, dict) else {}


def notarise(app: Path, work: Path, run=_run) -> None:
    """Send the app to Apple, wait for the answer, attach the approval to the app.

    The ZIP made here is only for sending. The one to hand out must be made
    afterwards: the approval is attached to the app itself."""
    send = work / "to-apple.zip"
    send.unlink(missing_ok=True)
    r = run(["ditto", "-c", "-k", "--keepParent", str(app), str(send)])
    if r.returncode:
        raise SignError(f"ditto could not zip the app: {_said(r)}")
    key = ["--keychain-profile", PROFILE]
    as_json = ["--output-format", "json"]
    print("Sending the app to Apple...", flush=True)
    r = run(["xcrun", "notarytool", "submit", str(send), *key, *as_json])
    number = _json(r).get("id")
    if r.returncode or not number:
        raise SignError(f"sending the app to Apple failed: {_said(r)}")
    print(f"Apple is checking it, number {number}. Usually minutes, sometimes hours.\n"
          f"  To look from another window: xcrun notarytool info {number} "
          f"--keychain-profile {PROFILE}", flush=True)
    run(["xcrun", "notarytool", "wait", number, *key])
    r = run(["xcrun", "notarytool", "info", number, *key, *as_json])
    status = _json(r).get("status") or f"no answer: {_said(r)}"
    if status != "Accepted":
        log = run(["xcrun", "notarytool", "log", number, *key])
        raise SignError(f"Apple did not approve the app ({status}). Apple's report:\n"
                        f"{(log.stdout or log.stderr).strip()}")
    send.unlink(missing_ok=True)
    for cmd, what in (
            (["xcrun", "stapler", "staple", str(app)], "attaching Apple's approval failed"),
            (["xcrun", "stapler", "validate", str(app)], "Apple's approval is not in the app"),
            (["spctl", "--assess", "--type", "execute", "-v", str(app)],
             "this Mac would still refuse the app")):
        r = run(cmd)
        if r.returncode:
            raise SignError(f"{what}: {_said(r)}")
    print("Apple approved the app, and the approval is attached to it.", flush=True)


def main() -> int:
    if sys.platform != "darwin":
        print("This runs on the Mac that builds SpeciesViewer.")
        return 1
    try:
        check_ready()
    except SignError as e:
        print(f"NOT READY: {e}")
        return 1
    print("READY: the certificate is here and Apple accepts the sign-in.\n"
          "  Build: python tools/svr_build_zip.py --sign")
    return 0


if __name__ == "__main__":
    sys.exit(main())
