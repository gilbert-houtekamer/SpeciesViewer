"""Offline (no translator) a blog keeps each language's own title and text
(2026-12-24: the second-language page repeated the title as its text, and the
English page showed the second-language text). Found by tools/svr_showcase.py,
which builds with the network off."""
from types import SimpleNamespace

from engine.bloglib import Blog


def _blog():
    blog = Blog.__new__(Blog)
    blog.mp = SimpleNamespace(ct=None)
    return blog


def test_each_language_keeps_its_own_text():
    blog = _blog()
    blog.initBlog("Dans la forêt", "Into the forest", "Un matin brumeux.",
                  "A misty morning.", "", "biota", False, 0)
    assert (blog.TitleNl, blog.TitleEn) == ("Dans la forêt", "Into the forest")
    assert (blog.MessageNl, blog.MessageEn) == ("Un matin brumeux.", "A misty morning.")


def test_an_empty_english_text_shows_the_other_language():
    blog = _blog()
    blog.initBlog("Dans la forêt", "", "Un matin brumeux.", "", "", "biota", False, 0)
    assert (blog.TitleEn, blog.MessageEn) == ("Dans la forêt", "Un matin brumeux.")
