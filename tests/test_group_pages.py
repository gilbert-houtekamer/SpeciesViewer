"""Group pages and links on the published site:
- the trip list's menu shows the master's groups (its own page tree), even
  when the project at hand has no species loaded;
- a "no photos yet" page never replaces a real group page made by an earlier run;
- the "Photos from Kingdom Animalia (Animals)" heading is in the page language."""
from types import SimpleNamespace

from engine.specieslib import Level
from engine.triplib import master_menu_groups


def test_the_trip_list_menu_follows_the_master_page_tree(tmp_path):
    (tmp_path / "biota" / "animalia" / "chordata" / "aves").mkdir(parents=True)
    (tmp_path / "biota" / "animalia" / "chordata" / "aves" / "aves-en.html").write_text("real")
    (tmp_path / "web" / "biota" / "plantae").mkdir(parents=True)          # a stand-in only
    (tmp_path / "web" / "biota" / "plantae" / "plantae-en.html").write_text("stand-in")
    template = ['<a href="%%90%%biota/animalia/chordata/aves/aves-en.html" class="w3-bar-item">Birds</a>',
                '<li><a href="%%90%%biota/plantae/plantae-en.html">Plants</a></li>']
    project = SimpleNamespace(getMasterRepository=lambda: str(tmp_path), sfx=lambda language: language)
    assert master_menu_groups(project, template, "en") == {"aves"}


def test_a_stand_in_never_replaces_a_real_page_from_an_earlier_run(tmp_path, monkeypatch):
    import batch.sv5BuildWebsite as sv5
    from batch.sv7WriteCommit import putStandinPages
    rel_real = "biota/animalia/chordata/mammalia/mammalia-en.html"
    rel_empty = "biota/fungi/fungi-en.html"
    repo, run = tmp_path / "repo", tmp_path / "run"
    (repo / "biota/animalia/chordata/mammalia").mkdir(parents=True)
    (repo / rel_real).write_text("real mammals page")       # from the Kenya trip
    run.mkdir()                                             # this run: birds only
    monkeypatch.setattr(sv5, "standinPages", lambda project, language: [rel_real, rel_empty])
    sent = []
    sftp = SimpleNamespace(cachedUpload=lambda src, dst, preserve_mtime=True: sent.append(dst))
    project = SimpleNamespace(getBiotaDir=lambda: str(repo / "web") + "/", site_languages=lambda: ["en"],
                              getRepositoryPath=lambda: str(repo))
    putStandinPages(project, sftp, str(run), "/nature/")
    assert sent == ["/nature/" + rel_empty]


class _Page:
    """Just enough of a Project for the heading token."""
    def __init__(self, language):
        self.language = language
    def getLanguage(self):
        return self.language
    def getBiotaWebRoot(self):
        return "/nature/"
    def word(self, key, language=None):
        return {"rank_kingdom": "Kingdom" if self.language == "en" else "Rijk", "all_life": "All life"}[key]
    def shown(self, name, column):
        return name


def _kingdom(english, dutch):
    return {"ScientificName": "animalia", "Level": Level.KINGDOM, "EnglishName": english, "DutchName": dutch}


def test_the_heading_is_in_the_page_language():
    from engine.websupport import formatToken
    assert formatToken(35, _Page("en"), _kingdom("Animals", ""), "", "") == "Kingdom Animalia (Animals)"
    assert formatToken(35, _Page("nl"), _kingdom("Animals", "Dieren"), "", "") == "Rijk Animalia (Dieren)"


def test_no_empty_brackets_when_the_language_has_no_name():
    from engine.websupport import formatToken
    assert formatToken(35, _Page("en"), _kingdom("", "Dieren"), "", "") == "Kingdom Animalia"
