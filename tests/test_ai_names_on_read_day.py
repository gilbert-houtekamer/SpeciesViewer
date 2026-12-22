"""Image Viewer ▸ AI…: on a day already read into the trip (Read & Summarize),
Accept writes its names through the Editor's own route (updateSubjects), and
reads each picture back; a committed day still refuses names."""
from pathlib import Path
from types import SimpleNamespace

from gui.image_viewer import ImagePreviewDialog as V


class _Fpr:
    """updateSubjects stores the subject per picture, as the real one does in
    its CSV cache; 'refuse' names a file whose write does not land."""

    def __init__(self, refuse=()):
        self.subjects, self.calls, self.refuse = {}, [], set(refuse)

    def updateSubjects(self, paths, subject):
        self.calls.append(([p.name for p in paths], subject))
        for p in paths:
            if p.name not in self.refuse:
                self.subjects[p.name] = subject
        return {p.stem for p in paths}, len(paths)

    def getSubject(self, name):
        return self.subjects.get(name, "")


def _viewer(fpr, frozen=False, read_only=False):
    col = SimpleNamespace(read_only=read_only,
                          rep_full_path=lambda k: Path(f"/no/such/day/{k}.jpg"))
    v = SimpleNamespace(fpr=fpr, _collection=col, _day_frozen=frozen, refreshed=[])
    v.ai_can_write_species = lambda: V.ai_can_write_species(v)
    v._species_subject_of = lambda k: V._species_subject_of(v, k)
    v.ai_species_of = lambda k: V.ai_species_of(v, k)
    v.refresh_after_species_change = lambda keys: v.refreshed.append(set(keys))
    return v


def test_a_read_day_takes_the_ai_names(monkeypatch):
    import gui.culling_species as cs
    monkeypatch.setattr(cs, "remember_species_from_subject", lambda s: None)
    fpr = _Fpr(refuse={"c.jpg"})
    v = _viewer(fpr)
    assert V.ai_can_write_species(v) is True
    done, failed = V.ai_write_species(v, {"a": "gadwall", "b": "gadwall",
                                          "c": "great cormorant"})
    assert done == {"a", "b"} and failed == {"c"}      # read back per picture
    assert sorted(fpr.calls) == [(["a.jpg", "b.jpg"], "gadwall"),
                                 (["c.jpg"], "great cormorant")]   # one write per name
    assert v.refreshed == [{"a", "b", "c"}]


def test_a_committed_day_keeps_its_names():
    fpr = _Fpr()
    for v in (_viewer(fpr, frozen=True), _viewer(fpr, read_only=True)):
        assert V.ai_can_write_species(v) is False
        done, failed = V.ai_write_species(v, {"a": "gadwall"})
        assert done == set() and failed == {"a"}
    assert fpr.calls == []
