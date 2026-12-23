"""Send a trip's already-built website to this computer's site (or the server).

ONE JOB: copy the pages and pictures a trip's publishing steps left in the
trip folder to the trip's folder on the website, WITHOUT re-rendering
anything. Every computer has its own local website, so a trip published on
the other computer shows broken pictures here until its files are sent.

What a published trip's site is made of, all inside the trip folder:
  web/**                                   -> <trip site>/      (intro, summaries,
                                              biota index pages, blogs, includes)
  metadata/review/<day>/frozen/biota/**    -> <trip site>/biota/ (species pages and
                                              their pictures; a later day wins)
  admin/blog_admin.csv                     -> <trip site>/admin/
The picture and banner are sent by engine.cover_publish.

INVARIANTS
- Read-only on the trip folder; only the website is written.
- Nothing is deleted on the website: a file the trip no longer has stays.
- The trip folder's loose biota/ JPGs are NOT sent: nothing links to them.
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger("speciesviewer")


def _walk(local_dir, prefix, out):
    """Add every file under local_dir to out as {prefix + rel: path}."""
    if not os.path.isdir(local_dir):
        return
    for dirpath, _dirs, files in os.walk(local_dir):
        rel = os.path.relpath(dirpath, local_dir).replace("\\", "/")
        base = prefix if rel == "." else prefix + rel + "/"
        for name in files:
            if name.startswith("._") or name == ".DS_Store":
                continue                    # a Mac's shadow files are never web files
            out[base + name] = os.path.join(dirpath, name)


def trip_site_files(trip_dir) -> dict:
    """{path on the trip's site (posix, relative): local file} for a trip.

    Frozen days are taken in name (= date) order, so when two days froze the
    same species page the later one, which knows the whole trip so far, wins."""
    trip_dir = str(trip_dir)
    out = {}
    review = os.path.join(trip_dir, "metadata", "review")
    days = sorted(d for d in os.listdir(review)
                  if os.path.isdir(os.path.join(review, d, "frozen", "biota"))
                  ) if os.path.isdir(review) else []
    # web/ first, the frozen days over it: publishing sends web/ and then each
    # day's frozen pages, so the group pages on the site are the frozen ones.
    _walk(os.path.join(trip_dir, "web"), "", out)
    for day in days:
        _walk(os.path.join(review, day, "frozen", "biota"), "biota/", out)
    # Until a trip has its own species summary, the site has the link page
    # in its place (as Create Trip puts it there), so the menu link works.
    from utils.languages import site_languages
    for lang in site_languages():
        page = f"summaries/all biota species-{lang}.html"
        link = os.path.join(trip_dir, "web", f"intro-link-{lang}.html")
        if page not in out and os.path.isfile(link):
            out[page] = link
    admin = os.path.join(trip_dir, "admin", "blog_admin.csv")
    if os.path.isfile(admin):
        out["admin/blog_admin.csv"] = admin
    return out


def is_built(trip_dir) -> bool:
    """True when the trip has pages to send (it was frozen or published)."""
    return os.path.isdir(os.path.join(str(trip_dir), "web"))


def send_trip(site, trip_dir, web_root) -> tuple[int, int, int]:
    """Copy the trip's built files to web_root ('/trips/<slug>/') on an open
    site. Unchanged files are skipped (the site's own cache / size+time check).
    Returns (sent, unchanged, failed)."""
    files = trip_site_files(trip_dir)
    target = site.remotePrefix().rstrip("/") + "/" + web_root.strip("/") + "/"
    cache = os.path.join(str(trip_dir), "admin", "FTPcache.json")
    site.openFTPCache(cache)
    sent = unchanged = failed = 0
    made = set()
    try:
        for rel, local in files.items():
            remote = target + rel
            parent = remote.rsplit("/", 1)[0]
            try:
                if parent not in made:
                    site.makedirs(parent)
                    made.add(parent)
                if site.cachedUpload(local, remote):
                    unchanged += 1
                else:
                    sent += 1
            except Exception as e:          # one file must not end the trip
                logger.warning(f"Sending {local} to the website failed: {e}")
                failed += 1
    finally:
        try:
            site.closeFTPCache(cache)
        except Exception as e:
            logger.warning(f"Could not save the upload cache {cache}: {e}")
    return sent, unchanged, failed
