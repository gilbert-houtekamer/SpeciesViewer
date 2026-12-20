"""The "Nature" / "Trips" links follow the master's web folder — never a fixed /nature/."""
import engine.projectlib as pl


class _Trip:
    def __init__(self, root):
        self._root = root

    def getMasterBiotaWebRoot(self):
        return self._root


def _project(trip=None):
    p = pl.Project.__new__(pl.Project)
    p.Trip = trip
    return p


def test_trip_master_root_is_used_and_normalised():
    assert _project(_Trip("/demo-nature/")).masterWebRoot() == "/demo-nature/"
    assert _project(_Trip("demo-nature")).masterWebRoot() == "/demo-nature/"


def test_without_trip_the_settings_root_is_used(monkeypatch):
    import engine.weburl as wu
    monkeypatch.setattr(wu, "web_root", lambda: "/birds/")
    assert _project(None).masterWebRoot() == "/birds/"
    assert _project(_Trip("")).masterWebRoot() == "/birds/"


def test_no_fixed_nature_links_left():
    import pathlib, re
    root = pathlib.Path(pl.__file__).parent
    for name in ("projectlib.py", "bloglib.py", "triplib.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert not re.search(r'addBCsimple\(\s*"/nature/', text), name
        assert 'appendLevelBC(species,"/nature/")' not in text, name
