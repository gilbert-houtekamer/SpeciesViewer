"""Choose before copying, step 1: which picture is on which card, and a preview of each.

ONE JOB: record the ticked days' pictures of a card in the trip's
``admin/card_catalogue.json`` and keep a preview of each in a cache, so the
pictures can be looked at (later: culled) with the card out. Release the
previews of a card by hand. See docs/plans/cull_on_card_plan.md.

INVARIANTS
- Nothing is written to the card, and nothing into the trip's picture folders.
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

# [cardcatalogue] preview_size in the machine config: "full" (default) or "half".
FULL_EDGE = 3200
HALF_EDGE = 1600
QUALITY = 85

CATALOGUED = "catalogued"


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
            parts = p.parts
            # /Volumes/NAME (macOS), /media/<user>/NAME or /run/media/<user>/NAME (Linux)
            for i, part in enumerate(parts):
                if part == "Volumes" and i + 1 < len(parts):
                    label = parts[i + 1]
                    break
                if part == "media" and i + 2 < len(parts):
                    label = parts[i + 2]
                    break
    except Exception as e:
        logger.debug(f"No volume information for {p}: {e}")
    # No label (a card the camera formatted without one): "card 3037-6638", not
    # the folder's name — "100OMSYS" read as if it were the card's.
    name = label or ("card" if serial else (p.name or "card"))
    card_id = f"{name} {serial}" if serial else name
    return {"id": card_id, "label": label, "serial": serial}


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
    """3200 (full, the default) or 1600 (half: a quarter of the pixels)."""
    try:
        from utils.config import _config
        size = _config.get("cardcatalogue", "preview_size", fallback="full")
    except Exception:
        size = "full"
    return HALF_EDGE if size.strip().lower() == "half" else FULL_EDGE


def preview_root() -> Path:
    from utils.cache_paths import cache_root
    return cache_root("cardpreview")


def preview_folder(trip_id: str) -> Path:
    return preview_root() / re.sub(r"[^\w .-]", "_", trip_id or "trip")


def _shrink(im, max_edge: int) -> bytes:
    from io import BytesIO
    from PIL import Image
    im = im.convert("RGB")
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
        data = pe.extract_preview_bytes(src) or pe.decode_preview_jpeg(src, max_edge, QUALITY)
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
                   dates_progress=None) -> dict:
    """Record the pictures of `days` (from scan_days' files_by_day) in the trip's
    catalogue and make their previews. A picture already catalogued with its
    preview in place is not done again, so cataloguing a card twice is harmless.

    dates_progress(done, total) while the capture times are read (the first,
    quieter part); progress(done, total, name) after each preview. Returns a summary:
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
    data = load(trip_root)
    if card["serial"]:
        # The same card under another name (relabelled, or named before the
        # label rule changed): the serial says it is the one already known.
        for known, info in data["cards"].items():
            if info.get("serial") == card["serial"]:
                card["id"] = known
                break
    now = datetime.now().isoformat(timespec="seconds")
    entry = data["cards"].setdefault(card["id"], {"label": card["label"],
                                                  "serial": card["serial"],
                                                  "first_read": now})
    entry["last_read"] = now
    entry["source"] = str(source)

    log.info(f"Cataloguing {len(files)} picture(s) of card {card['id']} "
             f"(previews at {edge} px) into {catalogue_path(trip_root)}")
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
                    "folder": on_card.replace("\\", "/")})
        dest = folder / f"{key}.jpg"
        if dest.exists():
            pic["preview"] = dest.name
        else:
            todo.append((f, key, dest))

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
    summary = {"card": card["id"], "label": card["label"], "pictures": len(files),
               "new": new, "previews": made, "no_preview": no_preview,
               "bytes": made_bytes, "card_bytes": card_preview_bytes(trip_root, trip_id,
                                                                    card["id"], data),
               "edge": edge}
    log.info(f"Catalogued card {card['id']}: {len(files)} picture(s), {new} new, "
             f"{made} preview(s) made ({made_bytes / 1e6:.0f} MB), "
             f"{no_preview} without a preview.")
    return summary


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
