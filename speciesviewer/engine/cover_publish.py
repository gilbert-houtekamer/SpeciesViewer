"""Put a trip's or album's changed picture on its website.

ONE JOB: after the cover picture (or banner) of a trip or album changed on
disk, copy those files - and only those - to the collection's folder on the
website (this computer's folder or the server). Nothing is rebuilt: the pages
name the file, and the name does not change.

INVARIANTS
- A collection that is not on the site's trip index is left alone: no folder
  is made on the server for a trip that was never published.
- Never raises into the caller: every outcome comes back as one plain sentence
  for the status line, and failures are also logged.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("speciesviewer")

_INI = {"trip": "trip.ini", "album": "virttrip.ini"}


def _clean(value) -> str:
    return (value or "").replace('"', "").replace("'", "").strip()


def read_collection(root, kind: str) -> dict:
    """The collection's own ini as a dict ({} when missing)."""
    try:
        if kind == "album":
            from utils.virttrip_config import read_virttrip_ini
            return read_virttrip_ini(str(root)) or {}
        from utils.trip_config import read_trip_ini
        return read_trip_ini(str(root)) or {}
    except Exception as e:
        logger.info(f"cover_publish: could not read the {kind} settings in {root}: {e}")
        return {}


def cover_files(root, data: dict) -> list:
    """The picture and banner file names the pages use, that exist in root."""
    names = []
    for key in ("trip_picture", "trip_banner"):
        name = Path(_clean(data.get(key))).name
        if name and name not in names and (Path(root) / name).is_file():
            names.append(name)
    return names


def _settings_keys(kind: str):
    return (("virttrip", "virttripbiotadatabase", "virttripbiotawebroot")
            if kind == "album" else
            ("trip", "tripbiotadatabase", "tripbiotawebroot"))


def is_active(root, kind: str) -> bool:
    """True when root is the trip (or album) selected in SpeciesViewer: the
    publishing steps work on that one."""
    from utils.config import _config
    section, db_key, _web = _settings_keys(kind)
    active = _clean(_config.get(section, db_key, fallback=""))
    try:
        return bool(active) and Path(active).resolve() == Path(root).resolve()
    except OSError:
        return False


def web_root_for(root, kind: str, data: dict) -> str:
    """Where the collection lives on the site, e.g. '/trips/gambia/'.

    The active trip or album has its web root in the settings; any other one
    hangs off /trips/ under its web slug, else its trip_name (trips and albums
    share /trips/)."""
    from utils.config import _config
    section, _db, web_key = _settings_keys(kind)
    web = _clean(_config.get(section, web_key, fallback=""))
    if web and is_active(root, kind):
        return web.rstrip("/") + "/"
    name = (_clean(data.get("web_slug")) or _clean(data.get("trip_name"))
            or Path(root).name)
    if name.startswith("/"):
        return name.rstrip("/") + "/"
    return "/trips/" + name.strip("/") + "/"


def list_is_stale(row: dict, data: dict) -> bool:
    """True when the site's trip list names another picture or banner file
    than the collection's own settings: then the list page itself must be
    written again (List on the site); copying the file is not enough."""
    for key in ("trip_picture", "trip_banner"):
        mine = Path(_clean(data.get(key))).name
        if mine and Path(_clean(row.get(key))).name != mine:
            return True
    return False


def publish_cover(root, kind: str = "trip", web_root: str | None = None,
                  names: list | None = None):
    """Copy the collection's picture and banner (or just `names`, files in
    root) to its folder on the website, when it is listed there.

    Returns (sentence saying what happened, stale): stale = the site's trip
    list names other files than the settings, so the caller must list the
    collection again for the list page to show the new picture."""
    from utils.config import _config
    noun = "album" if kind == "album" else "trip"
    data = read_collection(root, kind)
    if not data:
        return f"Website not updated: could not read this {noun}'s settings.", False
    names = ([n for n in names if (Path(root) / n).is_file()] if names
             else cover_files(root, data))
    if not names:
        return "Website not updated: the picture files were not found.", False
    trip_name = _clean(data.get("trip_name")) or Path(root).name
    try:
        from engine.publish_index import advertised_rows
        listed = advertised_rows(_config.get("websettings", "base_url", fallback=""),
                                 _config.get("master", "masterbiotawebroot",
                                             fallback="/nature/"))
    except Exception as e:
        logger.warning(f"cover_publish: could not check the website: {e}")
        listed = None
    if listed is None:
        return (f"Could not reach the website to check whether this {noun} is on "
                f"it, so the new picture is not there yet. Publish the {noun} "
                f"again later."), False
    if trip_name not in listed:
        return f"This {noun} is not on the website yet, so nothing was uploaded.", False
    stale = list_is_stale(listed[trip_name], data)
    web = (web_root or web_root_for(root, kind, data)).rstrip("/") + "/"
    try:
        from engine.sftplib import open_site
        site = open_site(password=_clean(_config.get("websettings", "Sftppwd",
                                                     fallback="")))
        site.connect()
    except Exception as e:
        logger.warning(f"cover_publish: could not open the website: {e}")
        return (f"The website could not be opened ({e}); the new picture is not "
                f"there yet."), stale
    sent, failed = [], []
    try:
        target = site.remotePrefix().rstrip("/") + web
        for name in names:
            try:
                site.upload(str(Path(root) / name), target + name)
                sent.append(name)
            except Exception as e:
                logger.warning(f"cover_publish: uploading {name} failed: {e}")
                failed.append(name)
    finally:
        try:
            site.disconnect()
        except Exception:
            pass
    if failed:
        return (f"Website partly updated: {', '.join(failed)} could not be "
                f"uploaded (see the log)."), stale
    logger.info(f"Website updated with the new picture for {noun} "
                f"'{trip_name}': {', '.join(sent)} → {web}")
    if stale:
        return (f"The new {noun} picture is on the website, but the trip list "
                f"still names another picture."), True
    return f"Website updated with the new {noun} picture.", False
