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
import time
from pathlib import Path

CERTIFICATE = "Developer ID Application"
# The name under which the Apple ID and its app-specific password are kept in
# this Mac's keychain: xcrun notarytool store-credentials speciesviewer
PROFILE = "speciesviewer"
WAIT_S = 12 * 3600          # then stop, with the command to go on later
_POLL_S = 30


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


def wait_for_apple(number: str, run=_run, sleep=time.sleep, wait_s=WAIT_S) -> None:
    """Until Apple approved submission `number`. No answer is not a refusal: while the
    Mac's screen is locked the sign-in in the keychain cannot be read (31 Dec 2026: an
    approved app was reported as refused), and the network can be away."""
    key = ["--keychain-profile", PROFILE]
    waited, told = 0, False
    while True:
        r = run(["xcrun", "notarytool", "info", number, *key, "--output-format", "json"])
        status = _json(r).get("status")
        if status == "Accepted":
            return
        if status and status != "In Progress":
            log = run(["xcrun", "notarytool", "log", number, *key])
            raise SignError(f"Apple did not approve the app ({status}). Apple's report:\n"
                            f"{(log.stdout or log.stderr).strip()}")
        if not status and not told:
            told = True
            print(f"No answer yet: is this Mac locked, or offline? Unlock it; this goes on "
                  f"by itself.\n  ({_said(r)[:200]})", flush=True)
        if waited >= wait_s:
            raise SignError(f"no answer from Apple yet; it did not refuse the app. Do not build "
                            f"again, go on later with:\n"
                            f"  python tools/svr_build_zip.py --sign --sent {number}")
        sleep(_POLL_S)
        waited += _POLL_S


def notarise(app: Path, work: Path, run=_run, sent: str | None = None,
             sleep=time.sleep, wait_s=WAIT_S) -> None:
    """Send the app to Apple, wait for the answer, attach the approval to the app.
    `sent`: the number of a submission made before, of this same app; not sent again.
    Another app gets no approval that way: it goes by the app's own signature.

    The ZIP made here is only for sending. The one to hand out must be made
    afterwards: the approval is attached to the app itself."""
    if not sent:
        sent = _send(app, work, run)
    wait_for_apple(sent, run, sleep, wait_s)
    (work / "to-apple.zip").unlink(missing_ok=True)
    for cmd, what in (
            (["xcrun", "stapler", "staple", str(app)], "attaching Apple's approval failed"),
            (["xcrun", "stapler", "validate", str(app)], "Apple's approval is not in the app"),
            (["spctl", "--assess", "--type", "execute", "-v", str(app)],
             "this Mac would still refuse the app")):
        r = run(cmd)
        if r.returncode:
            raise SignError(f"{what}: {_said(r)}")
    print("Apple approved the app, and the approval is attached to it.", flush=True)


def _send(app: Path, work: Path, run) -> str:
    """Send the app to Apple; the number of the submission."""
    send = work / "to-apple.zip"
    send.unlink(missing_ok=True)
    r = run(["ditto", "-c", "-k", "--keepParent", str(app), str(send)])
    if r.returncode:
        raise SignError(f"ditto could not zip the app: {_said(r)}")
    print("Sending the app to Apple...", flush=True)
    r = run(["xcrun", "notarytool", "submit", str(send),
             "--keychain-profile", PROFILE, "--output-format", "json"])
    number = _json(r).get("id")
    if r.returncode or not number:
        raise SignError(f"sending the app to Apple failed: {_said(r)}")
    print(f"Apple is checking it, number {number}. Usually minutes, sometimes hours.\n"
          f"  To look from another window: xcrun notarytool info {number} "
          f"--keychain-profile {PROFILE}", flush=True)
    return number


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
