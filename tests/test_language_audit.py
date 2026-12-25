"""The second-language rules hold (tools/svr_language_audit.py)."""
import importlib.util
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "svr_language_audit.py"


def _audit():
    spec = importlib.util.spec_from_file_location("svr_language_audit", _TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_language_rules_hold():
    audit = _audit()
    found = audit.scan()
    bad = {k: found[k][:5] for k in audit.broken(found)}
    assert not bad, f"hard-coded language lists (use utils.languages): {bad}"


def test_the_loop_rule_catches_a_pair():
    import re
    rx = re.compile(_audit().KINDS["loop"][0])
    assert rx.search("for language in ('nl', 'en'):")
    assert not rx.search('if src in ("nl", "en"):')     # a test, counted as "pair"
    assert not rx.search("for language in site_languages():")
