"""Species Image Preview implementation of the picture-provider contract.

Per-UPN view over the preview's FilePicture (day-folder mode: fpr loaded via
readMaster + readTripDay). Converges the preview onto "pictures" (UPN) instead
of one card per file, so it shares the field set + UI with the Rating Editor.

Editability: colour + description are writable (FilePicture.updateLabel /
updateDescription handle XMP + JPG siblings + CSV). Rating is read-only (this
engine has no rating writer); species editing stays in SpeciesInfoDialog for
now, so set_species is not offered. The preview also exposes has_gps and
error_msg for its missing-GPS / warnings filters.

Foundation only — not yet wired into ImagePreviewDialog (the grid rewire is the
next step). The virtual-trip file_list mode (no fpr) is not covered here.
"""

from __future__ import annotations

import os
import json
import logging
import re
import subprocess
from pathlib import Path


from gui.picture_provider import (
    PictureItem, PictureCollection, ExifSummary, PixmapCallback, exif_from_rows,
    sweep_dop, apply_crop, crop_for, exposure_for, jpg_is_crop_by_size,
    jpg_ignores_crop, better_jpg)
from gui.image_loader import AsyncImageLoader
from gui.load_image import load_upright
from gui.rating_editor import _compute_rate
from engine.exif_writer import exiftool_write
from engine.sidecarlib import push_metadata_to_dop, sidecars_for_marks
from utils.sidecar_policy import (
    color_rating_to_xmp_enabled, color_rating_to_dop_enabled,
)
from utils.raw_extensions import RAW, DXO_RAW, VIDEO, bare, HEIC, JPEG, OTHER_IMAGE, SELF_DESCRIBING

logger = logging.getLogger("speciesviewer")

# (picture, colour) pairs already reported as "Colour kept" this session.
_KEEPS_LOGGED: set = set()

_RAW_EXTS = RAW  # canonical table; was missing .cr3/.dng/.raf — see utils/raw_extensions.py
_VIDEO_EXTS = VIDEO  # canonical table — see utils/raw_extensions.py


def preview_cache_dir_for(src_folder: Path) -> Path:
    """AppData-based preview cache directory for src_folder.

    Uses a short SHA-1 of the normalised folder path as a subdirectory so files
    with identical stems from different trip days never collide. The layout, the
    LRU stamp and the hygiene sweep all live in utils.preview_cache — this is the
    name the viewers already import.
    """
    from utils.preview_cache import cache_dir_for
    return cache_dir_for(src_folder)


def _safe_int(s, default=None):
    try:
        return int(s)
    except (ValueError, TypeError):
        return default


def cached_jpg_for(src: Path | None, cache_dir: Path) -> Path | None:
    """Return a synchronously-loadable JPG for `src`: the file itself if it is
    already a JPG, else a cached preview (extracting from RAW / decoding HEIC on
    first use). Shared by both preview collections so the day-folder and
    virtual-trip modes decode identically. Returns None if nothing loadable."""
    if src is None or not src.exists():
        return None
    # Formats Qt decodes on its own are handed back as-is — every caller loads
    # the result with QImage(), which reads PNG and TIFF as happily as JPEG.
    # Sending a PNG down the RAW-extractor path instead (which is what happened
    # until the culling grid started accepting them) produces "Unsupported file
    # format or not RAW file" and a permanently grey card.
    if src.suffix.lower() in JPEG | OTHER_IMAGE:
        return src
    from utils import preview_cache
    # Records WHICH source folder this cache folder belongs to (the hash is
    # one-way), so the hygiene sweep can later tell a live entry from the leavings
    # of a deleted trip.
    preview_cache.ensure_dir(cache_dir, src.parent)
    cache = cache_dir / (src.stem + ".jpg")
    if cache.exists():
        preview_cache.touch(cache)   # LRU: a preview you still look at never ages out
        return cache
    # HEIC *and* HEIF — from the canonical table, because this branch used to
    # test ".heic" alone and a .heif was therefore handed to the RAW extractor,
    # which has no preview to find and returns None: a permanently grey card.
    if src.suffix.lower() in HEIC:
        try:
            from PIL import Image
            from gui.preview_extract import preview_limits
            from utils.heic_read import open_upright      # macOS first on a Mac
            # Same size rule as a RAW's embedded preview. This used to be a
            # hard-coded 1600, which made an iPhone picture the one thing in the
            # cache that rendered softer than everything else for no stated reason.
            max_edge, quality = preview_limits()
            im = open_upright(src)
            if max_edge > 0:
                im.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            # Temp file + os.replace, never a write straight onto `cache`.
            # Decoding a 12 MP HEIC takes ~0.5 s and several cards are decoded at
            # once, so a reader arriving mid-write got a TRUNCATED jpg, QImage
            # returned null, and the card showed "(no image)" — with no disk thumb
            # saved, so it stayed blank for that session while the same picture's
            # smaller filmstrip thumb, decoded seconds later, came out fine. That
            # is exactly what happened to one HEIC of a 322-picture day on
            # 2026-09-24. os.replace is atomic, so a reader sees either no file or
            # a complete one — the same guarantee the RAW path gets from funnelling
            # every extraction through one stay_open exiftool.
            tmp = cache.with_name(cache.name + f".tmp{os.getpid()}")
            im.convert("RGB").save(str(tmp), "JPEG", quality=quality, optimize=True)
            os.replace(tmp, cache)
            return cache
        except Exception as e:
            logger.warning(f"HEIC decode failed for {src.name}: {e}")
            return None
    if src.suffix.lower() in _VIDEO_EXTS:
        from gui.preview_extract import extract_video_frame_bytes
        data = extract_video_frame_bytes(src)
        if data is None:
            return None
        try:
            cache.write_bytes(data)
            return cache
        except Exception as e:
            logger.warning(f"Could not write video-frame preview cache {cache.name}: {e}")
            return None
    # One shared, serialised exiftool — never a per-RAW process storm (which
    # intermittently yielded an empty preview → blank cards).
    from gui.preview_extract import extract_preview_to
    if extract_preview_to(src, cache):
        return cache
    return None



# ── colour-loss diagnostics (2026-09-25) ──────────────────────────────────────
# A colour is applied, shows on the card, and is gone moments later — on disk as
# well as on screen. Nothing in the write path reported a failure, so the loss is
# happening somewhere between the write and the next read. These log every hop
# with the value as the FILE has it, read back fresh, never from any cache.
_LBL_RE = __import__("re").compile(r'<xmp:Label>([^<]*)</xmp:Label>|xmp:Label="([^"]*)"')


def _label_on_disk(path):
    """The xmp:Label as the file has it this instant: '' when absent, None when
    unreadable. Deliberately a raw read — no exiftool, no cache, no provider."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            m = _LBL_RE.search(fh.read())
    except OSError:
        return None
    if not m:
        return ""
    return (m.group(1) or m.group(2) or "").strip()


def _dbg(where, key, path, extra=""):
    # Debug only — and checked first: _label_on_disk reads the sidecar.
    if not logger.isEnabledFor(logging.DEBUG):
        return
    logger.debug(f"[colour] {where:22} {key:34} disk={_label_on_disk(path)!r:10} {extra}")


def next_free_jpg(src) -> Path:
    """A free name for a second JPG beside `src` that still belongs to the same
    picture: <stem>-JPG-1.jpg, -2, … for a RAW, <stem>-HEIC-2.jpg, -3, … for a
    HEIC. deriveUniquePictureName cuts at "-jpg" and "-heic" (PhotoLab's own
    markers); a plain "_1" would make it another picture."""
    src = Path(src)
    marker, n = ("HEIC", 2) if src.suffix.lower() == ".heic" else ("JPG", 1)
    while any(src.with_name(f"{src.stem}-{marker}-{n}{ext}").exists()
              for ext in (".jpg", ".JPG", ".jpeg")):
        n += 1
    return src.with_name(f"{src.stem}-{marker}-{n}.jpg")


def _same_path(a, b) -> bool:
    """Same file, ignoring case and slash style (Windows: IMG_6706.JPG == img_6706.jpg)."""
    import os
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


class PreviewItem(PictureItem):
    can_edit_species = False      # species edits go through SpeciesInfoDialog

    @property
    def can_edit_description(self) -> bool:
        return not self._c.read_only

    @property
    def can_edit_headline(self) -> bool:
        # The landscape / context-photo title; same write rule as the description.
        return not self._c.read_only

    def __init__(self, collection: "PreviewCollection", upn_key: str):
        self._c = collection
        self._key = upn_key

    # Rating + colour are only editable when the picture has a file we can write
    # the value into (an XMP sidecar or a JPG). HEIC-only / PNG-only pictures
    # have neither — a star/colour set on them would live only in the CSV and be
    # lost on the next Read & Summarize — so the card greys those controls. (The
    # durable-HEIC-capture follow-up is tracked in project memory.)
    @property
    def can_edit_rating(self) -> bool:
        return self._c.has_writable_sidecar(self._key)

    @property
    def can_edit_color(self) -> bool:
        return self._c.has_writable_sidecar(self._key)

    @property
    def _row(self) -> dict:
        return self._c.fpr.upn.UniquePictureName_dict.get(self._key, {})

    @property
    def _rep(self) -> str:
        """A representative filename for fpr.* calls (they map filename→UPN)."""
        return self._c.rep_filename(self._key)

    # identity
    @property
    def key(self) -> str:
        return self._key

    def _profile_lines(self) -> list:
        """The row's NL/EN/Sci names as (text, is_sci) lines in the collection's
        display profile — deduped, fallback-filled. [] when the row has no names."""
        from utils.name_profile import name_lines, effective_profile
        prof = getattr(self._c, "_name_profile", "") or effective_profile()
        return name_lines(self._row, prof)

    @property
    def display_name(self) -> str:
        # A landscape / context "blog extra" is titled by its Headline (what the
        # website shows). A topic-filed landscape now carries a synthetic species
        # name (the year leaf, e.g. "2026"), so this must win BEFORE the species
        # name, not after.
        if self.is_blog_extra and self.headline:
            return self.headline
        lines = self._profile_lines()
        if lines:
            return lines[0][0]
        name = self._c.fpr.getSpeciesName(self._rep)
        return name or self._key

    @property
    def name_triple(self) -> dict:
        r = self._row
        return {"nl": r.get("NLSoortNaam", "") or "",
                "en": r.get("EngSoortNaam", "") or "",
                "sci": r.get("WetSoortNaam", "") or ""}

    @property
    def display_lines(self) -> list:
        # Follow the display profile: up to three deduped NL/EN/Sci lines, sex/age
        # suffix on the primary line. Blog extras keep their single Headline line.
        if self.is_blog_extra and self.headline:
            return [(self.headline, False)]
        lines = self._profile_lines()
        if not lines:
            name = self._c.fpr.getSpeciesName(self._rep) or self._key
            return [(name, False)]
        suffix = self.qualifier_suffix or ""
        if suffix:
            t, s = lines[0]
            lines = [(t + suffix, s)] + lines[1:]
        return lines

    @property
    def qualifier_suffix(self) -> str:
        from gui.culling_species import qualifier_suffix_from_subject
        try:
            return qualifier_suffix_from_subject(self._c.fpr.getSubject(self._rep))
        except Exception:
            return ""

    # read fields
    @property
    def species(self) -> str:
        return self._c.fpr.getSpeciesName(self._rep)

    @property
    def headline(self) -> str:
        return self._row.get("Headline", "")

    @property
    def is_blog_extra(self) -> bool:
        from engine.speciesclassification import SpeciesClassification
        try:
            return SpeciesClassification.isBlogExtra(self._c.fpr.getSubject(self._rep))
        except Exception:
            return False

    @property
    def description(self) -> str:
        return self._c.fpr.getDescription(self._rep)

    @property
    def rating(self) -> int:
        return _safe_int(self._row.get("Rating", "0")) or 0

    @property
    def color(self) -> str:
        return (self._c.fpr.getColor(self._rep) or "").capitalize()

    @property
    def rate(self):
        r = self._row.get("Rate")
        return _safe_int(r) if r not in (None, "") else None

    @property
    def date(self) -> str:
        """Capture time. The UPN summary row often lacks it in the LIVE pipeline
        fpr (only the per-file rows carry EXIF:DateTimeOriginal until a write), so
        fall back to a file row — otherwise the map/travel-path/time-bracket and
        the grid's shooting-order sort all see empty dates."""
        dt = self._row.get("DateTimeOriginal", "")
        if dt:
            return dt
        for fname in self._c._files(self._key):
            frow = self._c.fpr.fi.files_dict.get(fname)
            if frow:
                d = (frow.get("EXIF:DateTimeOriginal")
                     or frow.get("DateTimeOriginal") or "")
                if d:
                    return d
        return ""

    @property
    def place_fields(self) -> dict:
        """Reverse-geocoded location text from the picture's data_pictures row —
        drives the map tooltip's place name (falls back to coordinates when these
        are empty). Mirrors the culling item's place_fields."""
        r = self._row
        return {k: str(r.get(k, "") or "")
                for k in ("Location", "City", "Municipality", "State")}

    @property
    def error_msg(self) -> str:
        return self._c.fpr.getErrorMsg(self._rep)

    @property
    def has_jpg(self) -> bool:
        return self._c.jpg_path(self._key) is not None

    @property
    def discard_allowed(self) -> bool:
        """Whether Blue/Purple (the discard labels) may be set on this picture even
        though it has a JPG. Normally a JPG-bearing picture can't be discarded (the
        JPG is the finished asset), so those labels are greyed. In a trip cull we
        allow it — the JPG can be culled unless it is published in a blog, which the
        delete step enforces with a warning."""
        return getattr(self._c, "allow_jpg_discard", False)

    @property
    def has_gps(self) -> bool:
        return self._c.has_gps(self._key)

    @property
    def has_crop(self) -> bool:
        return self._c.crop_present(self._key)

    @property
    def crop_rect(self) -> dict | None:
        return self._c.crop_rect(self._key)

    @property
    def jpg_out_of_date(self) -> bool:
        return self._c.jpg_out_of_date(self._key)

    @property
    def file_exts(self) -> list[str]:
        files = self._row.get("Files", [])
        exts = ({Path(f).suffix.lstrip(".").upper() for f in files if f}
                if isinstance(files, list) else set())
        if self._key in getattr(self._c, "_extra_jpgs", {}):
            exts.add("JPG")   # a render found on disk but not yet in the file list
        return sorted(exts)

    @property
    def exif(self) -> ExifSummary:
        summary = exif_from_rows(self._row, self._c.rep_file_row(self._key))
        # A GPS pasted this session isn't in self._row (see note_gps_written) —
        # show it anyway instead of leaving the field blank until a re-read.
        override = getattr(self._c, "_gps_override", {}).get(self._key)
        if override:
            lat, lon = override
            summary.gps = f"{lat:.6f}, {lon:.6f} (just placed)"
        return summary

    # write ops
    def set_rating(self, value: int) -> None:
        self._c.apply(self._key, new_stars=value)

    def set_color(self, value: str) -> None:
        # Routed through apply (not fpr.updateLabel) so Rate recomputes too.
        self._c.apply(self._key, new_color=value)

    def set_description(self, value: str) -> None:
        self._c.fpr.updateDescription(self._rep, value)

    def set_headline(self, value: str) -> None:
        self._c.fpr.updateHeadline(self._rep, value)

    # async image
    def request_thumbnail(self, target_w: int, on_ready: PixmapCallback) -> None:
        self._c.request_image(self._key, target_w, on_ready)

    def request_full_pixmap(self, on_ready: PixmapCallback) -> None:
        self._c.request_image(self._key, None, on_ready)

    # crop suggestion — a picture with a RAW or an original camera JPG to
    # re-develop (a HEIC-only / render-only UPN has nothing to seed). Post-cull
    # the crop still seeds PhotoLab/Lightroom.
    @property
    def can_set_crop(self) -> bool:
        return (not self._c.read_only
                and self._c._crop_source(self._key) is not None)

    def request_uncropped_pixmap(self, on_ready: PixmapCallback) -> None:
        self._c.request_raw_uncropped(self._key, on_ready)

    def set_crop(self, crop: dict):
        return self._c.set_crop(self._key, crop)

    # exposure suggestion — same carve-out as crop.
    @property
    def can_set_exposure(self) -> bool:
        return (not self._c.read_only
                and self._c._crop_source(self._key) is not None)

    @property
    def exposure(self) -> float:
        return self._c._exposure_for(self._key) or 0.0

    def set_exposure(self, value: float) -> None:
        return self._c.set_exposure(self._key, value)


class PreviewCollection(PictureCollection):
    # The day-folder XMPs are the same files PhotoLab/Lightroom write, so the
    # post-Read&Summarize viewer can pick up external colour/rating edits live —
    # same machinery (watcher + app-active + F5) as the culling viewer.
    supports_external_refresh = True

    # A viewer over pictures we must not touch (the virtual trip's files ARE the
    # master's — see the Album Rating Editor, read-only for the same reason). The
    # flag greys the edit affordances (rating / colour / description / crop) AND
    # hard-refuses the write paths, so a stray caller can't slip past the UI.
    read_only = False

    # THE ONE CARVE-OUT from read_only: GPS + place may still be written.
    #
    # A virtual trip's pictures ARE the master's, which is exactly why the map is
    # otherwise look-don't-touch. But it is also the best surface we have for
    # FIXING the master's missing coordinates — the day map, the no-GPS tray and
    # the time-interpolated position suggestion already exist and are proven. So
    # geotagging is allowed through deliberately, and only from a caller that opts
    # in; rating, colour, crop, description and delete stay refused.
    #
    # Fill-empties only: the map's drag-a-bubble-to-MOVE (which overwrites GPS the
    # camera recorded) is switched off in this mode. Cleaning up the master means
    # adding what is missing, never overwriting what is already there.
    allow_geotag = False

    # Whether Blue/Purple (discard labels) may be set on a JPG-bearing picture. Off
    # by default (a JPG is the finished asset); the trip-cull viewer turns it on so
    # a JPG that isn't published in a blog can be marked for delete.
    allow_jpg_discard = False

    def __init__(self, fpr, *, loader: AsyncImageLoader | None = None,
                 read_only: bool = False, allow_geotag: bool = False):
        self.fpr = fpr
        self.read_only = bool(read_only)
        self.allow_geotag = bool(allow_geotag)
        # Which of NL/EN/Sci reads out under each card — the global default (the
        # culling viewer has no per-trip override). Items resolve their names
        # through this so the culling grid follows the same profile as everywhere.
        from utils.name_profile import effective_profile
        self._name_profile = effective_profile()
        self._loader = loader or AsyncImageLoader()
        # Scaled-thumbnail cache, shared with the large-viewer filmstrip via this
        # same collection: a colour-filter rebuild re-attaches pixmaps instead of
        # re-decoding every preview. Keyed by (key, width, image signature).
        from gui.thumb_cache import ThumbCache
        self._thumb_cache = ThumbCache()
        # {upn -> its render shows the full frame, not the crop}: filled by
        # request_image (gui.picture_provider.jpg_ignores_crop).
        self._jpg_stale: dict[str, bool] = {}
        self._order: list[str] = []
        self.rebuild()
        # Baseline the colour/rating sidecar mtimes NOW (the fpr matches disk at
        # load), so the first refresh detects only what an external tool changes
        # afterwards — not the whole day.
        self._xmp_mtimes: dict = {}
        self._image_changed: set = set()
        self._baseline_xmp_mtimes()
        # Renders (DxO _DxO.jpg / LR exports) found on disk that aren't in the
        # pipeline file list yet (created after Read & Summarize). Side-channel so
        # the card note can show JPG without touching the fpr's file rows.
        self._extra_jpgs: dict = {}
        self._scan_extra_jpgs()
        # Baseline image signatures so refresh can tell a re-crop / new render
        # (re-decode) from a colour/rating text edit.
        self._img_sigs: dict = {k: self._img_sig(k) for k in self.all_keys()}
        # A single colour/rating edit rewrites BOTH day CSVs (data_pictures ≈ N
        # rows, data_files ≈ 2N). Tagging one card at a time on a 1000+ picture
        # day, that is the felt lag — so apply() only MARKS the CSVs dirty and a
        # debounced flush_csv() (host timer + focus-out + close + any real
        # refresh) does the write once the burst settles.
        self._csv_dirty_summary = False
        self._csv_dirty_files = False
        # Our own .xmp write trips the folder watcher ~400 ms later; that echo is
        # not an external edit and must not trigger a full disk re-read.
        self._self_write_ts = 0.0

    # ── ordering ──────────────────────────────────────────────────────────
    def rebuild(self, keys: list[str] | None = None) -> None:
        """Order the given UPN keys (or all) by capture time, so iPhone HEIC and
        Olympus ORF interleave in shooting order — same intent as the preview's
        per-file sort. `keys` lets the host pass a filtered subset."""
        self._present_cache = None
        if keys is None:
            keys = list(self.fpr.upn.UniquePictureName_dict.keys())
        self._order = sorted(keys, key=self._capture_key)

    def _capture_key(self, key: str):
        dt = self.fpr.upn.UniquePictureName_dict.get(key, {}).get("DateTimeOriginal", "")
        return (0, dt, key) if dt else (1, "", key)

    # ── filter helpers (host wires these to the filter buttons) ───────────
    def all_keys(self) -> list[str]:
        return list(self.fpr.upn.UniquePictureName_dict.keys())

    def warning_keys(self) -> list[str]:
        return [k for k in self.all_keys() if self.fpr.getErrorMsg(self.rep_filename(k))]

    def no_gps_keys(self) -> list[str]:
        return [k for k in self.all_keys() if not self.has_gps(k)]

    def uncertain_keys(self) -> list[str]:
        """UPNs whose identification is still open: a group ("oplurus sp"), a
        probable / possible ID or a "? name" (engine/species_count.py)."""
        from engine.species_count import is_uncertain_id
        pics = self.fpr.upn.UniquePictureName_dict
        return [k for k in self.all_keys()
                if is_uncertain_id(pics[k].get("subject", "") or "",
                                   pics[k].get("WetSoortNaam", "") or "")]

    def color_keys(self, colors: set[str]) -> list[str]:
        wanted = {c.lower() for c in colors}
        return [k for k in self.all_keys()
                if (self.fpr.getColor(self.rep_filename(k)) or "grey").lower() in wanted]

    def find_keys(self, query: str) -> list[str]:
        """UPNs whose species name OR raw tagged subject contains `query` (case-
        insensitive substring) — the 'find species' box. Matching the raw subject
        too means a typo'd/unresolved name (e.g. 'paraque') is still findable."""
        q = (query or "").strip().lower()
        if not q:
            return self.all_keys()
        out = []
        for k in self.all_keys():
            rep = self.rep_filename(k)
            name = (self.fpr.getSpeciesName(rep) or "").lower()
            subj = (self.fpr.getSubject(rep) or "").lower()
            if q in name or q in subj:
                out.append(k)
        return out

    def file_keys(self, query: str) -> list[str]:
        """UPNs whose name (the picture key, e.g. '2024 costa rica-nb188309')
        contains `query` — the 'find file' box. Works regardless of species
        recognition, so it finds problem pictures by filename fragment."""
        q = (query or "").strip().lower()
        if not q:
            return self.all_keys()
        return [k for k in self.all_keys() if q in k.lower()]

    def species_keys(self) -> list[str]:
        """UPNs that the user TRIED to identify: a resolved species OR a species
        warning (a name that didn't resolve — "may have a typo"). The latter
        carry no WetSoortNaam so they'd otherwise be invisible in this filter and
        never get committed; surfacing them (flagged with the ⚠ status icon) lets
        the user spot and fix the name. Plain untagged pictures stay excluded."""
        out = []
        for k in self.all_keys():
            rep = self.rep_filename(k)
            if (self.fpr.getSpeciesName(rep) or "").strip() or self.fpr.getErrorMsg(rep):
                out.append(k)
        return out

    def blog_extra_keys(self) -> list[str]:
        """UPNs marked as a landscape / context 'blog extra' — the subject carries
        the landscape marker. These ARE committable (they get a home in the master
        under topics/<topic>/<leaf>) but are counted and shown as landscapes, not
        species — so the Add-to-Master line doesn't call a landscape 'species 2025'.
        Keyed on the subject marker so it holds both BEFORE ingest (species not yet
        resolved) and AFTER (the topic leaf sits in the species name slot). Callers
        that also count species subtract this set to avoid double-counting a
        picture that carries both a real species and the marker. See topics.py."""
        from engine.speciesclassification import SpeciesClassification
        out = []
        for k in self.all_keys():
            rep = self.rep_filename(k)
            if SpeciesClassification.isBlogExtra(self.fpr.getSubject(rep) or ""):
                out.append(k)
        return out

    def jpg_keys(self) -> list[str]:
        """UPNs that have at least one JPG file — the 'JPG only' (column 2) set."""
        return [k for k in self.all_keys() if self.jpg_path(k) is not None]

    def present_keys(self) -> list[str]:
        """UPNs that still have at least one file physically on disk. The rest are
        'ghost' pictures — admin records whose files were deleted/moved — so the
        host can show an honest count instead of trusting the admin total. Cached
        per rebuild (one existence pass)."""
        if self._present_cache is None:
            self._present_cache = [k for k in self.all_keys()
                                   if self.has_disk_file(k)]
        return self._present_cache

    # ── PictureCollection ─────────────────────────────────────────────────
    def __len__(self) -> int:
        return len(self._order)

    def item(self, index: int) -> PreviewItem:
        return PreviewItem(self, self._order[index])

    def item_for_key(self, key: str) -> PreviewItem:
        """An item for ANY valid UPN — independent of the current filter/sort
        (`_order` may be a filtered subset, e.g. the 📍 no-GPS filter; the map
        plots all_keys and must still read a GPS'd picture's fields)."""
        if key not in self.fpr.upn.UniquePictureName_dict:
            raise KeyError(key)
        return PreviewItem(self, key)

    def index_of(self, key: str) -> int:
        return self._order.index(key)

    def cancel_pending_loads(self) -> None:
        self._loader.cancel_all()

    def species_editor_context(self, key: str):
        return self.fpr, [self.rep_full_path(key)]

    def file_directory(self, key: str) -> str:
        p = self.rep_full_path(key)
        return str(p.parent) if p and p.parent != p else ""

    def raw_path(self, key: str) -> Path | None:
        """Absolute path of the UPN's first RAW file (for opening in DxO)."""
        for fname in self._files(key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if ("." + frow.get("WindowsExtension", "").lower()) in _RAW_EXTS:
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        return None

    def _self_describing_source(self, key: str) -> Path | None:
        """The UPN's first HEIC/HEIF/PNG — a picture that carries no embedded
        preview but which Pillow opens directly (see preview_extract.bake_blog_jpg)."""
        for fname in self._files(key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if ("." + frow.get("WindowsExtension", "").lower()) in SELF_DESCRIBING:
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        return None

    def video_path(self, key: str) -> Path | None:
        """Absolute path of the UPN's video file, if it has one. QuickViewer's
        hook for playing a movie instead of showing a still — only relevant when
        raw_path() is None (a UPN with a RAW/JPG plays neither)."""
        for fname in self._files(key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and ("." + frow.get("WindowsExtension", "").lower()) in _VIDEO_EXTS:
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        return None

    def gps_source(self, upn_key: str):
        """The file to read GPS FROM — never just "the first file of the UPN".

        That used to be rep_full_path, i.e. whichever file the Read listed first.
        For an iPhone picture with a baked <stem>.jpg (Create JPG / HEIC crop) the
        JPG sorts first, and the bake writes bare pixels with NO metadata — so
        Get location read no GPS, skipped the picture silently ("wrote 0/1"), and
        every landscape (the pictures that get a blog JPG) never got a place name.
        The CSV row of that JPG does show GPS, but only because sv2 backfills it
        from the HEIC; the file itself has none.

        Preference: .xmp (where pasted/tracklog GPS lands) → RAW → HEIC/PNG →
        video → anything else; the first whose row carries a position wins, and
        with no row GPS at all the best-ranked file is still returned."""
        def rank(ext):
            ext = "." + ext
            if ext == ".xmp":
                return 0
            if ext in _RAW_EXTS:
                return 1
            if ext in SELF_DESCRIBING:
                return 2
            if ext in _VIDEO_EXTS:
                return 3
            return 4
        cands = []
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow or not frow.get("WindowsFileName"):
                continue
            ext = frow.get("WindowsExtension", "").lower()
            cands.append((rank(ext), Path(frow["WindowsFileName"]), frow))
        cands.sort(key=lambda c: c[0])                  # stable: keeps Read order within a rank
        for _r, p, frow in cands:
            if frow.get("Composite:GPSPosition") and p.exists():
                return p
        for _r, p, _f in cands:
            if p.exists():
                return p
        return self.rep_full_path(upn_key)

    def gps(self, upn_key: str):
        from gui.geolocate import gps_decimal
        p = self.gps_source(upn_key)
        return gps_decimal(p) if p else None

    def gps_cached(self, upn_key: str):
        """(lat, lon) parsed from the in-memory file rows' Composite:GPSPosition —
        no file read — so the map plots a whole day without an exiftool spawn per
        picture. Same DMS→decimal parse the master DB uses.

        A coordinate WE wrote this session wins over the row. The rows come from
        the last Read & Summarize and know nothing about a paste or a map
        placement until the next one; the override was written to the XMP on
        disk seconds ago. Without this the map rebuilt itself from the stale
        rows every time it re-opened, and a picture you had just placed was back
        in the no-GPS tray as if nothing had happened — the sidecar collection
        never had the bug because ITS note_gps_written writes into the very dict
        this reads, and only this one kept the two apart.
        """
        override = getattr(self, "_gps_override", {}).get(upn_key)
        if override:
            return override
        from engine.geo import parse_gps_dms
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            pos = frow.get("Composite:GPSPosition") or ""
            if pos:
                ll = parse_gps_dms(pos)
                if ll:
                    return ll
        return None

    def location_targets(self, upn_key: str):
        """The UPN's XMP/JPG files — where LR-style location text is written.

        When the file index carries no existing sidecar/JPG (a RAW whose .xmp was
        created after the last Read, or a stale/empty indexed path), fall back to
        the RAW's sibling `<stem>.xmp`: exiftool creates it, and it's the sidecar
        PhotoLab/Lightroom read. Only HEIC/PNG-only UPNs genuinely have nowhere to
        write — raw_path is None there, so they still return [].

        A read-only collection has NO write targets: that is what stops the map's
        drag-to-geotag reaching the master's sidecars through a virtual trip —
        UNLESS allow_geotag is set, the deliberate exception for cleaning up the
        master's missing coordinates (see the class comment). This method is THE
        gate every GPS/place write passes through, so the exception is made here,
        once, rather than at each call site."""
        if self.read_only and not self.allow_geotag:
            return []
        out = []
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if frow.get("WindowsExtension", "").lower() in ("xmp", "jpg", "jpeg"):
                wf = frow.get("WindowsFileName", "")
                if wf and Path(wf).exists():
                    out.append(wf)
        if out:
            return out
        raw = self.raw_path(upn_key)
        if raw:
            # Guardrail: the index named a sidecar/JPG but none resolved to a live
            # path (dead/stale/mangled WindowsFileName — the trip-side twin of the
            # master dead-link issue). Recompute from the RAW's real location and
            # log it, so we can measure how widespread stale trip sidecars are.
            named = [f for f in self._files(upn_key)
                     if Path(f).suffix.lower() in (".xmp", ".jpg", ".jpeg")]
            if named:
                logger.warning(
                    "location_targets: %s — indexed sidecar/JPG %s had no live path; "
                    "falling back to sibling .xmp next to %s",
                    upn_key, named, raw.name)
            return [str(raw.with_suffix(".xmp"))]
        return []

    # Location text lives in data_files.csv as these XMP:<field> columns —
    # Read Directory already wrote them, so read_location() below is a plain
    # in-memory lookup instead of an exiftool spawn per picture. CountryCode
    # is not one of the CSV's columns, so it always comes back empty here
    # (nothing in this collection's display reads it).
    _LOC_XMP_KEYS = {"Location": "XMP:Location", "City": "XMP:City",
                     "Municipality": "XMP:Municipality", "State": "XMP:State",
                     "Country": "XMP:Country"}

    def read_location(self, upn_key: str) -> dict:
        """Location text from the in-memory file rows data_files.csv already
        loaded — no exiftool spawn per navigation step, unlike a fresh read
        of the file (~0.3-0.8s, the dominant cost of stepping through the
        large viewer on a big day). Falls back to a direct file read only
        when the CSV has nothing for any of the UPN's files (e.g. a file
        added since the last Read Directory)."""
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            d = {field: frow.get(xmp_key) or ""
                for field, xmp_key in self._LOC_XMP_KEYS.items()}
            d["CountryCode"] = ""
            if any(d.values()):
                return d
        from gui.geolocate import read_location_fields
        for f in (self.location_targets(upn_key) or [self.rep_full_path(upn_key)]):
            if f and Path(f).exists():
                d = read_location_fields(f)
                if any(d.values()):
                    return d
        return {}

    def note_locations_written(self, fields_by_key: dict, protect=()) -> None:
        for key, fields in fields_by_key.items():
            self.note_location_written(key, fields, protect, persist=False)
        self.flush_csv()       # once, and a no-op when nothing changed

    def note_location_written(self, upn_key: str, fields: dict, protect=(),
                              persist=True) -> None:
        """An Edit/Get-location write just put these place fields into the
        UPN's XMP — patch the in-memory file rows so read_location() (which
        reads from here now, not a fresh exiftool spawn) reflects the write
        immediately rather than showing the pre-write value until the next
        Read Directory. `protect` names fields whose pre-existing value must
        be kept (a coarse reverse-geocode must not overwrite a hand-entered
        Location) — same contract as sidecar_provider's."""
        protect = set(protect)
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            for field, value in fields.items():
                if not value:
                    continue
                xmp_key = self._LOC_XMP_KEYS.get(field)
                if xmp_key is None:
                    continue   # CountryCode — not a CSV column, nothing to patch
                if field in protect and (frow.get(xmp_key) or "").strip():
                    continue
                frow[xmp_key] = value
        # And the PICTURE row + the day's CSVs, at once — as the Trip Species
        # Viewer does (RatingEditorCollection.note_location_written). A place name
        # then reaches the cards, the Editor and the next Write Blog without a
        # Read & Summarize. Only real columns: the CSV writer refuses unknown keys.
        # Never for a read-only view (an Album over the master's files, even with
        # allow_geotag): those rows are not a trip day's CSVs to rewrite.
        if self.read_only:
            return
        from engine.csv_columns import PICTURE_FIELDS
        row = self.fpr.upn.UniquePictureName_dict.get(upn_key)
        if not row:
            return
        changed = False
        for field in self._LOC_XMP_KEYS:
            value = (fields or {}).get(field) or ""
            if not value or field not in PICTURE_FIELDS:
                continue
            if field in protect and (row.get(field) or "").strip():
                continue
            if row.get(field) != value:
                row[field] = value
                changed = True
        if changed:
            self._csv_dirty_summary = self._csv_dirty_files = True
            if persist:
                self.flush_csv()

    # ── helpers shared with items ─────────────────────────────────────────
    def _files(self, upn_key: str) -> list[str]:
        files = self.fpr.upn.UniquePictureName_dict.get(upn_key, {}).get("Files", [])
        return files if isinstance(files, list) else []

    def rep_filename(self, upn_key: str) -> str:
        """First filename of the UPN present in the file dict (any works for
        fpr.* calls, which map filename→UPN)."""
        for fname in self._files(upn_key):
            if fname in self.fpr.fi.files_dict:
                return fname
        return upn_key

    def rep_full_path(self, upn_key: str) -> Path:
        """Full on-disk path of a representative file for this UPN — what the
        SpeciesInfoDialog needs (its scope options walk the parent folder)."""
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and frow.get("WindowsFileName"):
                return Path(frow["WindowsFileName"])
        return Path(self.rep_filename(upn_key))

    def rep_file_row(self, upn_key: str) -> dict:
        """Representative non-XMP file row for EXIF."""
        fallback = {}
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if frow.get("WindowsExtension", "").lower() != "xmp":
                return frow
            fallback = frow
        return fallback

    def jpg_path(self, upn_key: str) -> Path | None:
        from engine.picture_files import best_jpg
        there = [p for p in (Path((self.fpr.fi.files_dict.get(f) or {}).get("WindowsFileName") or "")
                             for f in self._files(upn_key)) if p.suffix.lower() in JPEG and p.exists()]
        best = best_jpg(there)            # the one the website shows, not the first listed
        return Path(best) if best else None

    def photolab_path(self, upn_key: str) -> Path | None:
        return self.raw_path(upn_key) or self._heic_path(upn_key)

    def _heic_path(self, upn_key: str) -> Path | None:
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and frow.get("WindowsExtension", "").lower() in ("heic", "heif"):
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        return None

    def jpg_delete_block(self, key: str) -> str:
        return "This day is frozen: Reset the trip to change it." if self.read_only else ""

    def forget_jpg(self, key: str, names, best) -> None:
        row = self.fpr.upn.UniquePictureName_dict.get(key)
        if row is None:
            return
        from engine.picture_files import drop_jpgs
        drop_jpgs(row, self.fpr.fi.files_dict, names, best)
        self._extra_jpgs.pop(key, None)
        self._scan_extra_jpgs()
        self._jpg_stale.pop(key, None)
        self._img_sigs[key] = self._img_sig(key)
        self._drop_thumb_caches(key)
        self._csv_dirty_summary = self._csv_dirty_files = True
        self.flush_csv()

    def jpg_names(self, upn_key: str) -> set:
        """Basenames of every JPG/JPEG this UPN carries (a _DxO.jpg render, a camera
        JPG). Used to test a picture against a blog's BestJPGs list when deciding
        whether a trip JPG may be blue/purple-deleted."""
        out = set()
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and frow.get("WindowsExtension", "").lower() in ("jpg", "jpeg"):
                name = Path(frow.get("WindowsFileName", "")).name
                if name:
                    out.add(name)
        return out

    def has_gps(self, upn_key: str) -> bool:
        if upn_key in getattr(self, "_pasted_gps", ()):   # GPS just pasted into the XMP
            return True
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and (frow.get("Composite:GPSPosition") or frow.get("EXIF:GPSLatitude")):
                return True
        return False

    def note_gps_written(self, upn_key: str, lat=None, lon=None) -> None:
        """A paste-GPS wrote GPS into this UPN's XMP — remember it so the
        missing-GPS badge clears without a rescan. Kept in a side set rather than
        poked into the pipeline's in-memory file rows (which feed Write Summary).

        (lat, lon), when given, also go into a small override dict so the info
        panel's EXIF/GPS text (PreviewItem.exif, sourced from those same
        in-memory rows) shows the new coordinate immediately too — otherwise it
        stays blank for the rest of the session even though has_gps() already
        knows better. Mirrors SidecarCollection's _gps_by_stem.

        Anything WE wrote is by definition human-placed, so it also becomes movable
        immediately — without this a picture you just placed would be frozen until
        the next master re-read populated its GPSProcessingMethod column."""
        if not hasattr(self, "_pasted_gps"):
            self._pasted_gps = set()
        self._pasted_gps.add(upn_key)
        if lat is not None and lon is not None:
            if not hasattr(self, "_gps_override"):
                self._gps_override = {}
            self._gps_override[upn_key] = (float(lat), float(lon))

    def date_targets(self, upn_key: str):
        """This UPN's JPG/HEIC/PNG files on disk — where Set date/time… writes a
        capture date. Never a RAW (always dated, never written) or a sidecar
        (Read & Summarize takes the date from the picture file). Nothing for a
        read-only collection (an Album over the master's files)."""
        if self.read_only:
            return []
        ok = {e.lstrip(".") for e in (JPEG | HEIC | {".png"})}
        out = []
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname) or {}
            wf = frow.get("WindowsFileName", "")
            if frow.get("WindowsExtension", "").lower() in ok and wf and Path(wf).exists():
                out.append(wf)
        return out

    def date_is_by_hand(self, upn_key: str) -> bool:
        """The capture date carries the MANUAL mark (Set date/time…). The mark
        lives only in the files, so the day's JPG/HEIC/PNG files are read ONCE,
        in one exiftool call, the first time this is asked; dates set in this
        session are added by note_date_written."""
        if getattr(self, "_dates_by_hand", None) is None:
            self._dates_by_hand = set()
            try:
                from engine.capture_date_write import read_capture_info, _norm
                files_by_key = {k: self.date_targets(k) for k in self.all_keys()}
                info = read_capture_info([f for fs in files_by_key.values() for f in fs])
                for k, fs in files_by_key.items():
                    if any(info.get(_norm(f), (None, False))[1] for f in fs):
                        self._dates_by_hand.add(k)
            except Exception as e:
                logger.debug(f"reading hand-set dates skipped: {e}")
        return upn_key in self._dates_by_hand

    def note_date_written(self, upn_key: str, stamp: str) -> None:
        """Patch the in-memory rows with the date just written, so the card, the
        shooting-order sort and item.date see it now; the day's CSVs follow at
        the Read & Summarize the viewer offers on close."""
        self.date_is_by_hand(upn_key)          # load the set first, then add
        self._dates_by_hand.add(upn_key)
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow is not None:
                frow["EXIF:DateTimeOriginal"] = stamp
        row = self.fpr.upn.UniquePictureName_dict.get(upn_key)
        if row is not None:
            row["DateTimeOriginal"] = stamp

    # File-row keys that carry a coordinate or its provenance (see has_gps,
    # gps_cached, gps_is_derived) — blanked by note_gps_removed.
    _GPS_ROW_KEYS = ("Composite:GPSPosition", "EXIF:GPSLatitude", "EXIF:GPSLongitude",
                     "EXIF:GPSProcessingMethod", "XMP:GPSLatitude", "XMP:GPSLongitude")

    def note_gps_removed(self, upn_key: str) -> None:
        """"Remove GPS + place" just cleared this UPN's hand-placed coordinate and
        place name from its XMP — the undo of note_gps_written +
        note_location_written. Blank the same in-memory rows those read, so the
        badge, the map, the info panel and the location line agree with the file
        at once; the day CSVs are saved like a location write (trips only)."""
        getattr(self, "_pasted_gps", set()).discard(upn_key)
        getattr(self, "_gps_override", {}).pop(upn_key, None)
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            for k in self._GPS_ROW_KEYS + tuple(self._LOC_XMP_KEYS.values()):
                if frow.get(k):
                    frow[k] = ""
        if self.read_only:
            return
        from engine.csv_columns import PICTURE_FIELDS
        row = self.fpr.upn.UniquePictureName_dict.get(upn_key)
        if not row:
            return
        cols = ("GPSPosition", "GPSProcessingMethod", "GPSAltitude") + tuple(self._LOC_XMP_KEYS)
        changed = False
        for col in cols:
            if col in PICTURE_FIELDS and row.get(col):
                row[col] = ""
                changed = True
        self._csv_dirty_files = True
        if changed:
            self._csv_dirty_summary = True
        self.flush_csv()

    def gps_is_derived(self, upn_key: str) -> bool:
        """True when this picture's coordinate was placed by a HUMAN — dragged onto
        the map, copied from a neighbour, or looked up from a place name — rather
        than recorded by the camera.

        This is the one thing that grants permission to MOVE a picture: a camera's
        fix is evidence and we do not overwrite it, but a coordinate we derived is a
        guess and refining it is the whole point. Provenance is read from
        GPSProcessingMethod, never inferred from how precise the number looks —
        1.9% of the master's genuine fixes already print as whole arcseconds.
        """
        from gui.geolocate import GPS_MANUAL
        if upn_key in getattr(self, "_pasted_gps", ()):   # we wrote it this session
            return True
        row = self.fpr.upn.UniquePictureName_dict.get(upn_key) or {}
        if (row.get("GPSProcessingMethod") or "").strip().upper() == GPS_MANUAL:
            return True
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname) or {}
            if (frow.get("EXIF:GPSProcessingMethod") or "").strip().upper() == GPS_MANUAL:
                return True
        return False

    # ── external-edit refresh (PhotoLab / Lightroom colour + rating) ──────────
    def _xmp_for(self, upn_key: str):
        """The .xmp sidecar carrying this picture's colour/rating, or None."""
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and frow.get("WindowsExtension", "").lower() == "xmp":
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        p = self.rep_full_path(upn_key)
        if p:
            for xmp in (Path(p).with_suffix(".xmp"), Path(p).with_suffix(".XMP")):
                if xmp.exists():
                    return xmp
        return None

    def _label_file_for(self, upn_key: str):
        """The file that holds this picture's colour/rating: the HEIC/PNG itself
        for a HEIC/PNG-only picture (that is where _write_into_heic puts them),
        else its .xmp. Reading the .xmp beside a HEIC found no label and logged
        a "refresh KEEPS" warning on every pass."""
        if self._heic_only_upn(upn_key):
            for fname in self._files(upn_key):
                frow = self.fpr.fi.files_dict.get(fname) or {}
                if "." + frow.get("WindowsExtension", "").lower() in SELF_DESCRIBING:
                    p = Path(frow.get("WindowsFileName", ""))
                    if p.exists():
                        return p
        return self._xmp_for(upn_key)

    def _baseline_xmp_mtimes(self):
        import os
        for key in self.all_keys():
            xmp = self._label_file_for(key)
            if xmp:
                try:
                    self._xmp_mtimes[str(xmp)] = os.stat(xmp).st_mtime_ns
                except OSError:
                    pass

    def _img_sig(self, upn_key: str):
        """Signature of what the displayed image depends on — the source (a render
        switches it RAW→JPG) + its mtime + the .dop mtime (crop). A change means
        re-decode, vs a colour/rating text edit."""
        import os
        src = self._display_source(upn_key)
        raw = self._raw_path(upn_key)
        dop = Path(str(raw) + ".dop") if raw else None

        def _mt(p):
            try:
                return os.stat(p).st_mtime_ns
            except OSError:
                return None
        return (str(src) if src else None, _mt(src) if src else None,
                _mt(dop) if dop else None)

    def _pic_folder_set(self) -> set:
        if getattr(self, "_pic_folders", None) is None:
            folders = set()
            for key in self.all_keys():
                p = self.rep_full_path(key)
                if p:
                    folders.add(Path(p).parent)
            self._pic_folders = folders
        return self._pic_folders

    def _scan_extra_jpgs(self) -> set:
        """Find *.jpg renders (DxO _DxO.jpg, LR/v5 exports) in the picture folders
        that aren't already in a UPN's pipeline file list — created after Read &
        Summarize — so the card's file-type note can show JPG. Side-channel only:
        does NOT touch the fpr file rows (pipeline data). Returns the keys that
        gained a render."""
        from engine.handling import deriveUniquePictureName
        gained = set()
        for folder in self._pic_folder_set():
            try:
                entries = list(folder.iterdir())
            except OSError:
                continue
            for p in entries:
                if p.suffix.lower() not in (".jpg", ".jpeg") or p.name.lower().endswith("-small.jpg"):
                    continue
                key = deriveUniquePictureName(p.name)
                if key not in self.fpr.upn.UniquePictureName_dict:
                    continue
                have = self._extra_jpgs.get(key)
                if (have is not None and have.exists()
                        and better_jpg(have, p) is have):
                    continue
                files = self.fpr.upn.UniquePictureName_dict.get(key, {}).get("Files", []) or []
                if any(str(f).lower() == p.name.lower() for f in files):
                    continue   # the render is already a tracked file → note shows it
                self._extra_jpgs[key] = p
                gained.add(key)
        return gained

    def sidecar_paths(self) -> list:
        out = []
        for key in self.all_keys():
            xmp = self._label_file_for(key)
            if xmp:
                out.append(str(xmp))
            raw = self._raw_path(key)
            if raw:
                dop = Path(str(raw) + ".dop")   # watch the crop recipe too
                if dop.exists():
                    out.append(str(dop))
        return out

    # ── deferred day-CSV writes (colour/rating burst while culling) ───────────
    def flush_csv(self) -> None:
        """Persist the day CSVs if a colour/rating edit left them dirty. Cheap
        no-op otherwise. Called on the host debounce, on focus-out, on close,
        and at the top of refresh()."""
        if not (self._csv_dirty_summary or self._csv_dirty_files):
            return
        try:
            if self._csv_dirty_summary:
                self.fpr.upn.write_project_summary()
            if self._csv_dirty_files:
                self.fpr.fi.write_project_files()
            self._csv_dirty_summary = self._csv_dirty_files = False
        except Exception as e:
            logger.error(f"Preview: failed to persist day CSV(s): {e}")

    def has_pending_csv(self) -> bool:
        return bool(self._csv_dirty_summary or self._csv_dirty_files)

    def consume_self_write_echo(self) -> bool:
        """True when a watch-driven refresh is just the echo of a colour/rating
        write we made in the last ~2 s — the caller may then skip the disk
        re-read (the in-memory rows are already current). Clears the marker, so
        a genuine external edit arriving afterwards still gets a real refresh."""
        import time as _time
        if self._self_write_ts and (_time.monotonic() - self._self_write_ts) < 2.0:
            self._self_write_ts = 0.0
            return True
        return False

    def refresh(self) -> set:
        """Re-read XMP:Label / XMP:Rating that an external tool (PhotoLab,
        Lightroom) wrote, and update the in-memory fpr rows so the open viewer
        reflects them. Only sidecars whose mtime changed since the baseline are
        re-read via exiftool. Returns the changed UPN keys; persists the summary
        CSV so the change survives close + reaches downstream steps."""
        import os
        self.flush_csv()   # land any debounced edits before we re-read/re-persist
        self._image_changed = set()
        changed = set()
        to_read = []
        for key in self.all_keys():
            xmp = self._label_file_for(key)
            if not xmp:
                continue
            try:
                mt = os.stat(xmp).st_mtime_ns
            except OSError:
                continue
            if self._xmp_mtimes.get(str(xmp)) != mt:
                to_read.append((key, xmp, mt))
        by_src = {}
        if to_read:
            try:
                # Through an argfile, never the command line: "only sidecars whose
                # mtime changed" is normally a handful, but it is a whole day the
                # first time a folder is seen — 678 sidecars created at once
                # overflowed Windows' ~32 KB command line and this refresh died
                # with WinError 206, silently and on every pass (2026-09-22).
                from engine.exif_writer import run_exiftool_files
                out = run_exiftool_files(
                    ["-j", "-q", "-XMP:Label", "-XMP:Rating"],
                    [str(xmp) for _k, xmp, _mt in to_read], timeout=60).stdout
                rows = json.loads(out) if out.strip() else []
                by_src = {os.path.normcase(os.path.normpath(r.get("SourceFile", ""))): r for r in rows}
            except Exception as e:
                logger.warning(f"External-edit refresh: exiftool failed: {e}")
                to_read = []
        if to_read:
            logger.debug(f"[colour] refresh re-reading {len(to_read)} sidecar(s) "
                        f"whose mtime changed")
        for key, xmp, mt in to_read:
            self._xmp_mtimes[str(xmp)] = mt
            r = by_src.get(os.path.normcase(os.path.normpath(str(xmp))))
            upn_row = self.fpr.upn.UniquePictureName_dict.get(key)
            if r is None or upn_row is None:
                continue
            diff = False
            new_label = str(r.get("Label", "") or "")
            was_label = str(upn_row.get("Label", "") or "")
            if was_label and not new_label:
                # GUARDRAIL (2026-09-29): an ABSENT label never clears a colour we
                # hold — the same rule the rating below has always had. An absent
                # tag is what a flattened sidecar looks like (PhotoLab writing its
                # database over our .xmp, 2026-09-25), and taking it as "the user
                # removed the colour" is what carried that loss into the CSV.
                # Keep the colour, say so; svr_label_audit.py lists the drift.
                # Clearing a colour in SV goes through apply(), not here.
                # Nothing is lost, so info, not a highlighted warning — and once
                # per picture: three viewers refreshing printed it 3× (2026-10-25).
                if (key, was_label) not in _KEEPS_LOGGED:
                    _KEEPS_LOGGED.add((key, was_label))
                    logger.info(
                        f"Colour kept: {Path(str(xmp)).name} lost its colour "
                        f"{was_label!r} outside SpeciesViewer (probably PhotoLab); "
                        f"SpeciesViewer keeps {was_label!r}.")
                logger.debug(f"[colour] refresh KEEPS {key} memory={was_label!r} "
                             f"raw_disk={_label_on_disk(xmp)!r}")
            elif new_label != was_label:
                logger.debug(
                    f"[colour] refresh updates      {key:34} "
                    f"memory={was_label!r} -> disk={new_label!r}")
                upn_row["Label"] = new_label
                diff = True
            new_rating = r.get("Rating", None)
            if new_rating not in (None, "") and str(new_rating) != str(upn_row.get("Rating", "") or ""):
                upn_row["Rating"] = str(new_rating)
                diff = True
            if diff:
                # The Rate is computed from the FILE rows, so carry the new values
                # there and recompute it — as apply() does. Without this a colour
                # set in another window (Trip Species Viewer, Editor, PhotoLab)
                # reached this window's Label but left its Rate stale, and the next
                # CSV flush wrote the stale Rate over the other window's correct
                # one: a whole culled species sorted as Rate 23 (2026-09-09).
                xkey = os.path.normcase(os.path.normpath(str(xmp)))
                for fname in self._files(key):
                    frow = self.fpr.fi.files_dict.get(fname)
                    if frow and os.path.normcase(os.path.normpath(
                            frow.get("WindowsFileName", ""))) == xkey:
                        frow["XMP:Label"] = upn_row.get("Label", "")
                        if new_rating not in (None, ""):
                            frow["XMP:Rating"] = str(new_rating)
                upn_row["Rate"] = str(_compute_rate(upn_row, self.fpr.fi.files_dict))
                changed.add(key)
        if changed:
            try:
                self.fpr.fi.write_project_files()
                self.fpr.upn.write_project_summary()
            except Exception as e:
                logger.warning(f"External-edit refresh: could not persist summary: {e}")
            logger.debug(f"External-edit refresh: {len(changed)} picture(s) updated from disk (colour/rating).")
        # A render may have appeared since the last scan — fold it in so the
        # file-type note gains JPG (no exiftool, just a folder listing).
        changed |= self._scan_extra_jpgs()
        # Image-change detection (new render switches the source, a re-crop bumps
        # the .dop) → the host re-decodes only those; a colour edit isn't here.
        new_sigs = {k: self._img_sig(k) for k in self.all_keys()}
        self._image_changed = {k for k in new_sigs if new_sigs[k] != self._img_sigs.get(k)}
        self._img_sigs = new_sigs
        for k in self._image_changed:
            self._drop_thumb_caches(k)
        changed |= self._image_changed
        return changed

    def reload(self, fpr) -> set:
        """Take over a day that has just been read again (Read & Summarize), in
        place: the Editor, the map and AI… hold this same object and follow.
        Returns the keys whose IMAGE is another one than before."""
        self.fpr = fpr
        self._csv_dirty_summary = self._csv_dirty_files = False   # the old rows are gone
        self._gps_override = {}
        self._pic_folders = None
        self._jpg_stale.clear()
        self._extra_jpgs = {}
        self._xmp_mtimes = {}
        self.rebuild()
        self._baseline_xmp_mtimes()
        self._scan_extra_jpgs()
        before, self._img_sigs = self._img_sigs, {k: self._img_sig(k) for k in self.all_keys()}
        self._image_changed = {k for k, sig in self._img_sigs.items()
                               if k in before and before[k] != sig}
        for k in self._image_changed:
            self._drop_thumb_caches(k)
        return self._image_changed

    def _drop_thumb_caches(self, key):
        """Forget every cached thumbnail (RAM + on-disk) for one picture — its
        image changed (re-crop / new render / Create JPG)."""
        self._thumb_cache.invalidate(key)
        self._jpg_stale.pop(key, None)
        from gui.thumb_cache import drop_disk_thumbs
        seen = set()
        for p in (self._display_source(key), self._raw_path(key)):
            if p is not None and p.stem not in seen:
                seen.add(p.stem)
                drop_disk_thumbs(preview_cache_dir_for(p.parent), p.stem)

    def has_disk_file(self, upn_key: str) -> bool:
        """True if at least one of the UPN's real files (not a stray .dop) is
        actually ON DISK. This is about EXISTENCE, not permission: a read-only
        collection's pictures are still present. A UPN that fails this is a ghost
        — an index row whose files were deleted, moved, or never copied here."""
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if frow.get("WindowsExtension", "").lower() == "dop":
                continue
            if Path(frow.get("WindowsFileName", "")).exists():
                return True
        return False

    def has_writable_sidecar(self, upn_key: str) -> bool:
        """True if rating/colour can be persisted for this picture — either an
        existing XMP/JPG to write, the HEIC/PNG itself, or a RAW we can make an
        .xmp for (engine.sidecarlib.sidecars_for_marks).
        Only false for the degenerate case of a UPN with no on-disk image file
        (e.g. a stray .dop), so the card greys nothing in practice — and for a
        read-only collection, which may look but not touch."""
        return not self.read_only and self.has_disk_file(upn_key)

    def _source_file(self, upn_key: str) -> Path | None:
        """Best display source: the BestJPG render (the DxO `_DxO.jpg` crop) >
        any JPG > RAW > a self-describing picture (HEIC/HEIF/PNG) > video. Honours the pipeline's already-computed
        BestJPG so the card shows the processed crop, not the untouched original
        that merely happens to come first in the Files list. Video is last: a
        UPN with any still at all shows the still, and a frame grab only stands
        in for a picture that is otherwise blank."""
        best_name = (self.fpr.upn.UniquePictureName_dict
                     .get(upn_key, {}).get("BestJPG") or "").strip().lower()
        best = jpg = raw = heic = video = None
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            ext = frow.get("WindowsExtension", "").lower()
            p = Path(frow.get("WindowsFileName", ""))
            if not p.exists():
                continue
            if ext in ("jpg", "jpeg"):
                if jpg is None:
                    jpg = p
                if best_name and p.name.lower() == best_name:
                    best = p
            elif ("." + ext) in _RAW_EXTS and raw is None:
                raw = p
            elif ("." + ext) in SELF_DESCRIBING and heic is None:
                # Was `ext == "heic"`, a literal that left a .heif or a .png with
                # no display source at all — _source_file returned None and the
                # card read "(no image)" however loadable the file was. A PNG is
                # as displayable as a JPG (Qt decodes it natively); it is only
                # unsuitable as a WEBSITE picture, which is a different question
                # decided elsewhere.
                heic = p
            elif ("." + ext) in _VIDEO_EXTS and video is None:
                video = p
        return best or jpg or raw or heic or video

    def _raw_path(self, upn_key: str) -> Path | None:
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if frow and ("." + frow.get("WindowsExtension", "").lower()) in _RAW_EXTS:
                p = Path(frow.get("WindowsFileName", ""))
                if p.exists():
                    return p
        return None

    def _crop_source(self, upn_key: str) -> Path | None:
        """The image the crop tool draws on: the RAW if there is one, else the
        original camera JPG — the LARGEST tracked JPG that is not itself a DxO/LR
        render (`_DxO`/`-small`). Lets a phone JPG be cropped too: the recipe
        lands in <jpg>.dop + <jpg-stem>.xmp, exactly what PhotoLab/Lightroom read.
        The render (_DxO.jpg) is skipped so we never crop an already-cropped file.
        A HEIC has no RAW/recipe pipeline but is croppable by baking the rectangle
        into a JPG (set_crop does that) — so it is a valid crop source, preferred
        over any sibling <stem>.jpg, which IS that previous bake (cropping it again
        would crop an already-cropped image)."""
        raw = self.raw_path(upn_key)
        if raw is not None:
            return raw
        heic = self._heic_path(upn_key)
        if heic is not None:
            return heic
        best = None
        best_area = -1
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if frow.get("WindowsExtension", "").lower() not in ("jpg", "jpeg"):
                continue
            name = (frow.get("File:FileName", "")
                    or Path(frow.get("WindowsFileName", "")).name).lower()
            if "dxo" in name or "-small" in name:
                continue   # a render/derivative, not the original to re-crop
            p = Path(frow.get("WindowsFileName", ""))
            if not p.exists():
                continue
            try:
                width, height = map(int, re.split(r"[x ]", frow.get("ImageSize", "")))
                area = width * height
            except (ValueError, TypeError):
                area = 0
            if area > best_area:
                best_area = area
                best = p
        return best

    def _display_source(self, upn_key: str) -> Path | None:
        """Best display source. A render found on disk (DxO _DxO.jpg — already
        cropped + processed) wins, so the viewer matches what PhotoLab shows;
        else the tracked JPG > RAW > HEIC. With both a found and a tracked JPG,
        better_jpg chooses.

        Except a HEIC/PNG that records a crop: it is shown WITH that crop, even
        when an older <stem>.jpg sits beside it — what you see is the active crop,
        which is what Make JPG will write."""
        if self.raw_path(upn_key) is None:
            own = self._self_describing_source(upn_key)
            if own is not None and crop_for(own) is not None:
                return own
        src = self._source_file(upn_key)
        extra = self._extra_jpgs.get(upn_key)
        if extra and extra.exists():
            # Next to a JPG that was already read, the website's rule decides: the
            # card must not show another JPG than the website will.
            tracked = src if src is not None and src.suffix.lower() in JPEG else None
            return better_jpg(tracked, extra)
        return src

    def display_path(self, upn_key: str) -> Path | None:
        """Synchronous loadable path (JPG direct, or a cached preview for
        RAW/HEIC, extracting/decoding if needed). Used by the large view."""
        src = self._display_source(upn_key)
        if src is None:
            return None
        return cached_jpg_for(src, preview_cache_dir_for(src.parent))

    def request_image(self, upn_key: str, target_w, on_ready: PixmapCallback) -> None:
        src = self._display_source(upn_key)
        # Crop the preview to the PhotoLab/LR crop so the composition matches the
        # edit. Applies to a RAW preview OR an ORIGINAL camera JPG (reads its crop
        # from <source>.dop — what our crop tool wrote). A render (_DxO/-small) is
        # normally shown as-is (already cropped) — unless its pixels show the full
        # frame, not the crop (exported before the crop reached PhotoLab): then the
        # RAW/original + crop is shown instead and the JPG is flagged out of date.
        crop = None
        is_render = False
        if src:
            ext = src.suffix.lower()
            is_render = "dxo" in src.name.lower() or "-small" in src.name.lower()
            if is_render:
                pass                   # decided in produce(): it decodes pixels
            elif ext in _RAW_EXTS:
                crop = crop_for(src, self._xmp_for(upn_key))
            elif ext in (".jpg", ".jpeg"):
                # Only a JPG that IS the crop source (a phone JPG, no RAW) carries
                # its own crop. A <stem>.jpg beside a RAW (Make JPG, camera JPEG)
                # would read the RAW's <stem>.xmp here and crop a Make JPG a
                # second time (2026-10-30, Madagascar na300015) — so it is judged
                # like a render: shown as-is unless its pixels are the full frame.
                if self._crop_source(upn_key) == src:
                    crop = crop_for(src)   # <jpg>.dop, written by suggest_crop
                else:
                    is_render = True
            elif ext in SELF_DESCRIBING:
                crop = crop_for(src)   # the crop inside the HEIC/PNG itself
        disk_dir = preview_cache_dir_for(src.parent) if src is not None else None
        from gui.thumb_cache import cached_thumb_request, stem_for_crop, stem_for_jpg
        # The crop is in the thumbnail's name for a render too: whether it still
        # shows the crop was judged for THIS crop (PhotoLab may change it later).
        base = self._crop_source(upn_key) if is_render else None   # RAW / original JPG
        base_crop = crop_for(base, self._xmp_for(upn_key)) if base else None
        stem = stem_for_crop(src.stem, crop or base_crop) if src is not None else None
        if src is not None and src.suffix.lower() in JPEG:
            stem = stem_for_jpg(stem)
        # A disk-cached thumb skips produce(), so the verdict for a stale render
        # is kept as a marker beside it (drop_disk_thumbs removes both together
        # on a re-export or re-crop).
        marker = disk_dir / f"{stem}@stale.jpg" if is_render and disk_dir else None
        if marker is not None and upn_key not in self._jpg_stale and marker.exists():
            self._jpg_stale[upn_key] = True

        def produce():
            show, show_crop = src, crop
            if is_render:
                stale = False
                if base_crop:
                    base_pv = cached_jpg_for(base, preview_cache_dir_for(base.parent))
                    stale = bool(base_pv and base_pv.exists()
                                 and jpg_ignores_crop(src, base_pv, base_crop))
                self._jpg_stale[upn_key] = stale
                if stale:
                    show, show_crop = base, base_crop
                try:
                    if stale:
                        marker.parent.mkdir(parents=True, exist_ok=True)
                        marker.touch()
                    elif marker.exists():
                        marker.unlink()
                except OSError:
                    pass
            if show is None:
                return None
            p = cached_jpg_for(show, preview_cache_dir_for(show.parent))
            if p and p.exists():
                img = load_upright(p)
                if img.isNull():
                    return None
                return apply_crop(img, show_crop) if show_crop else img
            return None
        sig = self._img_sigs.get(upn_key)   # source + mtimes; changes on re-crop / new render
        cached_thumb_request(self._thumb_cache, self._loader, upn_key,
                             target_w, sig, produce, on_ready,
                             disk_dir=disk_dir, stem=stem)

    def jpg_out_of_date(self, upn_key: str) -> bool:
        """True when this picture's render shows the full frame, not its crop —
        known once request_image has loaded it (or from its disk marker)."""
        return self._jpg_stale.get(upn_key, False)

    def crop_present(self, upn_key: str) -> bool:
        """True if this picture carries a crop, for the card's "#" marker. Checks
        the croppable BASE (RAW / original JPG), not the display source, so a
        picture whose render exists still shows it. One small .dop/.xmp read per
        call, then a free size-cue fallback: a baked DxO/LR render keeps no
        readable rectangle, so a JPG much smaller than its RAW is taken as a crop
        (jpg_is_crop_by_size) — the same rule the trip/master viewers use."""
        if self.crop_rect(upn_key) is not None:
            return True
        row = self.fpr.upn.UniquePictureName_dict.get(upn_key, {})
        return jpg_is_crop_by_size(row.get("ImageSize", ""), row.get("JPGSize", ""))

    def crop_rect(self, upn_key: str):
        """The crop rectangle {left,top,width,height} (0-1) from the croppable
        BASE's .dop/.xmp, or None. crop_present's readable half — the large
        viewer prints the cropped pixel size from it."""
        base = self._crop_source(upn_key)
        return crop_for(base, self._xmp_for(upn_key)) if base is not None else None

    def request_raw_uncropped(self, upn_key: str, on_ready: PixmapCallback) -> None:
        """The full uncropped frame — the canvas the crop tool draws on (bypasses
        _display_source, which would prefer an already-cropped render). RAW when
        present, else the original camera JPG (so phone JPGs are croppable too)."""
        raw = self._crop_source(upn_key)
        if raw is None:
            on_ready(None)
            return

        def produce():
            p = cached_jpg_for(raw, preview_cache_dir_for(raw.parent))
            if p and p.exists():
                img = load_upright(p)
                return img if not img.isNull() else None
            return None
        self._loader.request(produce, on_ready, target_w=None)

    def set_crop(self, upn_key: str, crop: dict):
        """Write a suggested crop to the UPN's source sidecars (.dop + .xmp),
        creating one if missing. Uses the RAW when present, else the original
        camera JPG (writing <jpg>.dop, exactly what PhotoLab reads). Refreshes the
        image signature so refresh() doesn't re-report our own write. Returns the
        sidecarlib result, or None."""
        if self.read_only:
            logger.warning(f"set_crop refused for {upn_key}: collection is read-only.")
            return None
        raw = self._crop_source(upn_key)
        if not raw:
            return None
        if raw.suffix.lower() in SELF_DESCRIBING:
            # A HEIC/PNG keeps its crop in its OWN XMP — where Lightroom reads it
            # too — like a RAW keeps it in a sidecar. Make JPG bakes from it; no JPG
            # is written here (that used to be the crop's only trace, so Make JPG
            # could not find it again and offered the full frame).
            from engine.sidecarlib import write_xmp_edits
            ok = write_xmp_edits(str(raw), crop=crop)
            self._img_sigs[upn_key] = self._img_sig(upn_key)
            self._drop_thumb_caches(upn_key)
            res = {"xmp": ok, "in_file": True}
            from gui.picture_provider import verify_crop_written
            verify_crop_written(raw, crop, res, who="PreviewCollection")
            return res
        from engine.sidecarlib import suggest_crop
        res = suggest_crop(str(raw), crop)
        self._img_sigs[upn_key] = self._img_sig(upn_key)
        self._drop_thumb_caches(upn_key)   # a crop can land in the .xmp, which the sig doesn't see
        from gui.picture_provider import verify_crop_written
        verify_crop_written(raw, crop, res, who="PreviewCollection")
        return res

    def _exposure_for(self, upn_key: str):
        """Current suggested exposure (EV) for the UPN's croppable base (RAW or
        original camera JPG), from its .dop (preferred) or .xmp. Mirrors the
        crop reader exactly — no cache here (crop_for/exposure_for are cheap
        sidecar reads, and this collection has no per-stem crop cache either;
        _crop_for-style caching lives in sidecar_provider, the other engine)."""
        base = self._crop_source(upn_key)
        if base is None:
            return None
        return exposure_for(base, self._xmp_for(upn_key))

    def set_exposure(self, upn_key: str, exposure: float):
        """Write a suggested exposure (EV) to the UPN's source sidecars (.dop +
        .xmp), creating the .xmp if missing — the exposure mirror of set_crop.
        Returns the sidecarlib result, or None."""
        if self.read_only:
            logger.warning(f"set_exposure refused for {upn_key}: collection is read-only.")
            return None
        raw = self._crop_source(upn_key)
        if not raw:
            return None
        if raw.suffix.lower() in (".heic", ".heif"):
            logger.info(f"set_exposure: no develop step for a HEIC-only picture ({upn_key}).")
            return None
        from engine.sidecarlib import suggest_exposure
        return suggest_exposure(str(raw), exposure)

    def create_blog_jpg(self, upn_key: str, overwrite: bool = False,
                        new_name: bool = False) -> dict:
        """Bake a website-ready JPG beside the RAW from the camera's embedded
        preview + the sidecar crop (NO scaling) — a quick trip-blog picture
        without the full DxO render. `<stem>.jpg` folds onto the UPN
        (deriveUniquePictureName), so it becomes the picture's usable image on
        the next Read & Summarize.

        Returns {'status': 'created'|'exists'|'skipped'|'no_raw'|'failed', ...}.
        Skips a picture that already has a tracked JPG (a camera JPEG or a DxO
        render) so nothing is clobbered. For a HEIC/PNG the JPG is always the
        picture WITH its active crop (read from the HEIC itself); when its
        <stem>.jpg already exists the answer is 'exists' and the caller asks:
        overwrite=True replaces it, new_name=True writes <stem>-HEIC-2.jpg (-3, …),
        a name that still folds onto the same picture."""
        # A HEIC or PNG is just as valid a source as a RAW — it simply has no
        # embedded preview, which the shared bake handles by opening it directly.
        # Without this fallback Create JPG reported "no_raw" for every phone
        # picture, i.e. refused the one case that most wants a website JPG.
        raw = self.raw_path(upn_key) or self._self_describing_source(upn_key)
        if raw is None:
            # Its only file IS a JPG: nothing to bake, and saying "no RAW"
            # about it was true and useless. Never an in-place resize — a derived
            # file must not overwrite its source, and <stem>.jpg IS the source here
            # (Windows ignores the case difference).
            j = self.jpg_path(upn_key)
            if j is not None:
                return {"status": "already_jpg", "jpg": str(j)}
            return {"status": "no_raw"}
        out = raw.with_suffix(".jpg")   # <stem>.jpg folds onto the same UPN
        # Ours to replace (after asking): the HEIC/PNG's crop JPG, or a JPG an
        # earlier Make JPG baked from this RAW (gui.preview_extract.is_our_bake).
        from gui.preview_extract import is_our_bake
        own = out.exists() and (raw.suffix.lower() in SELF_DESCRIBING
                                or is_our_bake(out))
        tracked = self.jpg_path(upn_key)
        if tracked is not None and not (own and _same_path(tracked, out)):
            # Another JPG (camera JPEG, DxO render): never clobbered.
            return {"status": "skipped", "jpg": str(tracked)}
        if own and new_name:
            out = next_free_jpg(raw)
        elif own and not overwrite:
            # Never replace a JPG silently — the caller asks Replace / New name.
            return {"status": "exists", "jpg": str(out)}
        from gui.preview_extract import bake_blog_jpg
        crop = crop_for(raw, self._xmp_for(upn_key))   # same reader request_image uses
        try:
            baked_size = bake_blog_jpg(raw, out, crop)
        except Exception as e:
            logger.warning(f"Create JPG failed for {raw.name}: {e}")
            return {"status": "failed", "reason": str(e)}
        # Reflect it at once: show the new JPG as this
        # UPN's display source and bump the signature so the card re-decodes.
        self._extra_jpgs[upn_key] = out
        if getattr(self, "_pic_folders", None) is not None:
            self._pic_folders.add(out.parent)
        self._img_sigs[upn_key] = self._img_sig(upn_key)
        self._drop_thumb_caches(upn_key)   # a crop can land in the .xmp, which the sig doesn't see
        logger.info(f"Blog JPG created → {out.name} "
                    f"({baked_size[0]}×{baked_size[1]}, "
                    f"{'cropped' if crop else 'full frame'}).")
        return {"status": "created", "jpg": str(out), "size": baked_size,
                "cropped": bool(crop)}

    def delete_keys(self, keys, trash_root: Path,
                    allow_jpg_keys: frozenset = frozenset(),
                    progress_cb=None) -> tuple[int, int]:
        """Move the given UPN keys to trash → (protected_count, deleted_count).

        A JPG-bearing key is skipped (default HARD INVARIANT: never trash a
        JPG-bearing picture) UNLESS it is in `allow_jpg_keys` — the deliberate
        trip-culling carve-out (a JPG not published in a blog may be culled). The
        default empty set keeps every caller strict. Both day CSVs are written once
        at the end. Shared by delete_by_color (colour cull) and the right-click
        Delete (arbitrary selection).

        `progress_cb(done, total)`, if given, is called after every key (moved,
        skipped, or protected) — a slow move (network drive, big batch) gets a
        wait dialog with a real cancel point. Returning False from it stops the
        loop early; work already moved stays moved (recoverable via .trash)."""
        import shutil
        if self.read_only:
            logger.warning("delete_keys refused: collection is read-only.")
            return 0, 0
        protected = 0
        deleted = 0
        srcs = []
        total = len(keys)
        for i, key in enumerate(keys):
            if key not in self.fpr.upn.UniquePictureName_dict:
                if progress_cb and progress_cb(i + 1, total) is False:
                    break
                continue
            if self.jpg_path(key) and key not in allow_jpg_keys:
                protected += 1
                if progress_cb and progress_cb(i + 1, total) is False:
                    break
                continue
            upn_dir = trash_root / key
            upn_dir.mkdir(parents=True, exist_ok=True)
            raw_src = None
            moved_here = []
            for fname in self._files(key):
                frow = self.fpr.fi.files_dict.get(fname)
                if not frow:
                    continue
                src = Path(frow.get("WindowsFileName", ""))
                if src.suffix.lower() in _RAW_EXTS:
                    raw_src = src
                if src.exists():
                    try:
                        shutil.move(str(src), str(upn_dir / src.name))
                        srcs.append(src)
                        moved_here.append(src)
                    except Exception as e:
                        logger.error(f"Trash move failed for {src.name}: {e}")
                self.fpr.fi.files_dict.pop(fname, None)
            sweep_dop(raw_src, upn_dir, moved_here)
            self.fpr.upn.UniquePictureName_dict.pop(key, None)
            deleted += 1
            if progress_cb and progress_cb(i + 1, total) is False:
                break
        from utils.preview_cache import drop_for_files
        drop_for_files(srcs)     # the RAWs are gone; their cached previews are junk
        if deleted:
            try:
                self.fpr.upn.write_project_summary()
                self.fpr.fi.write_project_files()
            except Exception as e:
                logger.error(f"delete_keys: CSV write failed: {e}")
        return protected, deleted

    def delete_by_color(self, color: str, trash_root: Path,
                        allow_jpg_keys: frozenset = frozenset(),
                        progress_cb=None) -> tuple[int, int, int]:
        """Move all UPNs with the given color label to trash.

        Returns (total_matching, protected_count, deleted_count). Same JPG carve-out
        and `progress_cb` as delete_keys (see it). Caller supplies
        trash_root = <trip_root>/.trash/<day>.
        """
        if self.read_only:
            logger.warning(f"delete_by_color refused ({color}): collection is read-only.")
            return 0, 0, 0
        wanted = color.lower()
        matching = [k for k in self.all_keys()
                    if (self.fpr.getColor(self.rep_filename(k)) or "").lower() == wanted]
        protected, deleted = self.delete_keys(matching, trash_root, allow_jpg_keys, progress_cb)
        return len(matching), protected, deleted

    def move_keys_to_day(self, keys, target_dir) -> tuple:
        """Move these pictures' files to another day folder of the trip
        (engine.day_move: no overwrite, all-or-nothing per picture) and drop them
        from this day's rows. Returns (moved_keys, {key: problem}). This day's
        CSVs are written once; the target day learns its new pictures from its
        own Read & Summarize."""
        from engine.day_move import move_picture
        if self.read_only:
            return [], {k: "this day is read-only" for k in keys}
        moved, problems, srcs = [], {}, []
        for key in keys:
            files = []
            for fname in self._files(key):
                wf = (self.fpr.fi.files_dict.get(fname) or {}).get("WindowsFileName", "")
                if wf:
                    files.append(wf)
            done, problem = move_picture(files, target_dir)
            if problem:
                problems[key] = problem
                continue
            srcs += files
            for fname in self._files(key):
                self.fpr.fi.files_dict.pop(fname, None)
            self.fpr.upn.UniquePictureName_dict.pop(key, None)
            moved.append(key)
        if moved:
            from utils.preview_cache import drop_for_files
            drop_for_files([Path(f) for f in srcs])
            try:
                self.fpr.upn.write_project_summary()
                self.fpr.fi.write_project_files()
            except Exception as e:
                logger.error(f"move to day: CSV write failed: {e}")
        return moved, problems

    def trash_upn(self, key: str, trash_dir) -> list | None:
        """Move ONE UPN's files to `trash_dir/<key>/` and drop it from the in-memory
        fpr — WITHOUT writing any CSV (the caller edits the correct per-day CSV;
        this collection's fpr may span many days, so its own writeback would go to
        the wrong file). HARD INVARIANT: never trash a JPG-bearing picture → returns
        None (protected). Returns the moved file names on success (possibly empty if
        the files were already gone). Used by the map's right-click Delete."""
        import shutil
        if self.read_only:
            logger.warning(f"trash_upn refused for {key}: collection is read-only.")
            return None
        if self.jpg_path(key):
            return None                      # protected — the JPG is the finished asset
        dest = Path(trash_dir) / key
        dest.mkdir(parents=True, exist_ok=True)
        moved, raw_src, srcs = [], None, []
        for fname in list(self._files(key)):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            src = Path(frow.get("WindowsFileName", ""))
            if src.suffix.lower() in _RAW_EXTS:
                raw_src = src
            if src.exists():
                try:
                    shutil.move(str(src), str(dest / src.name))
                    moved.append(src.name)
                    srcs.append(src)
                except Exception as e:
                    logger.error(f"trash_upn move failed for {src.name}: {e}")
            self.fpr.fi.files_dict.pop(fname, None)
        sweep_dop(raw_src, dest, srcs)
        self.fpr.upn.UniquePictureName_dict.pop(key, None)
        from utils.preview_cache import drop_for_files
        drop_for_files(srcs)     # the RAW is gone; its cached preview is now junk
        return moved

    # ── write-back (rating / colour) with Rate recompute ──────────────────
    def apply(self, upn_key: str, *, new_stars: int | None = None,
              new_color: str | None = None) -> int | None:
        """Persist rating / colour for one picture, recompute Rate, and write
        both day CSVs. ORF·XMP / JPG pictures get XMP:Rating/Label via exiftool
        on their sidecar/JPG (RAW stays immutable); HEIC/PNG-only pictures get
        the value written INTO the HEIC/PNG itself (the single source LR + DxO +
        our Read Directory share). Day scope only."""
        if self.read_only:
            logger.warning(f"apply refused for {upn_key}: collection is read-only.")
            return None
        if new_color is not None:
            logger.debug(f"[colour] apply CALLED         {upn_key:34} "
                        f"new_color={new_color!r} new_stars={new_stars!r}")
        upn_row = self.fpr.upn.UniquePictureName_dict.get(upn_key)
        if not upn_row:
            return None
        files = upn_row.get("Files", [])
        if not isinstance(files, list):
            files = []

        # Record the desired state on the UPN first — the single source of truth
        # for the HEIC write below and the immediate card/Rate refresh.
        before = (upn_row.get("Rating", ""), upn_row.get("Label", ""))
        not_written = False       # a RAW's .xmp did not take it
        if new_stars is not None:
            upn_row["Rating"] = str(new_stars)
        if new_color is not None:
            upn_row["Label"] = new_color

        wrote_file = False
        if self._heic_only_upn(upn_key):
            # HEIC/PNG-only — write the value into the HEIC/PNG itself.
            wrote_file = self._write_into_heic(
                upn_key, upn_row.get("Rating", "0") or "0", upn_row.get("Label", "") or "")
        else:
            # ORF·XMP / JPG — write XMP:Rating/Label into the existing files via
            # exiftool (those are LR-style and already read by DxO).
            dxo_raw_exts = bare(DXO_RAW)  # canonical table — see utils/raw_extensions.py
            raw_path = None
            for fname in files:
                frow = self.fpr.fi.files_dict.get(fname)
                if not frow:
                    continue
                ext = frow.get("WindowsExtension", "").lower()
                if ext in dxo_raw_exts and raw_path is None:
                    raw_path = frow.get("WindowsFileName", "")  # for the .dop write
                if ext not in ("xmp", "jpg", "jpeg"):
                    continue
                fpath = Path(frow.get("WindowsFileName", ""))
                args = []
                if new_stars is not None:
                    args.append(f"-XMP:Rating={new_stars}")
                if new_color is not None:
                    args.append(f"-XMP:Label={new_color}")
                # Colour/rating in the .xmp can be suppressed (Sidecar Behaviour)
                # since PhotoLab mistreats it; internal state below still updates.
                suppress = ext == "xmp" and not color_rating_to_xmp_enabled()
                if args and fpath.exists() and not suppress:
                    if ext == "xmp":
                        _dbg("apply BEFORE write", upn_key, fpath, f"args={args}")
                    try:
                        exiftool_write(fpath, args)
                        wrote_file = True
                    except Exception as e:
                        logger.error(f"exiftool write failed for {fpath.name}: {e}")
                        not_written = True
                        continue          # the row keeps what the file still has
                    if ext == "xmp":
                        _dbg("apply AFTER write", upn_key, fpath,
                             f"wanted={new_color!r}")
                elif args and ext == "xmp":
                    logger.debug(f"[colour] apply SKIPPED write   {upn_key:34} "
                                f"exists={fpath.exists()} suppress={suppress} args={args}")
                if new_stars is not None:
                    frow["XMP:Rating"] = str(new_stars)
                if new_color is not None:
                    frow["XMP:Label"] = new_color
            if color_rating_to_xmp_enabled():
                # A RAW without an .xmp in the day's list: make it, or use the one
                # made since. Its colour was silently lost (2026-12-29).
                extra, failed = sidecars_for_marks({upn_key: self._file_rows(upn_key)},
                                                   create=bool(new_color or new_stars))
                not_written = bool(failed)
                args = ([] if new_stars is None else [f"-XMP:Rating={new_stars}"]) + \
                       ([] if new_color is None else [f"-XMP:Label={new_color}"])
                if args and upn_key in extra:
                    try:
                        exiftool_write(Path(extra[upn_key]), args)
                        wrote_file = True
                    except Exception as e:
                        not_written = True
                        logger.error(f"exiftool write failed for {extra[upn_key]}: {e}")
            side = self._video_sidecar_to_create(upn_key)
            if side is not None and color_rating_to_xmp_enabled():
                args = []
                if new_stars is not None:
                    args.append(f"-XMP:Rating={new_stars}")
                if new_color is not None:
                    args.append(f"-XMP:Label={new_color}")
                if args:
                    try:
                        exiftool_write(side, args)
                        wrote_file = True
                    except Exception as e:
                        logger.error(f"exiftool write failed for {side.name}: {e}")
            # Colour/rating into the DxO .dop (PhotoLab reads it on 'import sidecars').
            if raw_path and color_rating_to_dop_enabled():
                push_metadata_to_dop(raw_path, color=new_color, rating=new_stars)
                if new_color is not None and logger.isEnabledFor(logging.DEBUG):
                    import re as _re
                    try:
                        _t = open(str(raw_path) + ".dop", encoding="utf-8",
                                  errors="replace").read()
                        _m = _re.search(r'ColorLabel\s*=\s*"([^"]*)"', _t)
                        _v = _m.group(1) if _m else "(absent)"
                    except OSError:
                        _v = "(no .dop)"
                    logger.debug(f"[colour] apply .dop AFTER      {upn_key:34} "
                                f"dop_ColorLabel={_v!r} wanted={new_color!r}")

        if not_written and not wrote_file:
            upn_row["Rating"], upn_row["Label"] = before
            logger.error(f"{upn_key}: the colour or stars could not be written to its "
                         f".xmp file, so nothing was changed.")

        new_rate = _compute_rate(upn_row, self.fpr.fi.files_dict)
        upn_row["Rate"] = str(new_rate)

        # The file(s) were written synchronously above (the durable copy); the day
        # CSVs are just a projection of the in-memory rows, so defer them — the
        # host flushes on a short debounce, on focus-out, on close, and before any
        # real refresh. See flush_csv().
        self._csv_dirty_summary = True
        if wrote_file:
            self._csv_dirty_files = True
        import time as _time
        self._self_write_ts = _time.monotonic()
        return new_rate

    def apply_many(self, upn_keys, *, new_stars: int | None = None,
                   new_color: str | None = None, progress=None) -> int:
        """apply() for a whole selection, in ONE exiftool call.

        Measured before writing: a single exiftool_write costs ~270 ms, almost
        all of it spawning the process, while rewriting a day CSV costs 1 ms. So
        rating 80 pictures the old way — one apply() for the stars and another
        for the colour, each spawning exiftool — was ~160 spawns and about 43
        seconds. The CSVs were never the problem.

        exiftool takes any number of files per invocation, and run_exiftool_files
        passes them through an argfile so the command line cannot overflow. One
        spawn does the lot.

        HEIC/PNG-only pictures keep the per-picture path: the value goes INTO the
        image, so they cannot share a single call. There are usually none.

        progress(done, total) is called while the file list is gathered — the
        cheap part; the write that follows is one step.
        """
        if self.read_only:
            logger.warning("apply_many refused: collection is read-only.")
            return 0
        keys = [k for k in upn_keys if self.fpr.upn.UniquePictureName_dict.get(k)]
        if not keys:
            return 0

        dxo_raw_exts = bare(DXO_RAW)  # canonical table — see utils/raw_extensions.py
        batch_paths, touched_rows, raw_paths, heic_keys = [], [], [], []
        before = {}               # what each picture had, for when a write fails

        for i, key in enumerate(keys):
            if progress:
                progress(i, len(keys))
            upn_row = self.fpr.upn.UniquePictureName_dict[key]
            before[key] = (upn_row.get("Rating", ""), upn_row.get("Label", ""))
            if new_stars is not None:
                upn_row["Rating"] = str(new_stars)
            if new_color is not None:
                upn_row["Label"] = new_color
            if self._heic_only_upn(key) or self._video_sidecar_to_create(key):
                heic_keys.append(key)     # single-picture route (it creates the .xmp)
                continue
            for fname in (upn_row.get("Files") or []):
                frow = self.fpr.fi.files_dict.get(fname)
                if not frow:
                    continue
                ext = frow.get("WindowsExtension", "").lower()
                if ext in dxo_raw_exts:
                    raw_paths.append(frow.get("WindowsFileName", ""))
                    continue
                if ext not in ("xmp", "jpg", "jpeg"):
                    continue
                if ext == "xmp" and not color_rating_to_xmp_enabled():
                    continue          # suppressed in .xmp; internal state still set
                fpath = Path(frow.get("WindowsFileName", ""))
                if fpath.exists():
                    batch_paths.append(str(fpath))
                touched_rows.append(frow)

        not_written = set()       # pictures whose file did not take the value
        if color_rating_to_xmp_enabled():
            # RAWs without an .xmp in the day's list: see apply()
            alone = set(heic_keys)
            extra, not_written = sidecars_for_marks(
                {k: self._file_rows(k) for k in keys if k not in alone},
                create=bool(new_color or new_stars))
            batch_paths.extend(extra.values())

        args = []
        if new_stars is not None:
            args.append(f"-XMP:Rating={new_stars}")
        if new_color is not None:
            args.append(f"-XMP:Label={new_color}")

        wrote = False
        landed = False
        if new_color is not None:
            logger.debug(f"[colour] apply_many CALLED     {len(list(upn_keys)):<34} "
                        f"new_color={new_color!r} files={len(batch_paths)}")
        if args and batch_paths:
            from engine.exif_writer import run_exiftool_files, _reports_success
            try:
                res = run_exiftool_files(args + ["-overwrite_original"], batch_paths)
                wrote = True
                # "Attempted" is not "written". exiftool exits ZERO on a refused
                # write and says so in its output ("0 image files updated ... 1
                # files weren't updated due to errors"), so the return code alone
                # misses exactly the failure that matters — a sidecar it cannot
                # write. Recording the rows anyway is what let the CSVs claim a
                # colour the files never got.
                landed = (getattr(res, "returncode", 0) == 0
                          and _reports_success(res.stdout or ""))
                if not landed:
                    logger.error(
                        f"apply_many: exiftool did NOT write {len(batch_paths)} "
                        f"file(s) — leaving the index unchanged: "
                        f"{((res.stdout or '') + (res.stderr or '')).strip()[:300]}")
            except Exception as e:
                logger.error(f"apply_many: exiftool write failed: {e}")
        elif not args:
            landed = True          # nothing asked for; nothing to disbelieve

        # Internal rows only once the write actually LANDED, so the cached state
        # and the files agree.
        if landed:
            for frow in touched_rows:
                if new_stars is not None:
                    frow["XMP:Rating"] = str(new_stars)
                if new_color is not None:
                    frow["XMP:Label"] = new_color

        if color_rating_to_dop_enabled():
            for rp in raw_paths:
                if rp:
                    try:
                        push_metadata_to_dop(rp, color=new_color, rating=new_stars)
                    except Exception as e:
                        logger.warning(f"apply_many: .dop write failed for {rp}: {e}")

        # A picture whose file did not take it keeps what it had, so the window
        # does not show a colour that the next read would drop. After a failed
        # batch each picture is tried on its own: one locked file must not cost
        # the others their colour.
        retry = [] if landed or not batch_paths else \
            [k for k in keys if k not in not_written and k not in heic_keys]
        for key in [*not_written, *retry]:
            row = self.fpr.upn.UniquePictureName_dict[key]
            row["Rating"], row["Label"] = before[key]
        heic_keys += retry
        if retry:
            wrote = True
        if not_written:
            logger.error(f"{len(not_written)} picture(s) keep their old colour and "
                         f"stars: the new ones could not be written to their files.")

        # HEIC-only ones (and a movie without .xmp) go the single-picture route,
        # CSVs and all.
        for key in heic_keys:
            self.apply(key, new_stars=new_stars, new_color=new_color)

        for key in keys:
            upn_row = self.fpr.upn.UniquePictureName_dict[key]
            upn_row["Rate"] = str(_compute_rate(upn_row, self.fpr.fi.files_dict))

        # A bulk edit is a deliberate one-shot — persist now (and this write
        # covers any single-edit dirt buffered earlier, so clear those flags).
        try:
            self.fpr.upn.write_project_summary()
            if wrote:
                self.fpr.fi.write_project_files()
            self._csv_dirty_summary = self._csv_dirty_files = False
        except Exception as e:
            logger.error(f"apply_many: failed to persist CSV(s): {e}")
        import time as _time
        self._self_write_ts = _time.monotonic()
        if progress:
            progress(len(keys), len(keys))
        return len(keys) - len(not_written)

    def _file_rows(self, upn_key: str) -> list:
        return [r for r in map(self.fpr.fi.files_dict.get, self._files(upn_key)) if r]

    def _heic_only_upn(self, upn_key: str) -> bool:
        """True when the picture has no JPG and no RAW — i.e. HEIC-only /
        PNG-only. Those carry rating/colour in the HEIC/PNG itself; everything
        else (RAW owns a Lightroom XMP, or has a JPG) keeps the exiftool path."""
        raws = bare(RAW)  # canonical table — see utils/raw_extensions.py
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            ext = frow.get("WindowsExtension", "").lower()
            if ext in ("jpg", "jpeg") or ext in raws:
                return False
            if "." + ext in _VIDEO_EXTS:
                return False      # a movie's colour lives in its .xmp, as a RAW's does
        return True

    def _video_sidecar_to_create(self, upn_key: str):
        """The .xmp to create for a movie that has none yet, else None. A colour
        given to such a movie found no file to write and was silently lost (and
        before that, the movie counted as HEIC-only: "No HEIC/PNG to write
        rating/colour into", 0.5.0 release test). Culling mode creates the same
        file beside the movie."""
        video = None
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname) or {}
            ext = frow.get("WindowsExtension", "").lower()
            if ext == "xmp":
                return None
            if "." + ext in _VIDEO_EXTS and video is None:
                video = Path(frow.get("WindowsFileName", ""))
        if video is None or not video.exists():
            return None
        xmp = video.with_suffix(".xmp")
        return None if xmp.exists() else xmp

    def _write_into_heic(self, upn_key: str, rating: str, label: str) -> bool:
        """Write XMP:Rating/Label (+ EXIF:Rating) INTO the HEIC (or PNG) itself —
        the single source of truth Lightroom, DxO PhotoLab, and our own Read
        Directory all read. Updates the cached file row so Rate recomputes now;
        the next Read & Summarize re-reads the embedded values. (Abandons the old
        'HEIC immutable' convention for metadata — pixels are untouched.)"""
        src = src_row = None
        for fname in self._files(upn_key):
            frow = self.fpr.fi.files_dict.get(fname)
            if not frow:
                continue
            if frow.get("WindowsExtension", "").lower() not in ("heic", "png"):
                continue
            p = Path(frow.get("WindowsFileName", ""))
            if p.exists():
                src, src_row = p, frow
                break
        if src is None:
            logger.warning(f"No HEIC/PNG to write rating/colour into for {upn_key}")
            return False

        rating = str(rating or "0")
        # EXIF:Rating too — Lightroom writes it, so keep it in sync to avoid a
        # stale EXIF star shadowing the XMP one in LR / Windows Explorer.
        args = [f"-XMP:Rating={rating}", f"-EXIF:Rating={rating}", f"-XMP:Label={label}"]
        try:
            exiftool_write(src, args)
        except Exception as e:
            logger.error(f"Failed to write metadata into {src.name}: {e}")
            return False
        src_row["XMP:Rating"] = rating
        src_row["XMP:Label"] = label
        logger.debug(f"Wrote rating/colour into {src.name} for {upn_key} "
                    f"(Rating={rating}, Label={label or '-'}).")
        return True


# ── No-fpr (virtual-trip / metadata-less) preview ────────────────────────────
# The day-folder preview groups files into UPNs via fpr; the virtual-trip and
# metadata-less modes have no project CSVs, so there is no UPN to group on. Here
# each file is its own "picture": a thumbnail with a filename, no editable
# fields and no species/GPS/warning state (the filter buttons are greyed by the
# host in this mode). Same async image path as PreviewCollection, so the grid
# renders identically.

class FilePreviewItem(PictureItem):
    can_edit_color = False
    can_edit_description = False
    can_edit_rating = False
    can_edit_species = False

    def __init__(self, collection: "FileListPreviewCollection", path_key: str):
        self._c = collection
        self._key = path_key

    @property
    def key(self) -> str:
        return self._key

    @property
    def display_name(self) -> str:
        # Prefer the species name in the host's chosen language profile (built from
        # the day CSV, keyed by path). Falls back to the parent folder, which under
        # biota/…/<scientific species>/<file> IS the scientific name — all a bare
        # path can give.
        hint = self._c._name_hints.get(self._key)
        if hint:
            # A landscape / context photo (topics/ leaf) is titled by its Headline,
            # not the leaf ("2025") — matching how the other viewers show a blog extra.
            if self.is_blog_extra:
                hl = (hint.get("Headline") or "").strip()
                if hl:
                    return hl
            from utils.name_profile import name_for
            n = name_for(hint, self._c._name_profile)
            if n:
                return n
        p = Path(self._key)
        return p.parent.name or p.name

    @property
    def key_label(self) -> str:
        # The card's small key line: filename only. The full path is long enough to
        # blow out the grid column, and it's already in the card's tooltip.
        return Path(self._key).name

    @property
    def species(self) -> str:
        return ""

    @property
    def headline(self) -> str:
        # Carried from the master picture row via the name hint (this viewer does no
        # per-file exiftool read), so a committed landscape shows its stored Headline.
        hint = self._c._name_hints.get(self._key)
        return (hint.get("Headline") or "").strip() if hint else ""

    @property
    def is_blog_extra(self) -> bool:
        hint = self._c._name_hints.get(self._key)
        if not hint:
            return False
        from engine.speciesclassification import SpeciesClassification
        return SpeciesClassification.isBlogExtra(hint.get("subject", ""))

    @property
    def description(self) -> str:
        return ""

    @property
    def rating(self) -> int:
        return 0

    @property
    def color(self) -> str:
        return ""

    @property
    def file_exts(self) -> list[str]:
        return [Path(self._key).suffix.lstrip(".").upper()] if Path(self._key).suffix else []

    @property
    def has_crop(self) -> bool:
        return self._c.crop_present(self._key)

    def request_thumbnail(self, target_w: int, on_ready: PixmapCallback) -> None:
        self._c.request_image(self._key, target_w, on_ready)

    def request_full_pixmap(self, on_ready: PixmapCallback) -> None:
        self._c.request_image(self._key, None, on_ready)


class FileListPreviewCollection(PictureCollection):
    """Per-file preview over a plain list of paths (no fpr). Backs the
    virtual-trip file_list mode and metadata-less day folders."""

    def __init__(self, paths, *, cache_root: Path | None = None,
                 loader: AsyncImageLoader | None = None):
        self._paths = [Path(p) for p in paths]
        self._cache_root = Path(cache_root) if cache_root else None
        self._loader = loader or AsyncImageLoader()
        from gui.thumb_cache import ThumbCache
        self._thumb_cache = ThumbCache()
        self._order: list[str] = [str(p) for p in self._paths]
        # {key (=str path) -> has a crop}, precomputed by the host from the day CSV
        # sizes: a flat path list carries no RAW-vs-JPG dimensions to judge it from.
        self._crop_hints: dict[str, bool] = {}
        # {key (=str path) -> {NLSoortNaam, EngSoortNaam, WetSoortNaam}} from the
        # day CSV, so the caption can honour the name-language profile instead of
        # falling back to the scientific folder name. Empty → folder name.
        self._name_hints: dict[str, dict] = {}
        self._name_profile: str = ""

    def set_crop_hints(self, hints: dict) -> None:
        self._crop_hints = hints or {}

    def set_name_hints(self, hints: dict, profile: str) -> None:
        self._name_hints = hints or {}
        self._name_profile = profile or ""

    def crop_present(self, key: str) -> bool:
        return bool(self._crop_hints.get(key, False))

    # ── ordering / filter helpers (host wires these; no fpr → no real filters)
    def rebuild(self, keys: list[str] | None = None) -> None:
        self._order = list(keys) if keys is not None else [str(p) for p in self._paths]

    def all_keys(self) -> list[str]:
        return [str(p) for p in self._paths]

    def warning_keys(self) -> list[str]:
        return []

    def no_gps_keys(self) -> list[str]:
        return []

    def color_keys(self, colors: set[str]) -> list[str]:
        return self.all_keys()

    def jpg_keys(self) -> list[str]:
        return [str(p) for p in self._paths if p.suffix.lower() in (".jpg", ".jpeg")]

    # A key IS the file's path, so the file is the RAW or the JPG by its own
    # extension. Without these the Editor's Sharpness tab had no file to show.
    def raw_path(self, key: str) -> Path | None:
        p = Path(key)
        return p if p.suffix.lower() in RAW and p.is_file() else None

    def jpg_path(self, key: str) -> Path | None:
        p = Path(key)
        return p if p.suffix.lower() in JPEG and p.is_file() else None

    # ── PictureCollection ─────────────────────────────────────────────────
    def __len__(self) -> int:
        return len(self._order)

    def item(self, index: int) -> FilePreviewItem:
        return FilePreviewItem(self, self._order[index])

    def index_of(self, key: str) -> int:
        return self._order.index(key)

    def cancel_pending_loads(self) -> None:
        self._loader.cancel_all()

    # ── image helpers ─────────────────────────────────────────────────────
    def _cache_dir_for(self, src: Path) -> Path:
        return self._cache_root if self._cache_root else preview_cache_dir_for(src.parent)

    def display_path(self, key: str) -> Path | None:
        src = Path(key)
        return cached_jpg_for(src, self._cache_dir_for(src))

    def request_image(self, key: str, target_w, on_ready: PixmapCallback) -> None:
        def produce():
            p = self.display_path(key)
            if p and p.exists():
                img = load_upright(p)
                return img if not img.isNull() else None
            return None
        from gui.thumb_cache import cached_thumb_request, stem_for_jpg
        # A static file list — no per-key image signature to track.
        src = Path(key)
        cached_thumb_request(self._thumb_cache, self._loader, key,
                             target_w, None, produce, on_ready,
                             disk_dir=self._cache_dir_for(src), stem=(
                                 stem_for_jpg(src.stem) if src.suffix.lower() in JPEG
                                 else src.stem))
