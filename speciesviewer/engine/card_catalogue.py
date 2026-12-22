"""Choose before copying, step 1: which picture is on which card, and a preview of each.

ONE JOB: record the ticked days' pictures of a card in the trip's
``admin/card_catalogue.json``, keep a preview of each in a cache, and give each
RAW its XMP sidecar in the trip's day folder already (step 2: the metadata lives
in the trip, the RAW stays on the card until it is copied). So the pictures can
be looked at (later: culled) with the card out. Release the previews of a card
by hand. See docs/plans/cull_on_card_plan.md.

INVARIANTS
- Nothing is written to the card. In the trip's picture folders only XMPs are
  written, and an existing file is never overwritten.
- A picture is known by name + size + capture time, never by its path on the
  card: a path means nothing once the card is out, and a name alone collides
  (two bodies both writing DSC_0001).
- The catalogue is data, not a cache: releasing a card drops its PREVIEWS and
  keeps the record of what is on it. Previews are never removed behind your back.
- The catalogue is written whole, to a temp file first, then swapped in.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("speciesviewer")

CATALOGUE_REL = Path("admin") / "card_catalogue.json"
VERSION = 1

# [cardcatalogue] preview_size in the machine config: the longest side of a
# preview in pixels, one of SIZE_STEPS, or "camera" (CAMERA_OWN): the camera's
# own JPEG as it is. Steps of √2 on the side, so each step doubles the room.
SIZE_STEPS = (2300, 3200, 4500, 6400)
DEFAULT_EDGE = 3200
CAMERA_OWN = 0
FULL_EDGE = DEFAULT_EDGE          # older name, kept for callers and tests
_LEGACY = {"full": DEFAULT_EDGE, "half": SIZE_STEPS[0]}
QUALITY = 85

CATALOGUED = "catalogued"
COPIED = "copied"        # the RAW is next to its XMP in the trip
STAYED = "stayed"        # blue or purple when copying: not copied, it exists only
                         # on its card — and comes back with another colour
ON_CARD = (CATALOGUED, STAYED)   # the RAW is on the card, the XMP in the trip
# The colours that mean "do not copy": blue, a person's own "not this one";
# purple, the AI's (or the camera's) suggestion. Either can be changed back.
STAY_LABELS = ("blue", "purple")


def stayed_shown() -> bool:
    """[cardcatalogue] stayed = shown (the default) | hidden. Shown: a picture
    left on the card blue or purple keeps showing in the day, so the colour can
    be changed and the next copy brings it in. Hidden: it is out of sight and
    out of every copy — the decision is final, until the setting is switched
    back (nothing is forgotten: the XMP and the record stay)."""
    try:
        from utils.config import _config
        v = _config.get("cardcatalogue", "stayed", fallback="shown")
    except Exception:
        v = "shown"
    return v.strip().lower() != "hidden"


def _on_card_states() -> tuple:
    """The states whose picture is still on its card AND in play."""
    return ON_CARD if stayed_shown() else (CATALOGUED,)


class Stopped(Exception):
    """The catalogue was stopped; what was done so far is saved."""


# ── the card ─────────────────────────────────────────────────────────────────

def _windows_volume(root: str) -> tuple[str, str]:
    import ctypes
    label = ctypes.create_unicode_buffer(261)
    fs = ctypes.create_unicode_buffer(261)
    serial = ctypes.c_uint32(0)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(root), label, 261, ctypes.byref(serial),
        None, None, fs, 261)
    if not ok:
        return "", ""
    return label.value, f"{serial.value >> 16:04X}-{serial.value & 0xFFFF:04X}"


def volume_root(p) -> Path:
    """The root of the volume `p` is on (see utils.drives.volume_root)."""
    from utils.drives import volume_root as _root
    return _root(p)


_mac_volumes: dict = {}
_MAC_REMEMBER = 3.0      # seconds


def _mac_volume(root: Path) -> tuple[str, str]:
    """(label, serial) of a volume on macOS, from diskutil. The label is the
    card's own, not its place: a second "Untitled" is mounted as "Untitled 1".
    The serial is the first 8 hex digits of the Volume UUID, in "3037-6638"
    form (not the digits Windows gives: a card read on both computers counts
    as two). ("", "") when macOS does not say.
    Remembered for a few seconds only: a swapped card gets the same place and
    can get the same device number, so neither says it is still the same card
    (2026-12-16: two cards became one)."""
    import plistlib
    import subprocess
    import time
    key, now = str(root), time.monotonic()
    seen = _mac_volumes.get(key)
    if seen and now - seen[0] < _MAC_REMEMBER:
        return seen[1]
    label = serial = ""
    try:
        out = subprocess.run(["diskutil", "info", "-plist", key],
                             capture_output=True, timeout=10).stdout
        info = plistlib.loads(out) if out else {}
        label = str(info.get("VolumeName") or "")
        hexes = str(info.get("VolumeUUID") or "").replace("-", "").upper()[:8]
        if len(hexes) == 8:
            serial = f"{hexes[:4]}-{hexes[4:]}"
    except Exception as e:
        logger.warning(f"macOS gives no serial for the card at {root}: {e}")
    _mac_volumes[key] = (now, (label, serial))
    return label, serial


def card_identity(source) -> dict:
    """{"id", "label", "serial"} of the volume `source` is on. The id names the
    card in the catalogue: label + serial where the system tells us both (two
    cards a camera formatted both say EOS_DIGITAL; the serial tells them
    apart), else the label, else the folder name."""
    p = Path(source)
    label = serial = ""
    try:
        if sys.platform.startswith("win"):
            label, serial = _windows_volume(p.anchor or str(p))
        else:
            # /Volumes/NAME (macOS), /media/<user>/NAME or /run/media/<user>/NAME (Linux)
            root = volume_root(p)
            if root != Path(p.anchor or str(p)):
                label = root.name
                if sys.platform == "darwin":
                    # every card the camera formats is "Untitled": the serial
                    # tells two of them apart (2026-12-16)
                    name, serial = _mac_volume(root)
                    label = name or label
    except Exception as e:
        logger.debug(f"No volume information for {p}: {e}")
    # No label (a card the camera formatted without one): "card 3037-6638", not
    # the folder's name — "100OMSYS" read as if it were the card's.
    name = label or ("card" if serial else (p.name or "card"))
    card_id = f"{name} {serial}" if serial else name
    return {"id": card_id, "label": label, "serial": serial}


def resolve_card(data: dict, card: dict) -> str:
    """The id `card` has in this catalogue: an already-known card with the same
    serial keeps its id (relabelled, or named before the label rule changed)."""
    if card.get("serial"):
        for known, info in data["cards"].items():
            if info.get("serial") == card["serial"]:
                return known
    return card["id"]


def _bare(label) -> str:
    """"Untitled 1" -> "Untitled": macOS's number for a second card of that name."""
    return re.sub(r" \d+$", "", label or "")


def settle_cards(trip_root, roots=None) -> int:
    """Put each picture under the card that really holds it; returns how many moved.

    Before a Mac card was known by its serial, two "Untitled" cards became one
    card in the catalogue. The file itself tells: the same place on the card,
    the same name, size and capture time. Looks only at the cards in the computer (`roots`,
    or all of them) with the same label; a picture whose own card holds it
    stays, and one found nowhere is left as it is. Only the catalogue is
    written. Nothing to do on Windows, where the serial was always known."""
    if sys.platform.startswith("win"):
        return 0
    data = load(trip_root)
    if not data["pictures"]:
        return 0
    mounted = []
    for root in (roots if roots is not None else mounted_roots()):
        ident = card_identity(root)
        if ident["serial"]:
            mounted.append((Path(root), ident, resolve_card(data, ident)))
    moves = {}
    for key, pic in data["pictures"].items():
        old = data["cards"].get(pic.get("card", ""), {})
        path = pic.get("path") or (
            str(Path(old["source"]) / pic.get("folder", "") / pic.get("name", ""))
            if old.get("source") else "")
        if not path:
            continue
        rel = Path(path).relative_to(volume_root(path))
        holders = []
        for root, ident, card_id in mounted:
            if _bare(ident["label"]) != _bare(old.get("label")):
                continue
            f = root / rel
            try:
                if f.stat().st_size == pic.get("size"):
                    holders.append((card_id, ident, root, f))
            except OSError:
                pass
        if not holders:
            continue
        home = next((h for h in holders if h[0] == pic.get("card")), holders[0])
        if home[0] != pic.get("card") or str(home[3]) != path:
            moves[key] = home
    # To another card only when the capture time in the file agrees: a camera can
    # write every RAW at one size and number them from 1 on each card.
    other = {k: h[3] for k, h in moves.items() if h[0] != data["pictures"][k].get("card")}
    if other:
        from batch.sv0ReadSDCard import _norm
        times = _capture_times(list(other.values()), logger, None)
        for k, f in other.items():
            t = times.get(_norm(f))
            if t is None or t.isoformat(timespec="seconds") != data["pictures"][k].get("taken"):
                del moves[k]
    if not moves:
        return 0
    data = load(trip_root)               # looking at a card takes time: take it fresh
    moved, left = 0, set()
    for key, (card_id, ident, root, f) in moves.items():
        pic = data["pictures"].get(key)
        if pic is None:
            continue
        old_id = pic.get("card", "")
        old = data["cards"].get(old_id, {})
        if card_id not in data["cards"]:
            src = old.get("source") or str(root)
            data["cards"][card_id] = {
                "label": ident["label"], "serial": ident["serial"],
                "first_read": old.get("first_read", ""),
                "last_read": old.get("last_read", ""),
                "source": str(root / Path(src).relative_to(volume_root(src)))}
        pic["path"] = str(f)
        if old_id != card_id:
            pic["card"] = card_id
            moved += 1
            left.add(old_id)
    used = {p.get("card") for p in data["pictures"].values()}
    for old_id in left - used:
        data["cards"].pop(old_id, None)
    save(trip_root, data)
    if moved:
        logger.info(f"{moved} picture(s) kept for choosing now stand under the card "
                    f"that holds them.")
    return moved


def day_counts(trip_root, source) -> dict[str, int]:
    """{day: pictures of the card in `source` kept for choosing}; {} when this
    card was never catalogued in the trip."""
    try:
        settle_cards(trip_root, [volume_root(source)])
        data = load(trip_root)
    except Exception:
        return {}
    card_id = resolve_card(data, card_identity(source))
    out: dict[str, int] = {}
    for pic in data["pictures"].values():
        if (pic.get("card") == card_id and pic.get("day")
                and pic.get("state", CATALOGUED) in ON_CARD):
            out[pic["day"]] = out.get(pic["day"], 0) + 1
    return out


def picture_key(name: str, size: int, taken: datetime | None) -> str:
    """'P1010001_24117760_20261214-101112': the picture's identity, also the
    name of its preview file."""
    stem = re.sub(r"[^\w.-]", "_", Path(name).stem)
    when = taken.strftime("%Y%m%d-%H%M%S") if taken else "nodate"
    return f"{stem}_{size}_{when}"


# ── the catalogue file ───────────────────────────────────────────────────────

def catalogue_path(trip_root) -> Path:
    return Path(trip_root) / CATALOGUE_REL


def load(trip_root) -> dict:
    """The trip's catalogue; an empty one when there is none yet. A file that
    cannot be read raises: an empty catalogue written over it would lose it."""
    path = catalogue_path(trip_root)
    if not path.exists():
        return {"version": VERSION, "cards": {}, "pictures": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("cards", {})
    data.setdefault("pictures", {})
    return data


def save(trip_root, data: dict) -> None:
    path = catalogue_path(trip_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ── the previews ─────────────────────────────────────────────────────────────

def preview_edge() -> int:
    """The longest side a new preview gets: one of SIZE_STEPS (default 3200), or
    CAMERA_OWN (0) for the camera's own JPEG, untouched. A camera whose JPEG is
    smaller than the step keeps its own size (an OM System makes 3200)."""
    try:
        from utils.config import _config
        v = _config.get("cardcatalogue", "preview_size", fallback="").strip().lower()
    except Exception:
        v = ""
    if v == "camera":
        return CAMERA_OWN
    if v in _LEGACY:
        return _LEGACY[v]
    try:
        n = int(v)
    except ValueError:
        return DEFAULT_EDGE
    return min(SIZE_STEPS, key=lambda step: abs(step - n))


def preview_mb(edge: int) -> float:
    """About how many MB a preview of this size takes (3:2, JPEG quality 85):
    1 MB at 3200, growing with the pixel count. The camera's own: 5 MB, a middle
    of 1 MB (OM System) to 12 MB (a 61 MP Sony)."""
    return 5.0 if edge == CAMERA_OWN else (edge / DEFAULT_EDGE) ** 2


def preview_root() -> Path:
    from utils.cache_paths import cache_root
    return cache_root("cardpreview")


def preview_folder(trip_id: str) -> Path:
    return preview_root() / re.sub(r"[^\w .-]", "_", trip_id or "trip")


def _shrink(im, max_edge: int) -> bytes:
    from io import BytesIO
    from PIL import Image
    im = im.convert("RGB")
    if max_edge > 0:                     # CAMERA_OWN: as big as it is
        im.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    out = BytesIO()
    im.save(out, "JPEG", quality=QUALITY)
    return out.getvalue()


def _preview_bytes(src: Path, max_edge: int) -> bytes | None:
    """The picture's preview as JPEG bytes, at most `max_edge` on its long side,
    upright. A RAW gives its camera-made JPEG (decoded only when it has none);
    a JPG, PNG or HEIC is opened and made smaller; a video gives a frame."""
    from io import BytesIO
    from PIL import Image, ImageOps
    from utils.raw_extensions import HEIC, is_raw, is_video
    from gui import preview_extract as pe
    ext = src.suffix.lower()
    if is_raw(src):
        # A RAW without a JPEG of its own is decoded: never in full for a preview.
        data = pe.extract_preview_bytes(src) or pe.decode_preview_jpeg(
            src, max_edge or SIZE_STEPS[-1], QUALITY)
        if not data:
            return None
        return pe.normalise_jpeg_bytes(data, max_edge, QUALITY) or data
    if is_video(src):
        data = pe.extract_video_frame_bytes(src)
        return _shrink(Image.open(BytesIO(data)), max_edge) if data else None
    if ext in HEIC:
        from utils.heic_read import open_upright
        return _shrink(open_upright(src), max_edge)
    with Image.open(src) as im:
        return _shrink(ImageOps.exif_transpose(im), max_edge)


def make_preview(src: Path, dest: Path, max_edge: int) -> int:
    """Write `src`'s preview to `dest` (temp file, then swapped in). Returns its
    size in bytes, 0 when the picture gave no preview."""
    try:
        data = _preview_bytes(src, max_edge)
    except Exception as e:
        logger.warning(f"No preview for {src.name}: {e}")
        return 0
    if not data:
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return len(data)


# ── catalogue a card ─────────────────────────────────────────────────────────

def _capture_times(files, log, should_cancel, progress=None) -> dict[str, datetime]:
    """{normalised path: capture time}: the EXIF time, else the file date.
    progress(done, total) after each batch."""
    from batch.sv0ReadSDCard import _norm, _read_capture_datetimes
    cb = (lambda done, total, _rate: progress(done, total)) if progress else None
    times = _read_capture_datetimes(files, log, progress_cb=cb, should_cancel=should_cancel)
    for f in files:
        if _norm(f) not in times:
            try:
                times[_norm(f)] = datetime.fromtimestamp(f.stat().st_mtime)
            except OSError:
                pass
    return times


def catalogue_card(source, trip_root, trip_id, files_by_day: dict, days,
                   log=None, progress=None, should_cancel=None, workers=4,
                   dates_progress=None, pictures_root=None, prefix="",
                   phase=None) -> dict:
    """Record the pictures of `days` (from scan_days' files_by_day) in the trip's
    catalogue and make their previews. A picture already catalogued with its
    preview in place is not done again, so cataloguing a card twice is harmless.

    pictures_root: the trip's pictures folder — each RAW gets its XMP in its
    day folder there (write_xmps), named as a copy would name the RAW
    (`prefix`). None: no XMPs (step 1 behaviour).

    dates_progress(done, total) while the capture times are read (the first,
    quieter part); phase(text) when a new part starts; progress(done, total,
    name) after each preview. Returns a summary:
    {"card", "label", "pictures", "new", "previews", "no_preview", "bytes",
    "card_bytes", "edge"} — bytes = previews made now, card_bytes = all
    previews of this card in the cache."""
    from batch.sv0ReadSDCard import _norm
    log = log or logger
    source = Path(source)
    files = [f for d in sorted(days) for f in files_by_day.get(d, [])]
    day_of_file = {_norm(f): d for d in days for f in files_by_day.get(d, [])}
    card = card_identity(source)
    edge = preview_edge()
    folder = preview_folder(trip_id)
    settle_cards(trip_root, [volume_root(source)])
    data = load(trip_root)
    card["id"] = resolve_card(data, card)
    now = datetime.now().isoformat(timespec="seconds")
    entry = data["cards"].setdefault(card["id"], {"label": card["label"],
                                                  "serial": card["serial"],
                                                  "first_read": now})
    entry["last_read"] = now
    entry["source"] = str(source)

    log.info(f"Cataloguing {len(files)} picture(s) of card {card['id']} "
             f"(previews {f'at {edge} px' if edge else 'as the camera made them'}) "
             f"into {catalogue_path(trip_root)}")
    times = _capture_times(files, log, should_cancel, dates_progress) if files else {}

    todo, new = [], 0
    for f in files:
        try:
            size = f.stat().st_size
        except OSError as e:
            log.warning(f"Cannot read {f}: {e}")
            continue
        taken = times.get(_norm(f))
        key = picture_key(f.name, size, taken)
        try:
            on_card = str(f.parent.relative_to(source))
        except ValueError:
            on_card = str(f.parent)
        pic = data["pictures"].get(key)
        if pic is None:
            new += 1
            pic = data["pictures"][key] = {"state": CATALOGUED}
        pic.update({"name": f.name, "size": size,
                    "taken": taken.isoformat(timespec="seconds") if taken else "",
                    "day": day_of_file.get(_norm(f), ""), "card": card["id"],
                    "folder": on_card.replace("\\", "/"), "path": str(f)})
        dest = folder / f"{key}.jpg"
        if dest.exists():
            pic["preview"] = dest.name
        else:
            todo.append((f, key, dest))

    xmps = {"written": 0, "failed": []}
    if pictures_root:
        if phase:
            phase("Writing the XMP sidecars into the trip's day folders…")
        xmps = write_xmps(data, files, times, source, pictures_root, prefix, log)
        save(trip_root, data)          # the XMPs exist now: record them at once
    # Where the camera focused, its model and sensor size: the AI needs them
    # and only the RAW has them, so they are read now, while the card is in.
    if phase:
        phase("Reading where the camera focused…")
    _record_af(data, files, times)
    if phase:
        phase("Making the previews…")

    made = no_preview = made_bytes = 0
    done = len(files) - len(todo)
    stopped = False
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [(f, key, pool.submit(make_preview, f, dest, edge))
                   for f, key, dest in todo]
        for f, key, fut in futures:
            if should_cancel and should_cancel():
                stopped = True
                for _f, _k, other in futures:
                    other.cancel()
                break
            size = fut.result()
            pic = data["pictures"][key]
            if size:
                made += 1
                made_bytes += size
                pic["preview"] = f"{key}.jpg"
            else:
                no_preview += 1
                pic["preview"] = ""
            done += 1
            if progress:
                progress(done, len(files), f.name)
    save(trip_root, data)
    if stopped:
        raise Stopped()
    summary = {"card": card["id"], "label": card_label(data, card["id"]), "pictures": len(files),
               "new": new, "previews": made, "no_preview": no_preview,
               "bytes": made_bytes, "card_bytes": card_preview_bytes(trip_root, trip_id,
                                                                    card["id"], data),
               "edge": edge, "xmps": xmps["written"], "xmp_failed": xmps["failed"]}
    log.info(f"Catalogued card {card['id']}: {len(files)} picture(s), {new} new, "
             f"{made} preview(s) made ({made_bytes / 1e6:.0f} MB), "
             f"{no_preview} without a preview, {xmps['written']} XMP(s) written"
             + (f", {len(xmps['failed'])} XMP(s) FAILED" if xmps["failed"] else "") + ".")
    return summary


def _record_af(data: dict, files, times) -> None:
    """pic["af"] = engine.af_point's reading of the RAW (one batched ExifTool
    run), for the RAWs whose camera it knows. Never fails the catalogue."""
    from batch.sv0ReadSDCard import _norm
    from engine import af_point
    todo = {}
    for f in files:
        if not str(f).lower().endswith(af_point._AF_RAWS):
            continue                       # a camera af_point cannot read
        try:
            key = picture_key(f.name, f.stat().st_size, times.get(_norm(f)))
        except OSError:
            continue
        if key in data["pictures"] and "af" not in data["pictures"][key]:
            todo[f] = key
    if not todo:
        return
    try:
        found = af_point.read(list(todo))
    except Exception as e:
        logger.warning(f"Could not read where the camera focused: {e}")
        return
    for f, key in todo.items():
        # {} = read, nothing found: not asked again on the next read
        data["pictures"][key]["af"] = found.get(af_point._key(f)) or {}


# ── the XMPs in the trip ─────────────────────────────────────────────────────

def _pattern_literal(text: str) -> str:
    """Text inside an exiftool -o pattern: a literal % is written %%."""
    return text.replace("%", "%%")


def write_xmps(data: dict, files, times, source, pictures_root, prefix, log) -> dict:
    """Give each RAW in `files` its XMP sidecar in the trip's day folder, made
    from the RAW on the card (the same recipe a copy uses: engine.sidecarlib),
    and record it in the catalogue entry: "target" (the name the RAW gets when
    it is copied) and "xmp" (relative to `pictures_root`).

    Never overwrites. A name already taken by ANOTHER picture (two bodies both
    at DSC_0001 on one day) gets the copy's ' B' suffix, so the RAW will get it
    too. A picture whose RAW is already in the day folder was copied before:
    nothing to write. Returns {"written": n, "failed": [names]}."""
    from batch.sv0ReadSDCard import SIDECAR_EXTENSIONS, _dup_suffix, _norm, target_name
    from engine.exif_writer import run_exiftool_groups_parallel
    from engine.sidecarlib import sidecar_opts
    from utils.day_folders import day_folder
    root = Path(pictures_root)
    by_key = {}
    for f in files:
        try:
            key = picture_key(f.name, f.stat().st_size, times.get(_norm(f)))
        except OSError:
            continue
        if key not in data["pictures"]:
            continue
        if f.suffix.lower() not in SIDECAR_EXTENSIONS:
            # A JPG/HEIC/video carries its own metadata: no XMP, nothing to
            # choose on the card. Only the name its copy will get.
            data["pictures"][key].setdefault("target", target_name(f.name, prefix))
            continue
        by_key[key] = f
    owned = {pic["xmp"]: k for k, pic in data["pictures"].items() if pic.get("xmp")}
    groups: dict[str, list[Path]] = {}       # exiftool -o pattern → card files
    expect: dict[Path, tuple[str, Path]] = {}   # xmp path → (key, card file)
    reserved: set[Path] = set()
    for key, f in by_key.items():
        pic = data["pictures"][key]
        if pic.get("xmp") and (root / pic["xmp"]).exists():
            continue                          # done on an earlier read
        day_dir = day_folder(root, pic["day"]) if pic.get("day") else root
        target = day_dir / target_name(f.name, prefix)
        if target.exists() and target.stat().st_size == f.stat().st_size:
            continue                          # copied before: the copy wrote its XMP
        base, n = target, 0
        while True:
            xmp = target.with_suffix(".xmp")
            rel = xmp.relative_to(root).as_posix()
            if (not target.exists() and xmp not in reserved
                    and owned.get(rel) in (None, key)):
                break
            n += 1
            target = base.with_name(f"{base.stem}{_dup_suffix(n)}{base.suffix}")
        reserved.add(xmp)
        pic["target"] = target.name
        if xmp.exists():
            # Ours from a read that stopped before it saved: keep it as it is.
            pic["xmp"] = rel
            owned[rel] = key
            continue
        day_dir.mkdir(parents=True, exist_ok=True)
        expect[xmp] = (key, f)
        plain = target.stem == Path(target_name(f.name, prefix)).stem
        if plain:
            stem = target.stem[:len(target.stem) - len(f.stem)]
            pattern = _pattern_literal(f"{day_dir.as_posix()}/{stem}") + "%f.xmp"
        else:
            pattern = _pattern_literal(xmp.as_posix())
        groups.setdefault(pattern, []).append(f)
    if not groups:
        return {"written": 0, "failed": []}
    jobs = [(sidecar_opts(pattern), fs) for pattern, fs in groups.items()]
    try:
        run_exiftool_groups_parallel(jobs)
    except Exception as e:
        log.warning(f"Writing the XMP sidecars failed: {e}")
    written, failed = 0, []
    for xmp, (key, f) in expect.items():
        # ExifTool can report success on a refused write: believe the disk.
        if xmp.exists():
            data["pictures"][key]["xmp"] = xmp.relative_to(root).as_posix()
            written += 1
        else:
            failed.append(f.name)
    if failed:
        log.warning(f"❌ {len(failed)} XMP sidecar(s) could not be written: "
                    f"{', '.join(failed[:5])}{' …' if len(failed) > 5 else ''}")
    return {"written": written, "failed": failed}


# ── what is cached, and releasing it ─────────────────────────────────────────

def card_preview_bytes(trip_root, trip_id, card_id, data=None) -> int:
    data = data if data is not None else load(trip_root)
    folder = preview_folder(trip_id)
    total = 0
    for pic in data["pictures"].values():
        if pic.get("card") == card_id and pic.get("preview"):
            try:
                total += (folder / pic["preview"]).stat().st_size
            except OSError:
                pass
    return total


def cards(trip_root, trip_id) -> list[dict]:
    """One line per catalogued card: {"id", "label", "pictures", "previews",
    "bytes", "days", "last_read"}."""
    data = load(trip_root)
    folder = preview_folder(trip_id)
    out = []
    for card_id, info in data["cards"].items():
        pics = [p for p in data["pictures"].values() if p.get("card") == card_id]
        n_prev = size = 0
        for p in pics:
            if p.get("preview"):
                try:
                    size += (folder / p["preview"]).stat().st_size
                    n_prev += 1
                except OSError:
                    pass
        out.append({"id": card_id, "label": info.get("label", ""),
                    "pictures": len(pics), "previews": n_prev, "bytes": size,
                    "days": sorted({p.get("day", "") for p in pics} - {""}),
                    "last_read": info.get("last_read", "")})
    return out


def release_card(trip_root, trip_id, card_id, log=None) -> tuple[int, int]:
    """Remove the previews of one card from the cache. The catalogue keeps its
    pictures (with no preview): it still knows what is on that card.
    Returns (previews removed, bytes freed)."""
    log = log or logger
    data = load(trip_root)
    folder = preview_folder(trip_id)
    n = freed = 0
    for pic in data["pictures"].values():
        if pic.get("card") != card_id or not pic.get("preview"):
            continue
        path = folder / pic["preview"]
        try:
            size = path.stat().st_size
            path.unlink()
            n += 1
            freed += size
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning(f"Could not remove the preview {path}: {e}")
            continue
        pic["preview"] = ""
    save(trip_root, data)
    log.info(f"Released card {card_id}: {n} preview(s), {freed / 1e6:.0f} MB.")
    return n, freed


# ── the open trip's pictures that wait on a card (step 4) ────────────────────

def trip_id_of(trip_root) -> str:
    """The id a trip's previews are filed under: trip.ini's trip_id, else the
    trip folder's name."""
    try:
        from utils.trip_config import read_trip_ini
        return (read_trip_ini(str(trip_root)) or {}).get("trip_id") or Path(trip_root).name
    except Exception:
        return Path(trip_root).name


def open_trip():
    """(trip data folder, trip id, trip pictures folder) of the open trip, or
    (None, None, None). The trip id is the one the previews are filed under."""
    try:
        from utils.config import _config
        trip_root = _config.get("trip", "tripbiotadatabase", fallback="").strip()
        if not trip_root:
            return None, None, None
        from utils.trip_identity import resolve_trip_picture_root
        trip_id = trip_id_of(trip_root)
        pics = resolve_trip_picture_root(trip_root, kind="trip",
                                         active_picturedirectory="") or ""
        return trip_root, trip_id, (Path(pics) if pics else None)
    except Exception as e:
        logger.debug(f"No open trip for the card catalogue: {e}")
        return None, None, None


def _same(a, b) -> bool:
    return os.path.normcase(os.path.normpath(str(a))) == \
        os.path.normcase(os.path.normpath(str(b)))


def waiting_in(day_dir, trip=None) -> dict:
    """{xmp Path: info} for the pictures of `day_dir` whose XMP is here and whose
    RAW is still on a card: info = {"preview": Path | None (None once the card
    is released), "card": the card's name, "card_file": Path on the card as
    read, "size": bytes}. {} outside the open trip or with no catalogue.
    `trip` = open_trip()'s answer, for a caller that has it."""
    trip_root, trip_id, pics = trip or open_trip()
    if not trip_root or pics is None:
        return {}
    try:
        data = load(trip_root)
    except Exception as e:
        logger.warning(f"The record of kept cards cannot be read: {e}")
        return {}
    if not data["pictures"]:
        return {}
    folder = preview_folder(trip_id)
    states = _on_card_states()
    out = {}
    for pic in data["pictures"].values():
        rel = pic.get("xmp")
        if not rel or pic.get("state", CATALOGUED) not in states:
            continue                       # copied (or left there, and hidden)
        xmp = pics / rel
        if not _same(xmp.parent, day_dir) or not xmp.exists():
            continue
        if pic.get("target") and (xmp.parent / pic["target"]).exists():
            continue                       # the RAW arrived: an ordinary picture
        card = data["cards"].get(pic.get("card", ""), {})
        path = pic.get("path") or ""
        if not path and card.get("source"):
            path = str(Path(card["source"]) / pic.get("folder", "") / pic["name"])
        prev = folder / pic["preview"] if pic.get("preview") else None
        out[xmp] = {"preview": prev if prev is not None and prev.exists() else None,
                    "af": pic.get("af"), "taken": pic.get("taken", ""),
                    "card": card_label(data, pic.get("card", "")),
                    "card_file": Path(path) if path else None,
                    "size": pic.get("size", 0)}
    return out


def ai_pictures(infos: dict) -> list[dict]:
    """The AI's picture dicts (as engine.day_measure.card_batch makes them) for
    pictures still on their card, from waiting_in's infos: each measured on its
    cached preview, with the camera data the catalogue read from its RAW."""
    pics = []
    for info in infos.values():
        prev = info.get("preview")
        if prev is None:
            continue                       # released: nothing to look at
        try:
            when = datetime.fromisoformat(info["taken"]) if info.get("taken") else None
            size = prev.stat().st_size
        except (ValueError, OSError):
            continue
        pics.append({"key": str(prev), "upn": str(prev), "src": prev, "time": when,
                     "stars": 0, "label": "", "jpg": False, "bytes": size,
                     "af": info.get("af"), "card_raw": card_file_if_in(info)})
    pics.sort(key=lambda p: (p["time"] or datetime.min, p["key"]))
    return pics


def card_file_if_in(info) -> Path | None:
    """The picture's RAW on its card when that card is in the computer (same
    place, same size), else None. Only ever READ: never write to it."""
    path = info.get("card_file")
    try:
        if path is not None and path.is_file() and path.stat().st_size == info.get("size"):
            return path
    except OSError:
        pass
    return None


# ── copy the keepers (step 5) ────────────────────────────────────────────────

_LABEL_ATTR = re.compile(r'xmp:Label\s*=\s*["\']([^"\']*)["\']')
_LABEL_ELEM = re.compile(r'<xmp:Label>([^<]*)</xmp:Label>')


def _labels(xmps) -> dict[str, str]:
    """{normcase path: XMP:Label}. An XMP is a small text file: the label is read
    from it directly (0.1 s for thousands, where ExifTool took 8 s). Only a file
    that mentions a Label in another form goes to ExifTool, in one run."""
    out: dict[str, str] = {}
    odd = []
    for x in xmps:
        key = os.path.normcase(os.path.normpath(str(x)))
        try:
            text = Path(x).read_text(encoding="utf-8", errors="replace")
        except OSError:
            out[key] = ""
            continue
        m = _LABEL_ATTR.search(text) or _LABEL_ELEM.search(text)
        if m:
            out[key] = m.group(1).strip()
        elif "Label" in text:
            odd.append(x)
        else:
            out[key] = ""
    if odd:
        from engine.exif_writer import run_exiftool_files
        res = run_exiftool_files(["-j", "-XMP:Label"], [str(x) for x in odd])
        try:
            rows = json.loads(res.stdout or "[]")
        except ValueError:
            rows = []
        for r in rows:
            out[os.path.normcase(os.path.normpath(r.get("SourceFile", "")))] = \
                str(r.get("Label", "") or "")
    return out


def _card_prefix(data: dict, card_id: str) -> str:
    """The name prefix a read of this card used, from one of its RAWs' targets
    ("2026 Kreta - P1.ORF" for P1.ORF → "2026 Kreta - "). For a JPG catalogued
    before its target was recorded."""
    for pic in data["pictures"].values():
        t, n = pic.get("target", ""), pic.get("name", "")
        if pic.get("card") == card_id and n and t.lower().endswith(n.lower()):
            return t[:len(t) - len(n)]
    return ""


def card_label(data: dict, card_id: str) -> str:
    """The name a person knows the card by: its label, else "card <serial>".
    When another card of this trip has the same label (a Mac calls every camera
    card "Untitled"), the serial is added to tell them apart."""
    info = data["cards"].get(card_id, {})
    label, serial = info.get("label"), info.get("serial")
    if not label:
        return f"card {serial}" if serial else card_id
    if serial and any(other.get("label") == label
                      for c, other in data["cards"].items() if c != card_id):
        return f"{label} {serial}"
    return label


def _pending(data: dict, pics: Path, card_id=None, days=None):
    """The catalogued pictures still to copy (of one card / some days, or all):
    ([(key, pic, xmp or None, target in the trip)], [key already in its day
    folder, same size]). A RAW is copied next to its XMP; a JPG, HEIC or video
    has no XMP and nothing to choose, so it goes to its day folder as a plain
    Read would put it."""
    from batch.sv0ReadSDCard import SIDECAR_EXTENSIONS
    from utils.day_folders import day_folder
    todo, here = [], []
    prefixes: dict[str, str] = {}
    states = _on_card_states()
    for key, pic in data["pictures"].items():
        if (pic.get("state", CATALOGUED) not in states
                or (card_id is not None and pic.get("card") != card_id)
                or (days is not None and pic.get("day") not in days)):
            continue
        if pic.get("xmp"):
            if not pic.get("target"):
                continue
            xmp = pics / pic["xmp"]
            if not xmp.exists():
                continue                   # its XMP was removed by hand: not chosen
            target = xmp.parent / pic["target"]
        elif Path(pic.get("name", "")).suffix.lower() in SIDECAR_EXTENSIONS:
            continue                       # a RAW whose XMP was never written
        else:
            name = pic.get("target")
            if not name:
                c = pic.get("card", "")
                if c not in prefixes:
                    prefixes[c] = _card_prefix(data, c)
                name = prefixes[c] + pic["name"]
            xmp = None
            target = (day_folder(pics, pic["day"]) if pic.get("day") else pics) / name
        try:
            if target.exists():
                if target.stat().st_size == pic.get("size"):
                    here.append(key)       # copied before, some other way
                continue                   # a different file has the name: leave it
        except OSError:
            continue
        todo.append((key, pic, xmp, target))
    return todo, here


def _stays(labels: dict, xmp) -> bool:
    """Blue or purple: not copied."""
    return xmp is not None and labels.get(
        os.path.normcase(os.path.normpath(str(xmp))), "").lower() in STAY_LABELS


def keeper_plan(source, days=None, trip=None) -> dict:
    """What copying the keepers of the card in `source` would do, for its
    pictures still on the card (of `days`, or all): {"card", "label",
    "copy": [(key, card file, target in the trip)], "stay": [key] (blue or
    purple: not copied; one that stayed before and has another colour now IS),
    "missing": [key] (not found on this card), "here": [key] (already in its
    day folder, same size), "days": [day]}.
    A picture is found on the card by name + size, wherever it now sits."""
    from batch.sv0ReadSDCard import scan_source
    trip_root, trip_id, pics = trip or open_trip()
    if not trip_root or pics is None:
        raise ValueError("No trip is open.")
    settle_cards(trip_root, [volume_root(source)])
    data = load(trip_root)
    card_id = resolve_card(data, card_identity(source))
    plan = {"card": card_id, "label": card_label(data, card_id),
            "copy": [], "stay": [], "missing": [], "here": [], "days": []}
    todo, plan["here"] = _pending(data, pics, card_id, days)
    if not todo:
        return plan
    files, _ = scan_source(source)
    on_card = {}
    for f in files:
        try:
            on_card[(f.name, f.stat().st_size)] = f
        except OSError:
            pass
    labels = _labels([x for _, _, x, _ in todo if x is not None])
    for key, pic, xmp, target in todo:
        if _stays(labels, xmp):
            plan["stay"].append(key)
            continue
        f = on_card.get((pic["name"], pic["size"]))
        if f is None:
            plan["missing"].append(key)
            continue
        plan["copy"].append((key, f, target))
    plan["days"] = sorted({data["pictures"][k]["day"] for k, _, _ in plan["copy"]}
                          | {data["pictures"][k]["day"] for k in plan["stay"]})
    return plan


def waiting_days(trip=None) -> list[dict]:
    """One row per day and card with pictures on the card: {"day", "card",
    "label", "keepers", "stay"} (stay: blue or purple), by day. Reads the colour
    labels of their XMPs. A day whose pictures all stayed on the card before and
    are still blue or purple has nothing to do and no row. The card need not be in."""
    trip_root, _trip_id, pics = trip or open_trip()
    if not trip_root or pics is None:
        return []
    data = load(trip_root)
    todo, _here = _pending(data, pics)
    labels = _labels([x for _, _, x, _ in todo if x is not None])
    rows: dict[tuple, dict] = {}
    for _key, pic, xmp, _target in todo:
        k = (pic.get("day", ""), pic.get("card", ""))
        row = rows.setdefault(k, {"day": k[0], "card": k[1],
                                  "label": card_label(data, k[1]),
                                  "keepers": 0, "stay": 0, "new": 0})
        row["stay" if _stays(labels, xmp) else "keepers"] += 1
        if pic.get("state", CATALOGUED) == CATALOGUED:
            row["new"] += 1
    return [{k: v for k, v in rows[k].items() if k != "new"} for k in sorted(rows)
            if rows[k]["keepers"] or rows[k]["new"]]


def day_overview(trip_root) -> dict[str, dict]:
    """{day: {"waiting": n, "stayed": n, "done": n, "cards": [names]}} from the
    catalogue alone (no disk, no ExifTool) — for the trip overview's column.
    "waiting": not decided yet; "stayed": blue or purple, left on its card
    (it can still come back); "done": copied. "cards": those with pictures on."""
    try:
        data = load(trip_root)
    except Exception:
        return {}
    return _overview(data)


def card_day_overview(trip_root, source) -> dict[str, dict]:
    """day_overview, for the pictures of the card in `source` only — what the
    Read card window shows per day, so it tells the same story as the trip
    overview. {} when this card was never catalogued in the trip."""
    try:
        settle_cards(trip_root, [volume_root(source)])
        data = load(trip_root)
        card_id = resolve_card(data, card_identity(source))
    except Exception:
        return {}
    return _overview(data, card_id) if card_id else {}


def _overview(data: dict, card_id: str | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for pic in data["pictures"].values():
        day = pic.get("day")
        if not day or (card_id is not None and pic.get("card") != card_id):
            continue
        d = out.setdefault(day, {"waiting": 0, "stayed": 0, "done": 0, "cards": []})
        state = pic.get("state", CATALOGUED)
        if state in ON_CARD:
            d["waiting" if state == CATALOGUED else "stayed"] += 1
            name = card_label(data, pic.get("card", ""))
            if name not in d["cards"]:
                d["cards"].append(name)
        else:
            d["done"] += 1
    return out


# ── every card, every trip (Settings ▸ Cards) ───────────────────────────────

def _folder_size(folder: Path) -> tuple[int, int]:
    n = size = 0
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.is_file():
                    n += 1
                    size += e.stat().st_size
    except OSError:
        pass
    return n, size


def all_cards(trips_root=None, extra_trips=(), roots=None) -> list[dict]:
    """One row per card of every trip with a card record (the trips under
    `trips_root`, plus `extra_trips`), and one per preview folder whose trip is
    gone: {"trip_root" (None when gone), "trip_id", "trip", "card", "label",
    "pictures", "waiting", "stayed", "copied", "previews", "bytes", "first_day",
    "last_day", "last_read", "where" (Path or None), "offline"}.

    "offline" (rows without a trip only) names the drive of `trips_root` when
    that drive is not attached: then those trips are not gone, only out of
    reach, and their previews must not be offered for release (2026-12-22)."""
    from utils.drives import missing_drive
    offline = missing_drive(trips_root) if trips_root else ""
    trips: list[Path] = []
    if trips_root and Path(trips_root).is_dir():
        try:
            trips = [d for d in Path(trips_root).iterdir()
                     if d.is_dir() and (d / CATALOGUE_REL).exists()]
        except OSError:
            trips = []
    for t in extra_trips:
        if t and (Path(t) / CATALOGUE_REL).exists() and \
                not any(_same(t, x) for x in trips):
            trips.append(Path(t))
    rows, known = [], set()
    for tr in sorted(trips, key=lambda p: p.name.lower()):
        try:
            settle_cards(tr, roots)
            data = load(tr)
        except Exception as e:
            logger.warning(f"The card record of {tr.name} cannot be read: {e}")
            continue
        trip_id = trip_id_of(tr)
        known.add(trip_id)
        folder = preview_folder(trip_id)
        for card_id, info in data["cards"].items():
            pics = [p for p in data["pictures"].values() if p.get("card") == card_id]
            if not pics:
                continue
            states = [p.get("state", CATALOGUED) for p in pics]
            n_prev = size = 0
            for p in pics:
                if p.get("preview"):
                    try:
                        size += (folder / p["preview"]).stat().st_size
                        n_prev += 1
                    except OSError:
                        pass
            days = sorted({p.get("day", "") for p in pics} - {""})
            waiting = states.count(CATALOGUED)
            stayed = states.count(STAYED)
            rows.append({
                "trip_root": tr, "trip_id": trip_id, "trip": tr.name, "card": card_id,
                "label": card_label(data, card_id), "pictures": len(pics),
                "waiting": waiting, "stayed": stayed, "copied": states.count(COPIED),
                "previews": n_prev, "bytes": size,
                "first_day": days[0] if days else "", "last_day": days[-1] if days else "",
                "last_read": info.get("last_read", ""),
                "where": card_source(data, card_id, roots) if (waiting or stayed) else None})
    try:
        gone = [d for d in preview_root().iterdir() if d.is_dir() and d.name not in known]
    except OSError:
        gone = []
    for d in sorted(gone):
        n, size = _folder_size(d)
        if n:
            rows.append({"trip_root": None, "trip_id": d.name, "trip": d.name, "card": "",
                         "label": "", "pictures": 0, "waiting": 0, "stayed": 0,
                         "copied": 0, "previews": n, "bytes": size, "first_day": "",
                         "last_day": "", "last_read": "", "where": None,
                         "offline": offline})
    return rows


def release_gone_trip(trip_id: str, log=None) -> tuple[int, int]:
    """Remove the previews of a trip that no longer has a card record (the trip
    was deleted or moved): its folder in the preview cache, nothing else.
    Returns (previews removed, bytes freed)."""
    import shutil
    log = log or logger
    folder = preview_folder(trip_id)
    if not trip_id or folder.parent != preview_root() or not folder.is_dir():
        return 0, 0
    from utils.config import get_trips_root
    from utils.drives import missing_drive
    drive = missing_drive(get_trips_root())
    if drive:                 # not gone: its trip may be on that drive
        log.warning(f"Not released: the trips are on the drive {drive}, which is "
                    f"not attached, so this trip may still be there.")
        return 0, 0
    n, size = _folder_size(folder)
    shutil.rmtree(folder, ignore_errors=True)
    log.info(f"Released the card previews of {trip_id}: {n} preview(s), {size / 1e6:.0f} MB.")
    return n, size


# ── where is that card now? ──────────────────────────────────────────────────

def mounted_roots() -> list[Path]:
    """The volumes a card could be in: removable and local drives on Windows
    (never network drives: asking a lost one hangs), /Volumes on macOS,
    /media and /run/media on Linux."""
    roots: list[Path] = []
    try:
        if sys.platform.startswith("win"):
            import ctypes
            k32 = ctypes.windll.kernel32
            mask = k32.GetLogicalDrives()
            for i in range(26):
                if mask & (1 << i):
                    root = f"{chr(65 + i)}:\\"
                    if k32.GetDriveTypeW(ctypes.c_wchar_p(root)) in (2, 3):
                        roots.append(Path(root))
        else:
            bases = [Path("/Volumes")] if sys.platform == "darwin" else [
                *Path("/media").glob("*"), *Path("/run/media").glob("*")]
            for b in bases:
                if b.is_dir():
                    roots += [v for v in b.iterdir() if v.is_dir()]
    except Exception as e:
        logger.debug(f"Cannot list the volumes: {e}")
    return roots


def card_source(data: dict, card_id: str, roots=None) -> Path | None:
    """Where the card is now, or None when it is not in. Found by its serial,
    under whatever drive letter it has today, at the folder it was read from
    (its root when that folder is not there). A card without a serial (Linux,
    a plain folder) only where it was read from."""
    info = data["cards"].get(card_id)
    if not info:
        return None
    src = Path(info["source"]) if info.get("source") else None
    serial = info.get("serial")
    if not serial:
        try:
            if src is not None and src.is_dir() and \
                    resolve_card(data, card_identity(src)) == card_id:
                return src
        except OSError:
            pass
        return None
    home = volume_root(src) if src is not None else None
    cands = ([home] if home is not None else []) + \
        list(roots if roots is not None else mounted_roots())
    seen = set()
    for root in cands:
        key = os.path.normcase(str(root))
        if key in seen:
            continue
        seen.add(key)
        try:
            if card_identity(root).get("serial") != serial:
                continue
        except Exception:
            continue
        if src is not None:
            again = root / src.relative_to(home)
            if again.is_dir():
                return again
        return root
    return None


def card_sources(trip_root, roots=None) -> dict[str, Path | None]:
    """{card id: where it is now, or None} for every card with a picture still
    to copy."""
    data = load(trip_root)
    wanted = {p.get("card") for p in data["pictures"].values()
              if p.get("state", CATALOGUED) in ON_CARD}
    if roots is None and any(data["cards"].get(c, {}).get("serial") for c in wanted):
        roots = mounted_roots()
    return {c: card_source(data, c, roots) for c in sorted(wanted - {None})}


def copy_keepers(plan: dict, trip=None, log=None, progress=None,
                 should_cancel=None) -> dict:
    """Copy plan["copy"] — each RAW next to its XMP, verified, never over an
    existing file (batch.sv0ReadSDCard.copy_known_files) — and record it: the
    copied ones "copied", plan["stay"] "stayed" (they exist only on the card;
    another colour and a next copy bring them in). Returns copy_known_files' summary plus "stayed", "missing"
    and "moved_name": [card names that landed under another name than their
    XMP's, because a different file had that name — said, never hidden]."""
    from batch.sv0ReadSDCard import copy_known_files
    log = log or logger
    trip_root, _trip_id, _pics = trip or open_trip()
    pairs = [(f, target) for _, f, target in plan["copy"]]
    summary = copy_known_files(pairs, logger=log, progress=progress,
                               should_cancel=should_cancel)
    landed = [Path(t) for t in summary.get("targets", [])]
    landed_keys = {os.path.normcase(os.path.normpath(str(t))) for t in landed}
    planned = {os.path.normcase(os.path.normpath(str(t))) for _, _, t in plan["copy"]}
    data = load(trip_root)
    moved = []
    for key, f, target in plan["copy"]:
        pic = data["pictures"].get(key)
        if pic is None:
            continue
        if os.path.normcase(os.path.normpath(str(target))) in landed_keys:
            pic["state"] = COPIED
            continue
        # Not at its name: a different file had it, so the copy took the next
        # free one ("… B.ORF"). It IS in the trip — recorded, and said.
        other = [t for t in landed if t.parent == target.parent
                 and os.path.normcase(os.path.normpath(str(t))) not in planned
                 and t.suffix.lower() == target.suffix.lower()
                 and t.stem.lower().startswith(target.stem.lower() + " ")]
        if other:
            pic["state"] = COPIED
            pic["landed_as"] = other[0].name
            moved.append(f.name)
    for key in plan.get("here", []):
        if key in data["pictures"]:
            data["pictures"][key]["state"] = COPIED
    cancelled = bool(should_cancel and should_cancel())
    if not cancelled:
        for key in plan["stay"]:
            if key in data["pictures"]:
                data["pictures"][key]["state"] = STAYED
    save(trip_root, data)
    summary["stayed"] = 0 if cancelled else len(plan["stay"])
    summary["missing"] = len(plan["missing"])
    summary["moved_name"] = moved
    if moved:
        log.warning(f"⚠ {len(moved)} picture(s) landed under another name than their "
                    f"XMP, because a different file already had the name: "
                    f"{', '.join(moved[:5])}{' …' if len(moved) > 5 else ''}")
    log.info(f"Copied the keepers of card {plan['card']}: {summary['copied']} copied, "
             f"{summary['skipped']} already there, {summary['stayed']} blue or purple stayed on "
             f"the card, {summary['missing']} not found on it, {summary['failed']} failed.")
    return summary
