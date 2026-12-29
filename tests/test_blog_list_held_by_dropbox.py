"""The trip's blog list (admin/blog_admin.csv) while Dropbox holds it: writing
waits, and a failed read never counts as "no blogs yet" (2026-12-29)."""
import builtins
import errno
import mmap
import threading
from types import SimpleNamespace

import pytest

from engine.bloglib import Blog, new_blog_row


def _blog(root, *days):
    b = Blog(SimpleNamespace(registerBlog=lambda _b: None, ProjectName=lambda: "t",
                             getRepositoryPath=lambda: str(root)))
    for d in days:
        row = new_blog_row()
        row.update(blog=d, title_nl="Één; twee\nregels", BestJPGs=["a.jpg", "b.jpg"])
        b.addBlog(row)
    return b


@pytest.fixture
def root(tmp_path):
    (tmp_path / "admin").mkdir()
    return tmp_path


def test_the_list_comes_back_as_written(root):
    assert _blog(root).read_BlogAdmin() is None          # no list yet: fine
    _blog(root, "d1", "d2").write_BlogAdmin()
    b = _blog(root)
    b.read_BlogAdmin()
    assert list(b.blog_dict) == ["d1", "d2"]
    assert b.blog_dict["d1"]["title_nl"] == "Één; twee\nregels"
    assert b.blog_dict["d2"]["BestJPGs"] == ["a.jpg", "b.jpg"]
    assert [p.name for p in (root / "admin").iterdir()] == ["blog_admin.csv"]


def test_writing_waits_for_a_program_that_reads_the_list(root):
    _blog(root, "d1").write_BlogAdmin()
    f = open(root / "admin" / "blog_admin.csv", "rb")
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)     # as a sync client holds it
    t = threading.Timer(0.6, lambda: (m.close(), f.close()))
    t.start()
    _blog(root, "d1", "d2").write_BlogAdmin()
    t.join()
    b = _blog(root)
    b.read_BlogAdmin()
    assert list(b.blog_dict) == ["d1", "d2"]


@pytest.mark.parametrize("times, stops", [(2, False), (99, True)])
def test_a_list_that_cannot_be_read_is_not_an_empty_list(root, monkeypatch, times, stops):
    _blog(root, "d1").write_BlogAdmin()
    real, left = builtins.open, [times]

    def held(path, *a, **k):
        if str(path).endswith("blog_admin.csv") and left[0]:
            left[0] -= 1
            raise OSError(errno.EINVAL, "Invalid argument", str(path))
        return real(path, *a, **k)
    monkeypatch.setattr(builtins, "open", held)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    b = _blog(root)
    if stops:
        with pytest.raises(OSError):
            b.read_BlogAdmin()
    else:
        b.read_BlogAdmin()
        assert list(b.blog_dict) == ["d1"]
