"""tools/svr_mac_sign.py: no Mac ZIP is called good unless Apple approved the app.
Apple's tools are played by a stand-in, so this runs on every platform."""
import importlib.util
import json
import plistlib
from pathlib import Path
from types import SimpleNamespace

import pytest

_TOOLS = Path(__file__).resolve().parent.parent / "tools"
_spec = importlib.util.spec_from_file_location("svr_mac_sign", _TOOLS / "svr_mac_sign.py")
sign = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sign)

A, B = "A" * 40, "B" * 40


class Apple:
    """Answers by a word in the command; everything else succeeds silently."""

    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def __call__(self, cmd):
        self.calls.append(cmd)
        code, out = next((a for w, a in self.answers.items() if w in cmd), (0, ""))
        return SimpleNamespace(returncode=code, stdout=out, stderr="")

    def did(self, word):
        return any(word in c for c in self.calls)


def _keychain(*certs):
    return {"find-identity": (0, "\n".join(f'  {i}) {h} "{n}"' for i, (h, n) in
                                           enumerate(certs, 1)))}


def _notary(status, **more):
    return Apple(submit=(0, json.dumps({"id": "nr-1"})),
                 info=(0, json.dumps({"id": "nr-1", "status": status})), **more)


def test_only_the_developer_id_certificate_counts():
    run = Apple(**_keychain((A, "Apple Development: X (T)"),
                            (B, "Developer ID Application: X (T)")))
    assert sign.find_identity(run) == B


@pytest.mark.parametrize("certs", [
    [], [(A, "Mac Developer: X (T)")],
    [(A, "Developer ID Application: X (T)"), (B, "Developer ID Application: X (T)")]])
def test_no_or_two_certificates_stop(certs):
    with pytest.raises(sign.SignError):
        sign.find_identity(Apple(**_keychain(*certs)))


def test_missing_sign_in_stops_before_the_build():
    run = Apple(**_keychain((A, "Developer ID Application: X (T)")),
                history=(69, "No Keychain password item found"))
    with pytest.raises(sign.SignError, match="store-credentials"):
        sign.check_ready(run)


def test_an_ad_hoc_signature_is_not_enough():
    with pytest.raises(sign.SignError, match="not signed with"):
        sign.verify(Path("x.app"), Apple(**{"-dvv": (0, "Signature=adhoc")}))
    sign.verify(Path("x.app"),
                Apple(**{"-dvv": (0, "Authority=Developer ID Application: X (T)")}))


def test_approved_app_gets_the_approval_attached(tmp_path):
    run = _notary("Accepted")
    sign.notarise(tmp_path / "x.app", tmp_path, run)
    assert run.did("staple") and run.did("validate") and run.did("spctl")


@pytest.mark.parametrize("status", ["Invalid", "Rejected"])
def test_a_refusal_stops_and_shows_the_report(tmp_path, status):
    run = _notary(status, log=(0, "libfoo.dylib is not signed"))
    with pytest.raises(sign.SignError, match="libfoo.dylib"):
        sign.notarise(tmp_path / "x.app", tmp_path, run)
    assert not run.did("staple")


@pytest.mark.parametrize("answer", [(0, json.dumps({"status": "In Progress"})),
                                    (69, "No Keychain password item found")])
def test_no_answer_yet_is_waited_for_and_is_not_a_refusal(tmp_path, answer):
    """31 Dec 2026: the screen was locked, and an approved app was called refused."""
    run = _notary("Accepted")
    good, slept = run.answers["info"], []

    def sleep(_s):
        slept.append(1)
        if len(slept) == 2:
            run.answers["info"] = good
    run.answers["info"] = answer
    sign.notarise(tmp_path / "x.app", tmp_path, run, sleep=sleep)
    assert len(slept) == 2 and run.did("staple") and not run.did("log")


def test_when_the_answer_stays_away_it_says_how_to_go_on(tmp_path):
    run = _notary("In Progress")
    with pytest.raises(sign.SignError, match="--sent nr-1"):
        sign.notarise(tmp_path / "x.app", tmp_path, run, sleep=lambda s: None, wait_s=60)
    assert not run.did("staple") and not run.did("log")


def test_an_app_sent_before_is_not_sent_again(tmp_path):
    run = _notary("Accepted")
    sign.notarise(tmp_path / "x.app", tmp_path, run, sent="nr-9")
    assert not run.did("submit") and run.did("nr-9") and run.did("staple")


@pytest.mark.parametrize("step", ["ditto", "submit", "staple", "validate", "spctl"])
def test_a_failed_step_stops(tmp_path, step):
    run = _notary("Accepted")
    run.answers = {step: (1, "no"), **{k: v for k, v in run.answers.items() if k != step}}
    with pytest.raises(sign.SignError):
        sign.notarise(tmp_path / "x.app", tmp_path, run)


def test_the_exceptions_are_only_the_two_we_know():
    with open(_TOOLS / "entitlements.plist", "rb") as f:
        assert plistlib.load(f) == {
            "com.apple.security.cs.allow-unsigned-executable-memory": True,
            "com.apple.security.automation.apple-events": True}
