"""Author and rights of a picture: four standard fields, their defaults, and
writing them.

ONE JOB: read, write and fill the four author/rights fields of a picture, and
keep the defaults the user set for them (Settings ▸ Author & rights). Plan:
docs/plans/author_rights_plan.md.

The four fields are standard XMP, so PhotoLab, Lightroom and Photo Mechanic
read them without help:

    Author       XMP-dc:Creator              PhotoLab "Author", IPTC "Creator"
    Copyright    XMP-dc:Rights               PhotoLab "Copyright"
    Usage terms  XMP-xmpRights:UsageTerms    IPTC "Rights Usage Terms" (the licence)
    Licence URL  XMP-xmpRights:WebStatement  IPTC "Copyright URL"

A camera set up with its owner's name writes EXIF Artist / Copyright into the
RAW; the sidecar recipe (engine.sidecarlib.sidecar_opts) carries those across
as XMP-tiff:Artist / XMP-tiff:Copyright. They count as "already set": a
default never covers what the camera (or anyone else) wrote.

INVARIANTS
  - Fill never overwrites. A default goes only into a field that is empty in
    the file AND has no camera value.
  - Only XMP sidecars and JPG/HEIC/PNG files are written; never a RAW, never a
    .dop. The callers hand in the writable files (the editor uses the
    collection's location_targets, card read the sidecars it just made).
  - Every write is checked: exiftool_write raises on a refused write, and a
    batch fill reads the files back and counts what really landed.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger("speciesviewer")

SECTION = "picture_rights"

# (key, label, tag written, tags that also count as set — camera values)
FIELDS = (
    ("author", "Author", "XMP-dc:Creator", ("XMP-tiff:Artist", "IFD0:Artist")),
    ("copyright", "Copyright", "XMP-dc:Rights", ("XMP-tiff:Copyright", "IFD0:Copyright")),
    ("terms", "Usage terms", "XMP-xmpRights:UsageTerms", ()),
    ("url", "Licence URL", "XMP-xmpRights:WebStatement", ()),
)
KEYS = tuple(f[0] for f in FIELDS)
_TAG = {f[0]: f[2] for f in FIELDS}
_READ_TAGS = tuple(t for f in FIELDS for t in (f[2], *f[3]))

# Files that may carry these fields. A RAW never; a .dop never.
WRITABLE_EXTS = frozenset({".xmp", ".jpg", ".jpeg", ".heic", ".heif", ".png"})


# ── defaults (per-user config) ───────────────────────────────────────────────

def defaults() -> dict:
    """{key: text} as set in Settings ▸ Author & rights; "" when not set."""
    from utils.config import get_setting
    return {k: (get_setting(SECTION, k, fallback="") or "") for k in KEYS}


def save_default(key: str, text: str) -> None:
    from utils.config import set_setting
    # ConfigParser interpolates "%": a URL with %20 in it would not read back.
    set_setting(SECTION, key, (text or "").strip().replace("%", "%%"))


def fill_on_card_read() -> bool:
    from utils.config import get_setting
    return (get_setting(SECTION, "fill_on_card_read", fallback="no") or "").lower() == "yes"


def set_fill_on_card_read(on: bool) -> None:
    from utils.config import set_setting
    set_setting(SECTION, "fill_on_card_read", "yes" if on else "no")


def name_on_website() -> str:
    """The name for the "Photos © …" line at the foot of every web page; "" =
    no line (the box is not ticked, or no author is filled in)."""
    return defaults()["author"].strip() if line_on_website() else ""


def line_on_website() -> bool:
    from utils.config import get_setting
    return (get_setting(SECTION, "on_website", fallback="no") or "").lower() == "yes"


def set_line_on_website(on: bool) -> None:
    from utils.config import set_setting
    set_setting(SECTION, "on_website", "yes" if on else "no")


# The usual copyright line; Settings offers it as the automatic choice.
STANDARD_COPYRIGHT = "© {year} {author}"


def expand(template: str, capture_date: str | None = None, author: str = "") -> str:
    """The default with {year} filled in from the capture date
    ("2024:11:03 10:00:00" → 2024; without a date: this year) and {author}
    with the picture's author. "" when {author} is asked for and there is
    none — a copyright line without a name is worse than no line."""
    template = template or ""
    if "{author}" in template:
        if not (author or "").strip():
            return ""
        template = template.replace("{author}", author.strip())
    if "{year}" not in template:
        return template
    year = (capture_date or "")[:4]
    if not (len(year) == 4 and year.isdigit()):
        from datetime import date
        year = str(date.today().year)
    return template.replace("{year}", year)


# ── reading ──────────────────────────────────────────────────────────────────

def _text(v) -> str:
    """exiftool -j gives a list for dc:creator with several names."""
    if isinstance(v, list):
        return "; ".join(str(x) for x in v if str(x).strip())
    return "" if v is None else str(v).strip()


def values_of(row: dict) -> dict:
    """{key: (value, from_camera)} for one exiftool -j -G1 row. A field the
    file does not carry itself but the camera wrote comes back as
    (camera value, True); a field with neither as ("", False)."""
    out = {}
    for key, _label, tag, fallbacks in FIELDS:
        own = _text(row.get(tag))
        if own:
            out[key] = (own, False)
            continue
        cam = next((_text(row.get(t)) for t in fallbacks if _text(row.get(t))), "")
        out[key] = (cam, bool(cam))
    return out


def _read_rows(files) -> dict:
    """{normcase path: row} for the files that exist — one exiftool call."""
    from engine.exif_writer import exiftool_read_json
    files = [str(f) for f in files if f and os.path.exists(str(f))]
    if not files:
        return {}
    args = ["-G1", "-a", "-DateTimeOriginal", *(f"-{t}" for t in _READ_TAGS)]
    out = {}
    for row in exiftool_read_json(args, files):
        src = row.get("SourceFile")
        if src:
            out[os.path.normcase(os.path.normpath(src))] = row
    return out


def read(files) -> dict:
    """{key: (value, from_camera)} of one picture, from its files in order
    (the sidecar first): the first file that carries a field gives it."""
    rows = _read_rows(files)
    merged = {k: ("", False) for k in KEYS}
    for f in files:
        row = rows.get(os.path.normcase(os.path.normpath(str(f))))
        if not row:
            continue
        for key, (val, cam) in values_of(row).items():
            have, have_cam = merged[key]
            # A file's own value beats a camera value found earlier.
            if val and (not have or (have_cam and not cam)):
                merged[key] = (val, cam)
    return merged


# ── the website's small copies ───────────────────────────────────────────────

_NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
       "dc": "http://purl.org/dc/elements/1.1/",
       "xmpRights": "http://ns.adobe.com/xap/1.0/rights/"}
_ARTIST, _COPYRIGHT = 0x013B, 0x8298                     # EXIF, in the main image's block


def carry_into_copy(image) -> dict:
    """The save() arguments that give a small copy of `image` (an opened Pillow
    JPG) the same author and rights. Only those: no place, date or camera — a
    protected species' GPS must not travel along. {} when there are none."""
    from xml.etree import ElementTree as ET
    from xml.sax.saxutils import escape
    out = {}
    try:
        from PIL import Image
        old, new = image.getexif(), Image.Exif()
        for tag in (_ARTIST, _COPYRIGHT):
            value = old.get(tag)
            if isinstance(value, str) and value.strip("\0 "):
                # Pillow reads the bytes as latin-1 and would write "©" as "?".
                new[tag] = value.encode("latin-1", "replace")
        if len(new):
            out["exif"] = new
    except Exception as e:
        logger.debug(f"Author/rights: EXIF not carried into the small copy: {e}")
    try:
        packet = image.info.get("xmp")
        if packet:
            if isinstance(packet, bytes):
                packet = packet.strip(b"\0 \r\n\t")
            root, body = ET.fromstring(packet), ""
            for prefix, name, box in (("dc", "creator", "Seq"), ("dc", "rights", "Alt"),
                                      ("xmpRights", "UsageTerms", "Alt")):
                found = [(li.text or "").strip() for li in root.iterfind(
                    f".//{prefix}:{name}/rdf:{box}/rdf:li", _NS)]
                lang = ' xml:lang="x-default"' if box == "Alt" else ""
                items = "".join(f"<rdf:li{lang}>{escape(t)}</rdf:li>"
                                for t in (found[:1] if box == "Alt" else found) if t)
                if items:
                    body += f"<{prefix}:{name}><rdf:{box}>{items}</rdf:{box}></{prefix}:{name}>"
            key = f"{{{_NS['xmpRights']}}}WebStatement"
            url = next((d.get(key) for d in root.iterfind(".//rdf:Description", _NS) if d.get(key)),
                       None) or root.findtext(".//xmpRights:WebStatement", "", _NS)
            if url.strip():
                body += f"<xmpRights:WebStatement>{escape(url.strip())}</xmpRights:WebStatement>"
            if body:
                spaces = " ".join(f'xmlns:{p}="{u}"' for p, u in _NS.items())
                out["xmp"] = (
                    '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
                    f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {spaces}>'
                    f'<rdf:Description rdf:about="">{body}</rdf:Description></rdf:RDF></x:xmpmeta>'
                    '<?xpacket end="w"?>').encode("utf-8")
    except Exception as e:
        logger.debug(f"Author/rights: XMP not carried into the small copy: {e}")
    return out


# ── writing by hand (the editor) ─────────────────────────────────────────────

def writable(files) -> list[str]:
    return [str(f) for f in files if Path(str(f)).suffix.lower() in WRITABLE_EXTS]


def write(files, key: str, text: str) -> tuple[int, list[str]]:
    """Set one field in every writable file of a picture; "" clears it.
    Returns (files written, names that failed)."""
    from engine.exif_writer import exiftool_write
    tag = _TAG[key]
    text = (text or "").strip()
    done, failed = 0, []
    for f in writable(files):
        try:
            exiftool_write(f, [f"-{tag}={text}"])
            done += 1
        except Exception as e:
            logger.warning(f"Author/rights: could not write {Path(f).name}: {e}")
            failed.append(Path(f).name)
    return done, failed


# ── filling empty fields from the defaults ───────────────────────────────────

def plan_fill(row: dict, defaults_: dict) -> list[str]:
    """The exiftool arguments that put the defaults into the empty fields of
    one file (its -G1 row). [] when every default is empty or already set."""
    have = values_of(row)
    date = _text(row.get("ExifIFD:DateTimeOriginal") or row.get("XMP-exif:DateTimeOriginal")
                 or row.get("DateTimeOriginal"))
    # {author} is the picture's own author: the one already there (also a
    # camera's), else the default author this fill puts in.
    author = have["author"][0] or expand((defaults_.get("author") or "").strip(), date)
    args = []
    for key in KEYS:
        template = (defaults_.get(key) or "").strip()
        if template and not have[key][0]:
            value = expand(template, date, author)
            if value:
                args.append(f"-{_TAG[key]}={value}")
    return args


def fill_missing(files, log=None, defaults_: dict | None = None) -> tuple[int, int]:
    """Put the defaults into the empty fields of `files` (sidecars / JPGs).
    One read, one batch write, one read back. Returns (files filled, files
    that should have been filled and were not)."""
    from engine.exif_writer import exiftool_write_batch
    log = log or logger
    d = defaults_ if defaults_ is not None else defaults()
    if not any((d.get(k) or "").strip() for k in KEYS):
        return 0, 0
    files = writable(files)
    rows = _read_rows(files)
    items = []
    for f in files:
        row = rows.get(os.path.normcase(os.path.normpath(f)))
        if row is None:
            continue
        args = plan_fill(row, d)
        if args:
            items.append((f, args))
    if not items:
        return 0, 0
    exiftool_write_batch(items)
    # Read back: a refused write still exits 0, so count what is really there.
    after = _read_rows([f for f, _a in items])
    failed = [f for f, _a in items
              if plan_fill(after.get(os.path.normcase(os.path.normpath(f)), {}), d)]
    filled = len(items) - len(failed)
    if failed:
        log.warning(f"Author and rights: {len(failed)} of {len(items)} file(s) were "
                    f"not filled, e.g. {Path(failed[0]).name}.")
    if filled:
        log.info(f"Author and rights: your defaults went into {filled} file(s).")
    return filled, len(failed)
