"""engine.websupport.linked: while WriteBlog writes a day's blog, a name links
only to a page already on the site; the day's own pages come with Freeze and
"Make the Blogs Clickable" (2026-12-26: the new blog linked to missing pages)."""
from types import SimpleNamespace

import engine.projectlib  # noqa: F401  (loads websupport without the import circle)
from engine.websupport import linked, makeLinkSpeciesDisplay

NEW = {"iPictureCollectionCount": 0, "iSpeciesCollectionCount": 0,
       "iPictureThisRunCount": 1, "iSpeciesThisRunCount": 1,
       "TargetPath": "/biota/animalia/x/", "ScientificName": "alopochen aegyptiaca"}
PUBLISHED = dict(NEW, iPictureCollectionCount=3, iSpeciesCollectionCount=1)


def _project(published_only):
    p = SimpleNamespace(sfx=lambda *a: "nl")
    if published_only:
        p.links_published_only = True
    return p


def test_write_blog_links_only_pages_already_on_the_site():
    p = _project(True)
    assert not linked(p, NEW)
    assert linked(p, PUBLISHED)
    assert makeLinkSpeciesDisplay(p, "/trips/t", NEW, "<i>A</i>") == "<i>A</i>"
    assert 'href="/trips/t/biota/animalia/x/alopochen aegyptiaca-nl.html"' in \
        makeLinkSpeciesDisplay(p, "/trips/t", PUBLISHED, "<i>A</i>")


def test_freeze_and_clickable_link_this_runs_pages_too():
    assert linked(_project(False), NEW)
