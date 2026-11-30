"""Split a Species step 5 — the websites for the split only
(docs/plans/split_website_update_plan.md): which master pages a few species
touch, the exact album list, and the pictures of those species only."""
import os

from engine.specieslib import Level


def _sp(level, up, pics=1, jpgs=("a.jpg",)):
    return {"Level": level, "Up": up, "JPGmap": list(jpgs),
            "iPicturesWithJPGsThisRun": "0", "iPicturesWithJPGsCollection": str(pics)}


def test_touched_pages_are_the_species_and_each_parent_once():
    from batch.svMasterRebuildWeb import touched_pages
    sd = {
        "biota": _sp(Level.BIOTA, "", 9),
        "animalia": _sp(Level.KINGDOM, "biota", 9),
        "giraffidae": _sp(Level.FAMILY, "animalia", 9),
        "bovidae": _sp(Level.FAMILY, "animalia", 0),            # no pictures: no page
        "giraffa camelopardalis": _sp(Level.SPECIES, "giraffidae", 0, ()),  # emptied
        "giraffa giraffa": _sp(Level.SPECIES, "giraffidae", 3, ("g.jpg",)),
        "giraffa tippelskirchi": _sp(Level.SPECIES, "giraffidae", 2, ("t.jpg",)),
        "bos taurus": _sp(Level.SPECIES, "bovidae", 1, ("missing.jpg",)),
    }
    files = {"g.jpg": {}, "t.jpg": {}}
    taxa, species = touched_pages(
        sd, files, ["giraffa camelopardalis", "giraffa giraffa", "giraffa tippelskirchi",
                    "bos taurus", "not in the list"])
    # the emptied old species has no page; a species whose JPG is not in the
    # files has none either (makeWebDirectories' own test)
    assert species == ["giraffa giraffa", "giraffa tippelskirchi"]
    # every parent once, top included; a parent without pictures is skipped
    assert taxa == ["giraffidae", "animalia", "biota"]


def test_the_album_list_is_exact(tmp_path, monkeypatch, capsys):
    import batch.svrRebuildAllWebsites as sweep
    import utils.config
    dirs = [str(tmp_path / n) for n in ("costa", "costarica2", "gambiadb")]
    monkeypatch.setattr(sweep, "_album_dirs", lambda root: dirs)
    monkeypatch.setattr(sweep, "_trips_folder", lambda cfg: "/trips/")
    monkeypatch.setattr(sweep, "_album_web_root", lambda a, t: "/trips/x/")
    monkeypatch.setattr(utils.config, "get_virttrips_root", lambda: str(tmp_path))

    class Args:
        apply = False
        blogs = True
        website = True
        albums = True
        master = False
        only = ""
        album_names = ["Costa", "gambiadb"]
    assert sweep.main(Args(), None) == 0
    out = capsys.readouterr().out
    assert "2 album(s)" in out and "costarica2" not in out and "gambiadb" in out


def test_pictures_of_the_given_folders_only(tmp_path, monkeypatch):
    import batch.sv7WriteCommit as sv7
    for folder in ("biota/a/giraffa giraffa", "biota/a/other"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "p.jpg").write_bytes(b"x")
    sent = []

    class FakeSite:
        def openFTPCache(self, p): pass
        def closeFTPCache(self, p): pass
        def connect(self): pass
        def disconnect(self): pass
        def remotePrefix(self): return ""
        def cachedUpload(self, local, remote, preserve_mtime=True):
            sent.append(remote)
            return False

    monkeypatch.setattr(sv7.engine.sftplib, "open_site", lambda password="": FakeSite())

    class P:
        def getRepositoryPath(self): return str(tmp_path)
        def getBiotaWebRoot(self): return "/nature/"

    class C:
        def get(self, *a, **k): return ""

    assert sv7.putAllPictures(P(), C(), folders=["biota/a/giraffa giraffa/"]) == 1
    assert sent == ["/nature/biota/a/giraffa giraffa/p.jpg"]
    sent.clear()
    assert sv7.putAllPictures(P(), C()) == 2                 # no folders: the whole tree
    assert sv7.putAllPictures(P(), C(), folders=["biota/gone/"]) == 0
    assert os.path.isfile(tmp_path / "biota/a/other/p.jpg")  # nothing removed
