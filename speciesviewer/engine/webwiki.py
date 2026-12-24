"""The Wikipedia block on a species page (template token %%187%%), and its maps.

ONE JOB: turn the master's Wikipedia store (engine/wikipedia_info) into HTML for
one species page, and put the range maps on the master site.

INVARIANTS
  * "" for a species the store has no article for — the token is safe on every
    page, and a build never goes to the internet.
  * The same English block on both language pages (the article is English).
  * Credits always shown: the article (CC BY-SA 4.0) and the map's own page.
  * Maps live on the MASTER site, `includes web/wikimaps/`, one copy shared by
    every trip; never inside biota/ (a picture folder holds pictures only).
"""
from __future__ import annotations

import html
import logging
import os

from engine import wikipedia_info as wi

logger = logging.getLogger("speciesviewer")

MAP_TALL = 200         # px: height of a tall or square map, so the first picture stays in view
MAP_WIDE = 320         # px: width of a wide map (its stored width), so the map reads well
WIDE = 1.2             # width / height above this = a wide map
SMALL = "font-size:13px;color:#666;margin:2px 0"   # credits: same size as the status line

# The article stays English (one shared text); only the page's own words follow
# the page language (HTMLtemplates/words/<code>.ini, keys wiki_*).
WORD_KEYS = {"from": "wiki_from", "text": "wiki_text", "map": "wiki_map",
             "on_commons": "wiki_on_commons", "status": "wiki_status"}


def _words(MyProject) -> dict:
    """The block's words in the page language. The two that are glued to what
    follows keep their space (a word list trims its values)."""
    from engine.webtemplates import word
    from utils.languages import second
    real = "en" if _language(MyProject) != "nl" else (second(_master_disk(MyProject) or None) or "nl")
    w = {k: word(real, key) for k, key in WORD_KEYS.items()}
    w["on_commons"] = " " + w["on_commons"]
    w["status"] = w["status"] + " "
    return w


def _language(MyProject) -> str:
    try:
        return MyProject.getLanguage() or "en"
    except Exception:
        return "en"


def _png_size(path) -> tuple[int, int]:
    """Width and height from a PNG's header (no image library needed); (0, 0) if unreadable."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    except OSError:
        pass
    return 0, 0


def _master_disk(MyProject) -> str:
    try:
        return MyProject.getMasterRepository() or ""
    except Exception:
        return ""


def _master_web(MyProject) -> str:
    from engine.websupport import masterWebRoot
    return masterWebRoot(MyProject, MyProject.getBiotaWebRoot())


def species_block(MyProject, species: dict) -> str:
    """The block for one species page, or ""."""
    sci = (species or {}).get("ScientificName", "")
    master = _master_disk(MyProject)
    row = wi.entry(master, sci) if master and sci else None
    if not row:
        return ""
    url = html.escape(row.get("Url", ""), quote=True)
    title = html.escape(row.get("Title", ""))
    words = _words(MyProject)
    map_html = map_credit = ""
    path = wi.map_path(master, row) if row.get("MapFile") else None
    if path is not None:
        src = html.escape(_master_web(MyProject) + wi.WEB_MAP_DIR + row["MapFile"], quote=True)
        page = html.escape(row.get("MapPage", ""), quote=True)
        w, h = _png_size(path)
        if w and h and w > WIDE * h:     # wide map (world, continent): wider, centred on the text
            box, size = f"flex:0 0 {MAP_WIDE}px;align-self:center", f'width="{MAP_WIDE}"'
        else:                            # tall or square map: at most MAP_TALL high
            box = "flex:0 0 auto"
            size = (f'height="{MAP_TALL}" width="{round(MAP_TALL * w / h)}"' if w and h
                    else f'width="{MAP_TALL}"')
        map_html = (f'<a href="{url}" title="Wikipedia: {title}" style="{box}">'
                    f'<img src="{src}" {size} alt="{words["map"]}" loading="lazy" '
                    f'style="display:block"></a>\n')
        map_credit = (f'<p style="{SMALL}"><a href="{page}">{words["map"]}</a>'
                      f'{words["on_commons"]}</p>\n')
    extras = []
    if row.get("IUCN"):
        extras.append(words["status"] + html.escape(row["IUCN"]))
    if row.get("ObservationOrg"):
        obs = html.escape(row["ObservationOrg"], quote=True)
        extras.append(f'<a href="https://observation.org/species/{obs}/">Observation.org</a>')
    extras_html = (f'<p style="font-size:13px;margin:6px 0">{" · ".join(extras)}</p>\n'
                   if extras else "")
    return ('<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start;margin-top:12px">\n'
            + map_html
            + '<div style="flex:1 1 300px">\n'
            + row.get("Html", "") + "\n"
            + extras_html
            + f'<p style="{SMALL}">{words["from"]}: <a href="{url}">{title}</a> · {words["text"]} '
              '<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a></p>\n'
            + map_credit
            + '</div>\n</div>\n')


def put_maps(MyProject, sftp) -> int:
    """Upload the store's range maps to the master site. The upload cache skips
    every map already there, so after the first time this sends only new ones.
    Returns how many were sent."""
    master = _master_disk(MyProject)
    folder = wi.store_dir(master) / "maps" if master else None
    if folder is None or not folder.is_dir():
        return 0
    target = sftp.remotePrefix() + _master_web(MyProject) + wi.WEB_MAP_DIR
    sent = 0
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".png"):
            continue
        try:
            if not sftp.cachedUpload(str(folder / name), target + name, preserve_mtime=True):
                sent += 1
        except Exception as e:
            logger.warning(f"Range map {name} not uploaded: {e}")
    if sent:
        logger.info(f"Uploaded {sent} range map(s) for the species pages.")
    return sent


def put_map_for(MyProject, sftp, sci: str) -> bool:
    """Upload the range map of one species' page (the viewer's ↻ Web). True = sent."""
    master = _master_disk(MyProject)
    row = wi.entry(master, sci) if master else None
    path = wi.map_path(master, row) if row else None
    if path is None:
        return False
    remote = sftp.remotePrefix() + _master_web(MyProject) + wi.WEB_MAP_DIR + path.name
    return not sftp.cachedUpload(str(path), remote, preserve_mtime=True)
