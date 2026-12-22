"""A master moved out of its folder (drive attached) is not a missing master:
no "Create here", and a pointer to Open Master from Folder (22 Dec 2026)."""

import sqlite3

import pytest


def _cache_for(tmp_path, master_root: str):
    db = tmp_path / "appdata" / "db" / "master.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute("INSERT INTO meta VALUES ('master_root', ?)", (master_root,))
    con.commit()
    con.close()
    return db


@pytest.fixture
def sc(monkeypatch):
    from gui import setup_checklist as sc
    monkeypatch.setattr(sc, "missing_drive", lambda p: "")     # the drive is there
    return sc


def _master_setting(monkeypatch, sc, path):
    real = sc._config.get
    monkeypatch.setattr(sc._config, "get", lambda s, k, fallback="", **kw:
                        str(path) if (s, k) == ("master", "masterbiotadatabase")
                        else real(s, k, fallback=fallback, **kw))


def test_moved_master_is_recognised(monkeypatch, tmp_path, sc):
    old = tmp_path / "SpeciesViewerDemo"                       # gone
    db = _cache_for(tmp_path, str(old))
    monkeypatch.setattr("db.master_db.db_path", lambda: db)
    _master_setting(monkeypatch, sc, old)
    assert sc.master_was_here(str(old))
    state, text = sc.master_collection_state()
    assert state == sc.MISSING
    assert "no longer in this folder" in text and "Open Master from Folder" in text
    assert "Create here" not in text
    assert not sc._folder_is_free(str(old))                    # no Create here button


def test_a_new_folder_still_gets_create_here(monkeypatch, tmp_path, sc):
    db = _cache_for(tmp_path, str(tmp_path / "SomeOtherMaster"))
    monkeypatch.setattr("db.master_db.db_path", lambda: db)
    new = tmp_path / "NewMaster"
    _master_setting(monkeypatch, sc, new)
    assert not sc.master_was_here(str(new))
    state, text = sc.master_collection_state()
    assert "Create here makes one" in text
    assert sc._folder_is_free(str(new))


def test_no_cache_no_claim(monkeypatch, tmp_path, sc):
    monkeypatch.setattr("db.master_db.db_path", lambda: tmp_path / "none" / "master.db")
    assert not sc.master_was_here(str(tmp_path / "x"))


def test_a_master_that_is_there_is_not_moved(monkeypatch, tmp_path, sc):
    m = tmp_path / "Master"
    (m / "metadata" / "active").mkdir(parents=True)
    (m / "metadata" / "active" / "data_pictures.csv").write_text("x")
    db = _cache_for(tmp_path, str(m))
    monkeypatch.setattr("db.master_db.db_path", lambda: db)
    assert not sc.master_was_here(str(m))


def test_startup_warns_about_a_moved_master(monkeypatch, tmp_path, sc):
    old = tmp_path / "SpeciesViewerDemo"
    db = _cache_for(tmp_path, str(old))
    monkeypatch.setattr("db.master_db.db_path", lambda: db)
    _master_setting(monkeypatch, sc, old)
    seen = []
    monkeypatch.setattr(sc, "_warn_master_moved", lambda mw, p: seen.append(p) or True)
    assert sc.warn_master_drive_missing(None) is True
    assert seen == [str(old)]


def test_checklist_window_shows_open_not_create(monkeypatch, tmp_path, sc):
    from PyQt6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])   # noqa: F841
    old = tmp_path / "SpeciesViewerDemo"
    db = _cache_for(tmp_path, str(old))
    monkeypatch.setattr("db.master_db.db_path", lambda: db)
    _master_setting(monkeypatch, sc, old)
    dlg = sc.SetupChecklistDialog(None)
    try:
        assert dlg._create_here.isHidden()
        assert not dlg._open_moved.isHidden()
    finally:
        dlg.deleteLater()
