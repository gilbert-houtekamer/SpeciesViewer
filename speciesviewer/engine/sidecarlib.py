"""Transfer crop and exposure between DxO DOP and Lightroom XMP sidecar files."""

import glob
import json
import os
import re
import xml.etree.ElementTree as ET
import logging
from datetime import datetime, timezone
from pathlib import Path

from engine.crop_geometry import angle_of, from_adobe, same, to_adobe, with_angle

logger = logging.getLogger("speciesviewer")

# XMP namespaces
NS = {
    'x': 'adobe:ns:meta/',
    'rdf': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
    'crs': 'http://ns.adobe.com/camera-raw-settings/1.0/',
}
for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)


def _dop_now():
    """PhotoLab's timestamp format: ISO 8601 in UTC with 7 fractional digits and a
    trailing Z (.NET 100-ns ticks), e.g. "2026-09-24T18:50:08.7117131Z". UTC, not
    local — the Z means it, and a local stamp would read two hours in the future."""
    dt = datetime.now(timezone.utc)
    return f"{dt:%Y-%m-%dT%H:%M:%S}.{dt.microsecond:06d}0Z"


def _touch_dop_stamps(text):
    """Declare, inside the .dop, that we just changed it — WITHOUT this, PhotoLab
    ignores what we wrote.

    PhotoLab is database-first: the .dop is an interchange file, its catalogue is
    the live store. Before adopting item-level metadata from a sidecar (ColorLabel,
    Rating — the fields beside `Name`) it asks whether the sidecar's record is newer
    than its own, and it asks the FILE, not the filesystem. We were changing the
    value and leaving `ModificationDate` at whatever PhotoLab last wrote, so PL
    compared it against its database, found them equal, concluded there was nothing
    to import, and dropped the item — the crop travelling with it.

    Confirmed live (2026-09-24): adding an hour to the stamp by hand made PhotoLab
    pick up a colour it had ignored, and an explicit "Load corrections from DOP",
    which bypasses the check, showed the colour was written correctly all along.

    Two stamps, both true when we write: `Date` at Sidecar level (when this file was
    written) and the item's `ModificationDate` (when this record changed). Only the
    FIRST of each is touched, matching every other writer here — a .dop holds one
    item in practice (0 of 7068 real files carry a second ColorLabel or Rating), and
    if one ever held two, advancing the stamp of an item we did not edit would be a
    lie. `CreationDate` is the picture's and is never touched."""
    now = _dop_now()
    text, _ = re.subn(r'^(\s*Date\s*=\s*)"[^"]*"', rf'\g<1>"{now}"', text,
                      count=1, flags=re.M)
    text, _ = re.subn(r'(\bModificationDate\s*=\s*)"[^"]*"', rf'\g<1>"{now}"', text,
                      count=1)
    return text


def _dop_switch(key, block, rest) -> bool:
    """Is `key` (CropActive, ...) on? PhotoLab writes into Overrides only what differs
    from its Base, so a switch that is missing there has the Base's value. Read as
    "off", a crop PhotoLab had saved itself counted as removed there, and went from
    the .xmp too (PhotoLab 10, 30 Dec 2026)."""
    m = (re.search(rf'\b{key}\s*=\s*(true|false)', block)
         or re.search(rf'\b{key}\s*=\s*(true|false)', rest))
    return bool(m) and m.group(1) == "true"


def read_dop_overrides(dop_path):
    """Read crop and exposure from DOP Overrides section. A crop of a turned picture
    carries its "angle" (engine.crop_geometry). The values must stand in Overrides
    itself; only their on/off switch may come from Base (_dop_switch)."""
    with open(dop_path, "r", encoding="utf-8") as f:
        text = f.read()

    result = {"exposure": None, "crop": None, "mtime": os.path.getmtime(dop_path)}

    # Find Overrides block — find opening brace, then match balanced braces
    start = text.find('Overrides')
    if start == -1:
        return result
    brace_start = text.index('{', start)
    depth = 0
    brace_end = brace_start
    for i in range(brace_start, len(text)):
        if text[i] == '{': depth += 1
        elif text[i] == '}': depth -= 1
        if depth == 0:
            brace_end = i
            break
    block = text[brace_start+1:brace_end]
    rest = text[:start]                 # Base stands before Overrides

    # Exposure
    em = re.search(r'ExposureBias\s*=\s*(-?[\d.]+)', block)
    if em and _dop_switch("ExposureActive", block, rest):
        result["exposure"] = float(em.group(1))

    # Crop
    cm = re.search(r'CropRect\s*=\s*\{\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', block)
    if cm and _dop_switch("CropActive", block, rest):
        left, top, width, height = [float(cm.group(i)) for i in range(1, 5)]
        result["crop"] = {"left": left, "top": top, "width": width, "height": height}

        # Horizon correction, clockwise positive: the rectangle lies on the turned
        # picture. Without a crop of its own (PhotoLab's automatic one) it is not read.
        hv = re.search(r'KeystoningHorizon\s*=\s*(-?[\d.]+)', block)
        if hv and _dop_switch("KeystoningHorizonActive", block, rest):
            result["crop"] = with_angle(result["crop"], float(hv.group(1)))

    return result


def read_xmp_edits(xmp_path):
    """Read crop and exposure from the XMP crs: fields.

    ⚠ A PhotoLab / exiftool XMP splits its metadata across MANY rdf:Description
    blocks (one per namespace group) — the crs: crop is often NOT in the first.
    Reading only the first block (as this did) silently missed the crop, so the
    grid showed a stale cached thumbnail while the large view opened uncropped.
    Search EVERY rdf:Description, and accept the value as an attribute OR a child
    element (PhotoLab writes elements, our own writer writes attributes)."""
    tree = ET.parse(xmp_path)
    return _xmp_edits_from(tree.findall('.//rdf:Description', NS),
                           os.path.getmtime(xmp_path), xmp_path)


def stands_upright(raw_path) -> bool:
    """Was the camera held upright? As the .xmp tells; False when nothing does."""
    xmp = existing_xmp(raw_path)
    try:
        descs = ET.parse(xmp).findall('.//rdf:Description', NS) if xmp else []
    except (OSError, ET.ParseError):
        return False
    key = "{http://ns.adobe.com/tiff/1.0/}Orientation"
    values = [d.get(key) or d.findtext(key) for d in descs]
    return next((v for v in values if v), "1").strip() in ("5", "6", "7", "8")


def _picture_frame(xmp_path, descs):
    """(width, height, orientation) of the picture an .xmp belongs to, width and
    height UPRIGHT; None when nothing tells. Only a turned crop needs it: from the
    .xmp itself, else from the RAW beside it."""
    def val(ns, name):
        key = f'{{{ns}}}{name}'
        for d in descs:
            v = d.get(key)
            if v is None:
                el = d.find(key)
                v = el.text if el is not None else None
            if v:
                try:
                    return int(float(v))
                except ValueError:
                    pass
        return 0
    exif, tiff = "http://ns.adobe.com/exif/1.0/", "http://ns.adobe.com/tiff/1.0/"
    w, h = val(exif, "PixelXDimension"), val(exif, "PixelYDimension")
    if not (w and h):
        w, h = val(tiff, "ImageWidth"), val(tiff, "ImageLength")
    orientation = val(tiff, "Orientation")
    if not (w and h and orientation):
        rw, rh, ro = _raw_frame(xmp_path)
        if not (w and h):
            w, h = rw, rh
        orientation = orientation or ro or 1
    if not (w and h):
        return None
    if orientation in (5, 6, 7, 8):
        w, h = min(w, h), max(w, h)
    return w, h, orientation


def _raw_frame(xmp_path):
    """(width, height, orientation) as the RAW beside an .xmp says; zeros if not."""
    from utils.raw_extensions import RAW
    p = Path(str(xmp_path))
    raw = next((c for c in p.parent.glob(glob.escape(p.stem) + ".*")
                if c.suffix.lower() in RAW), None)
    if raw is None:
        return 0, 0, 0
    from engine.exif_writer import run_exiftool_files_parallel
    try:
        out = run_exiftool_files_parallel(
            ["-j", "-n", "-ExifImageWidth", "-ExifImageHeight", "-ImageWidth",
             "-ImageHeight", "-Orientation"], [str(raw)])
        d = json.loads(out[0].stdout)[0]
        w, h = d.get("ExifImageWidth"), d.get("ExifImageHeight")
        if not (w and h):
            w, h = d.get("ImageWidth"), d.get("ImageHeight")
        return int(w or 0), int(h or 0), int(d.get("Orientation") or 1)
    except Exception as e:
        logger.warning(f"Could not read the picture size of {raw.name}: {e}")
        return 0, 0, 0


def _turned_crop(x, angle, xmp_path, descs):
    """A turned crop from the .xmp: `x` = {left, top, width, height} as the numbers
    stand there, `angle` in Lightroom's sense.

    Lightroom's numbers are corners in the unturned picture. But up to 0.6.4b2
    SpeciesViewer copied PhotoLab's numbers into the .xmp as they were: when the
    .dop says the same numbers, they are PhotoLab's and mean what they mean there.
    The same inside a HEIC or PNG (`xmp_path` None): only we write those."""
    plain = with_angle(x, -angle)
    if xmp_path is None:
        return plain
    p = Path(str(xmp_path))
    for dop in p.parent.glob(glob.escape(p.stem) + ".*.dop"):
        try:
            if same(read_dop_overrides(str(dop))["crop"], plain):
                return plain
        except Exception as e:
            logger.debug(f"_turned_crop: {dop.name}: {e}")
    frame = _picture_frame(xmp_path, descs)
    if frame is None:
        logger.warning(f"{p.name}: the size of the picture is unknown, so its turned "
                       f"crop may be a little off.")
        return plain
    return from_adobe(x["left"], x["top"], x["left"] + x["width"],
                      x["top"] + x["height"], angle, *frame) or plain


_IN_FILE_EDITS = {}   # (path, mtime_ns, size) -> edits; a file changes -> new key


def read_xmp_edits_in_file(path):
    """crop / exposure from the XMP packet INSIDE a file — a HEIC or PNG,
    whose metadata lives in the file itself, not in a .xmp beside it (a .xmp next
    to a HEIC is a stray from an early ingest and is never the truth).

    Reads the packet straight out of the bytes rather than spawning exiftool:
    a grid asks for every HEIC card, and one exiftool run per card is seconds.
    Cached per file version, so repaints are free. Nothing readable -> no edits."""
    empty = {"exposure": None, "crop": None, "mtime": None}
    try:
        st = os.stat(path)
    except OSError:
        return empty
    key = (str(path), st.st_mtime_ns, st.st_size)
    hit = _IN_FILE_EDITS.get(key)
    if hit is not None:
        return hit
    result = empty
    try:
        with open(path, "rb") as f:
            data = f.read()
        s = data.find(b"<x:xmpmeta")
        e = data.find(b"</x:xmpmeta>", s) if s >= 0 else -1
        if s >= 0 and e > s:
            root = ET.fromstring(data[s:e + len(b"</x:xmpmeta>")])
            result = _xmp_edits_from(root.findall('.//rdf:Description', NS),
                                     st.st_mtime)
    except (OSError, ET.ParseError) as ex:
        logger.debug(f"read_xmp_edits_in_file: {path}: {ex}")
    _IN_FILE_EDITS[key] = result
    return result


def _xmp_edits_from(descs, mtime, xmp_path=None):
    """The crs: crop/exposure from a list of rdf:Description blocks."""
    result = {"exposure": None, "crop": None, "mtime": mtime}
    if not descs:
        return result

    crs = f'{{{NS["crs"]}}}'

    def _crs_val(name, default=None):
        """First value found for crs:<name> across all Description blocks, taken
        as an attribute or a child element; `default` if nowhere."""
        for d in descs:
            v = d.get(crs + name)
            if v is not None:
                return v
            el = d.find(crs + name)
            if el is not None and el.text is not None:
                return el.text
        return default

    exp = _crs_val('Exposure2012')
    if exp is not None:
        try:
            result["exposure"] = float(exp)
        except ValueError:
            pass

    if _crs_val('HasCrop') == "True":
        def _f(name, default):
            v = _crs_val(name)
            try:
                return float(v) if v is not None else default
            except ValueError:
                return default

        top = _f('CropTop', 0)
        left = _f('CropLeft', 0)
        bottom = _f('CropBottom', 1)
        right = _f('CropRight', 1)
        result["crop"] = {"left": left, "top": top, "width": right - left, "height": bottom - top}

        angle_val = _f('CropAngle', None)
        if angle_val:
            result["crop"] = _turned_crop(result["crop"], angle_val, xmp_path, descs)

    return result


def _adobe_crop(path, crop):
    """The crop as Lightroom's {left, top, right, bottom, angle}; None when a turned
    crop cannot be placed (the size of the picture is nowhere to be found)."""
    if not angle_of(crop) or os.path.splitext(str(path))[1].lower() != ".xmp":
        # Straight, or kept inside a HEIC / PNG: the numbers as they are.
        return {"left": crop["left"], "top": crop["top"],
                "right": crop["left"] + crop["width"],
                "bottom": crop["top"] + crop["height"], "angle": -angle_of(crop)}
    try:
        descs = ET.parse(path).findall('.//rdf:Description', NS)
    except (OSError, ET.ParseError):
        descs = []
    frame = _picture_frame(path, descs)
    return to_adobe(crop, *frame) if frame else None


def write_xmp_edits(xmp_path, exposure=None, crop=None, remove_crop=False):
    """Surgically update exposure and/or crop (with its angle) in an XMP sidecar, THROUGH
    exiftool.

    This used to parse the file with ElementTree and write the tree back, which
    quietly destroyed the sidecar. ElementTree knows nothing about XMP's
    `<?xpacket?>` wrapper, so the rewrite dropped it — and took the `xmp:Label`
    already in the file with it. A wrapper-less sidecar is one exiftool can then
    REFUSE to write ("0 image files updated ... 1 files weren't updated due to
    errors"), so every later colour or rating on that picture went nowhere while
    the CSV recorded it happily. Measured on one trip: 39 sidecars left in that
    state and 184 pictures claiming a colour their .xmp did not have.

    exiftool is the tool that understands this format. It keeps the wrapper, keeps
    every tag it was not asked to change, and reports honestly when it cannot
    write — which the caller now believes (see engine.exif_writer._reports_success).
    One writer per file, as everywhere else in the app.
    """
    args = []
    if exposure is not None:
        args.append(f"-XMP-crs:Exposure2012={exposure:.2f}")

    if crop is not None:
        xc = _adobe_crop(xmp_path, crop)
        if xc is None:
            logger.warning(f"Could not write the turned crop to {xmp_path}: the size "
                           f"of the picture is unknown")
            return False
        args += [
            f"-XMP-crs:CropTop={xc['top']}",
            f"-XMP-crs:CropLeft={xc['left']}",
            f"-XMP-crs:CropBottom={xc['bottom']}",
            f"-XMP-crs:CropRight={xc['right']}",
            f"-XMP-crs:CropAngle={xc['angle'] or 0}",
            "-XMP-crs:CropConstrainToWarp=0",
            "-XMP-crs:CropConstrainToUnitSquare=1",
            "-XMP-crs:HasCrop=True",
        ]

    elif remove_crop:
        args += [f"-XMP-crs:{t}=" for t in ("CropTop", "CropLeft", "CropBottom",
                                            "CropRight", "CropAngle")]
        args.append("-XMP-crs:HasCrop=False")

    if not args:
        return False
    # Never invent a sidecar here: exiftool would happily create one, but which
    # pictures get a sidecar is decided by ensure_xmp/ensure_xmps, not by a crop.
    if not os.path.exists(xmp_path):
        logger.warning(f"No sidecar to patch at {xmp_path}")
        return False

    from engine.exif_writer import exiftool_write
    try:
        exiftool_write(xmp_path, args)
    except Exception as e:
        logger.warning(f"Could not write crop/exposure to {xmp_path}: {e}")
        return False
    return True


FIELDS = ("crop", "exposure")


def _saved_by_lightroom(xmp_path) -> bool:
    """Did an Adobe program write this .xmp last? Its first line names the writer
    (PhotoLab: "XMP Core 5.5.0", ours: "Image::ExifTool")."""
    try:
        with open(xmp_path, "rb") as f:
            return b"Adobe XMP Core" in f.read(400)
    except OSError:
        return False


def _xmp_counts(field, raw_path, xmp_path, x, d) -> bool:
    """The two sidecars hold a different crop / exposure: does the .xmp's count?

    The .dop's counts. SpeciesViewer writes both, and PhotoLab writes only the .dop, so
    a difference means the edit was made there. Checked on 99 pictures with two crops
    against PhotoLab's own JPGs (2026-12-17): the .dop was right in 97. The newer FILE is no
    guide, it was wrong in 25 of them: a star or colour renews the .xmp too. Except:
      * the .dop holds none: PhotoLab made its recipe without knowing our crop —
        unless ours was in that .dop, then it was taken out there (2026-12-18: a
        crop removed in PhotoLab kept showing, and Open in PhotoLab put it back);
      * we held ours back because PhotoLab was running (engine.held_edits);
      * Lightroom saved the .xmp, after the .dop. Its exposure 0 says nothing: it
        writes one into every file."""
    from engine.held_edits import is_held, taken_out
    if d[field] is None:
        return not taken_out(raw_path, field, x[field])
    if x[field] is None:
        return False
    return (is_held(raw_path, field, x[field], d[field])
            or (bool(x[field]) and x["mtime"] > d["mtime"] and _saved_by_lightroom(xmp_path)))


def current_edits(raw_path, xmp_path=None, strict=False) -> dict:
    """{"crop", "exposure"} as they stand for a RAW, from its .xmp and .dop together.
    THE place where the two are weighed; every viewer reads through here. A sidecar
    that cannot be read counts as not there; `strict`: it raises."""
    none = {"crop": None, "exposure": None, "mtime": 0}
    xmp_path = xmp_path or existing_xmp(raw_path)
    dop_path = str(raw_path) + ".dop" if raw_path else ""

    def read(path, reader):
        try:
            return reader(str(path)) if path and os.path.exists(path) else none
        except Exception as e:
            if strict:
                raise
            logger.debug(f"current_edits: cannot read {os.path.basename(str(path))}: {e}")
            return none
    x, d = read(xmp_path, read_xmp_edits), read(dop_path, read_dop_overrides)
    return {f: x[f] if not _edits_differ(x[f], d[f])
            or _xmp_counts(f, raw_path, xmp_path, x, d) else d[f] for f in FIELDS}


def _dop_values(raw_path) -> dict:
    """The .dop's crop / exposure now, for engine.held_edits; {} without a .dop."""
    try:
        return read_dop_overrides(str(raw_path) + ".dop")
    except Exception:
        return {}


def _remember_if_held(raw_path, field, value, before, res) -> None:
    """The .xmp has the edit and the existing .dop does not: remember that."""
    if res["xmp"] and not res["dop"] and before:
        from engine.held_edits import hold
        hold(raw_path, field, value, before[field])


def _dop_block_span(text, start):
    """Return (open_idx, close_idx) of the brace block whose opening '{' is at or
    after `start`, matched with balanced-brace counting. None if unbalanced."""
    open_idx = text.index('{', start)
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return open_idx, i
    return None


def _strip_dop_keys(inner, keys):
    """Remove `Key = value,` entries (scalar OR braced value) for each key in
    `keys` from an Overrides inner-body string, so repeated writes don't duplicate
    them. Everything else (e.g. GridWarpingGrids) is preserved verbatim."""
    for k in keys:
        # Braced value first: `k = { ...balanced... } ,`
        m = re.search(rf'\b{re.escape(k)}\s*=\s*\{{', inner)
        if m:
            span = _dop_block_span(inner, m.start())
            if span:
                end = span[1] + 1
                tail = re.match(r'\s*,', inner[end:])   # eat the trailing comma
                if tail:
                    end += tail.end()
                inner = inner[:m.start()] + inner[end:]
                continue
        # Scalar value: `k = value,`
        inner = re.sub(rf'\b{re.escape(k)}\s*=\s*[^,\n{{}}]*,\s*', '', inner)
    return inner


def write_dop_edits(dop_path, exposure=None, crop=None, denoise=None):
    """Surgically MERGE exposure / crop / denoise into a DOP's Overrides block.

    A turned crop writes PhotoLab's own horizon correction with it. A straight one
    takes a horizon correction out again: its rectangle was drawn on the picture as
    it is, and would lie elsewhere on a turned one.

    `denoise` selects the DxO denoise method (see utils.photolab_denoise):
      None      -> leave denoise untouched;
      ""        -> Standard: write `NoiseActive = true` only (base method stays
                   "standard");
      "<code>"  -> write `NoiseActive = true` + `NoiseRemovalMethod = "<code>"`
                   (e.g. "DeepRaw2RGBv7" = DeepPRIME XD3 in PL9).
    Empty string and None are distinct — hence the `is not None` test below.

    The Overrides block is located by balanced-brace matching (a PhotoLab recipe
    always seeds it with a non-empty GridWarpingGrids block, so the old non-greedy
    regex truncated it at the first inner '},' and corrupted the file). We strip
    only the keys we manage and append fresh ones, leaving everything else intact,
    so the write is idempotent and never mangles a PhotoLab-authored recipe."""
    # newline="" preserves DxO's LF endings; text mode would CRLF-ify every line.
    with open(dop_path, "r", encoding="utf-8", newline="") as f:
        text = f.read()

    key = re.search(r'Overrides\s*=\s*\{', text)
    if not key:
        logger.warning(f"No Overrides section found in {dop_path}")
        return False
    span = _dop_block_span(text, key.start())
    if not span:
        logger.warning(f"Unbalanced Overrides block in {dop_path}; not writing")
        return False
    open_idx, close_idx = span
    inner = text[open_idx + 1:close_idx]

    new_entries = []
    managed = set()

    if exposure is not None:
        new_entries.append(f'ExposureBias = {exposure},')
        new_entries.append('ExposureActive = true,')
        managed |= {'ExposureBias', 'ExposureActive'}

    if crop is not None:
        new_entries.append('CropAuto = false,')
        new_entries.append('CropActive = true,')
        # Plain decimals: a very small number would otherwise become "5e-05".
        rect = "".join(f"{max(0.0, float(crop[k])):.12f},\n"
                       for k in ("left", "top", "width", "height"))
        new_entries.append(f'CropRect = {{\n{rect}}}\n,')
        managed |= {'CropAuto', 'CropActive', 'CropRect',
                    'KeystoningHorizon', 'KeystoningHorizonActive', 'KeystoningHorizonAuto'}
        if angle_of(crop):
            new_entries.append(f'KeystoningHorizon = {angle_of(crop):.6f},')
            new_entries.append('KeystoningHorizonActive = true,')
            new_entries.append('KeystoningHorizonAuto = false,')

    if denoise is not None:
        # Denoise lives in Overrides too: NoiseActive turns it on, and a non-empty
        # code names the method (Standard leaves the base "standard" method, so it
        # writes NoiseActive only). Strip any prior copy so switching methods — or
        # back to Standard — replaces cleanly rather than stacking.
        new_entries.append('NoiseActive = true,')
        if denoise:
            new_entries.append(f'NoiseRemovalMethod = "{denoise}",')
        managed |= {'NoiseActive', 'NoiseRemovalMethod'}

    if not new_entries:
        return False

    # Drop any prior copies of the keys we set (idempotent), keep the rest.
    inner = _strip_dop_keys(inner, managed).rstrip()
    sep = '\n' if inner else ''
    new_inner = inner + sep + '\n' + '\n'.join(new_entries) + '\n'
    text = text[:open_idx] + '{' + new_inner + '}' + text[close_idx + 1:]
    text = _touch_dop_stamps(text)

    with open(dop_path, "w", encoding="utf-8", newline="") as f:
        f.write(text)

    return True


def write_dop_metadata(dop_path, color=None, rating=None):
    """Surgically set the Item-level ColorLabel and/or Rating in a DxO .dop —
    PhotoLab's own colour label and star rating. Unlike the crop (which lives in
    the item's Settings→Overrides block), these sit at the picture-item level,
    beside `Name`. This is the native channel PhotoLab reads, so it avoids the
    .xmp round-trip where PL ignores/clobbers our colour label.

    color: a DxO colour name ("Red"/"Green"/"Yellow"/"Blue"/"Purple"), or ""/None
           value "None" to clear (case-insensitive in; normalised to DxO's
           capitalised vocabulary). rating: int 0-5.
    Returns True if the file changed.

    Each PL-authored .dop carries exactly one `ColorLabel` and one `Rating`, so a
    single anchored replace is unambiguous; if a field is somehow absent (a
    from-scratch recipe) it's inserted at item scope.

    newline="" preserves DxO's LF line endings byte-for-byte (text-mode write
    would CRLF-ify every line on Windows, rewriting the whole file)."""
    with open(dop_path, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    changed = False

    if color is not None:
        dxo_color = (color or "None").strip().capitalize()  # DxO clears to "None"
        if re.search(r'ColorLabel\s*=\s*"[^"]*"', text):
            text, n = re.subn(r'ColorLabel\s*=\s*"[^"]*"',
                              f'ColorLabel = "{dxo_color}"', text, count=1)
            changed = changed or bool(n)
        else:
            m = re.search(r'\n(\s*)Name\s*=\s*"', text)  # insert just before Name
            if m:
                text = text[:m.start()] + f'\n{m.group(1)}ColorLabel = "{dxo_color}",' + text[m.start():]
                changed = True

    if rating is not None:
        r = int(rating)
        if re.search(r'\bRating\s*=\s*-?\d+', text):
            text, n = re.subn(r'\bRating\s*=\s*-?\d+', f'Rating = {r}', text, count=1)
            changed = changed or bool(n)
        else:
            m = re.search(r'\n(\s*)Settings\s*=\s*\{', text)  # insert just before Settings
            if m:
                text = text[:m.start()] + f'\n{m.group(1)}Rating = {r},' + text[m.start():]
                changed = True

    if changed:
        text = _touch_dop_stamps(text)
        with open(dop_path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    return changed


_XMP_LABEL_RE = re.compile(r'<xmp:Label>([^<]*)</xmp:Label>|xmp:Label="([^"]*)"')
_XMP_RATING_RE = re.compile(r'<xmp:Rating>([^<]*)</xmp:Rating>|xmp:Rating="([^"]*)"')


def read_xmp_metadata(xmp_path):
    """Colour label and star rating from an .xmp — the counterpart of
    read_dop_metadata, and since 2026-09-29 the place SV writes them (never the
    .dop; see utils/sidecar_policy.py). Returns {"color": str|None, "rating":
    int|None}: None when the field is absent. Accepts both spellings in use —
    PhotoLab writes elements, exiftool attributes. A plain read: never raises,
    never writes (an .xmp is only ever written through exiftool)."""
    result = {"color": None, "rating": None}
    try:
        with open(xmp_path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return result
    m = _XMP_LABEL_RE.search(text)
    if m:
        raw = (m.group(1) if m.group(1) is not None else m.group(2) or "").strip()
        result["color"] = "" if raw.lower() in ("", "none") else raw.capitalize()
    m = _XMP_RATING_RE.search(text)
    if m:
        try:
            result["rating"] = int(float((m.group(1) if m.group(1) is not None
                                          else m.group(2) or "").strip()))
        except ValueError:
            pass
    return result


def read_dop_metadata(dop_path):
    """Read the Item-level ColorLabel / Rating from a DxO .dop — the inverse of
    write_dop_metadata. This is PhotoLab's native colour/rating store and, under
    the default policy, SpeciesViewer's source of truth for these fields (the
    .xmp channel is off). Returns {"color": str|None, "rating": int|None}: a
    field is None when absent; DxO's "None" colour maps to "" (cleared).

    Colour is normalised to SpeciesViewer's capitalised vocabulary; unknown/blank
    is returned as "". Never raises — a malformed/missing .dop yields all-None."""
    result = {"color": None, "rating": None}
    try:
        with open(dop_path, "r", encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError:
        return result
    m = re.search(r'ColorLabel\s*=\s*"([^"]*)"', text)
    if m:
        raw = m.group(1).strip()
        result["color"] = "" if raw.lower() in ("", "none") else raw.capitalize()
    m = re.search(r'\bRating\s*=\s*(-?\d+)', text)
    if m:
        result["rating"] = int(m.group(1))
    return result


def push_metadata_to_dop(raw_path, color=None, rating=None):
    """Convenience: ensure the RAW's .dop exists, then set its Item-level
    ColorLabel / Rating so PhotoLab picks them up on 'import sidecars'. This is
    the PL-friendly channel for colour/rating (the .xmp is not — PL clobbers it).

    `raw_path` is the source RAW (the .dop lives at '<raw>.dop'). A JPG source
    has no meaningful Item-level colour/rating recipe of its own here, but PL does
    read '<jpg>.dop', so it's written too. Returns True if the .dop changed.
    Policy gating (whether to call this at all) is the caller's job."""
    if not raw_path:
        return False
    dop = ensure_dop(raw_path)
    if not dop:
        return False
    try:
        return write_dop_metadata(dop, color=color, rating=rating)
    except Exception as e:
        logger.warning(f"push_metadata_to_dop failed for {dop}: {e}")
        return False


# ── Sidecar creation (seed a suggestion before PhotoLab/Lightroom touch it) ──────
#
# The surgical writers above edit an *existing* sidecar. To suggest a crop on a
# RAW straight off the card — before DxO or Lightroom have created their recipe —
# we must first lay down a minimal, valid sidecar. In our flow the .xmp usually
# already exists (SpeciesViewer writes it for GPS/rating/species), so it's the
# .dop that typically has to be created.

_XMP_SKELETON = (
    "<x:xmpmeta xmlns:x='adobe:ns:meta/' x:xmptk='SpeciesViewer'>\n"
    "<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n"
    " <rdf:Description rdf:about=''\n"
    "  xmlns:crs='http://ns.adobe.com/camera-raw-settings/1.0/'>\n"
    "  <crs:RawFileName>{name}</crs:RawFileName>\n"
    " </rdf:Description>\n"
    "</rdf:RDF>\n"
    "</x:xmpmeta>\n"
)

# The from-scratch DxO recipe skeleton that used to live here has been REMOVED,
# not merely disabled: PhotoLab owns the master UUID, so a .dop it did not author
# is always taken as a virtual copy. Writing one is never the right answer, and a
# dormant skeleton is an invitation to try again. See ensure_dop below.


def ensure_dop(raw_path):
    """Return the RAW's EXISTING .dop path, or None. NEVER creates one.

    ⚠ This function used to create a minimal .dop when none existed, and the
    skeleton's own comment called that "the one unverified assumption in this
    path". It was then verified, and it is false: PhotoLab assigns every RAW a
    random v4 UUID in its OWN catalog at import and matches .dop items by that
    UUID, so a .dop we author carries a UUID PL never registered and PL adds it
    as a VIRTUAL COPY rather than reading it. The UUIDs cannot be computed, and
    the format has no master/virtual flag — so a from-scratch .dop is not merely
    unreliable, it is impossible. (Empty Base + schema "19.5" was also implicated
    in a PL crash.) A single afternoon of culling with the .xmp channel off left
    647 such files behind, holding real colour work in a form PhotoLab misreads.

    The supported route is the other way round: PhotoLab authors the .dop
    (select all → write sidecars), and SpeciesViewer then EDITS that recipe with
    the surgical writers above, which never touch the UUIDs. Callers must treat
    None as "this picture has no PhotoLab recipe yet" and fall back to the .xmp,
    which is exactly what write_metadata does.
    """
    dop_path = str(raw_path) + ".dop"
    return dop_path if os.path.exists(dop_path) else None


# The focus distance for a new sidecar, whichever maker's tag holds it — the same
# order and rules as engine.focus_distance (a test keeps the two in step). One
# expression on FileName, a tag every file has, because a tag the file lacks would
# skip the whole expression. Canon gives a range: its middle, or "inf" when an end
# is infinite (stored as 655.35). Olympus and Nikon store infinity as 0, which went
# into the sidecars as "0 m" until 2026-12-16. `scalar`: GetValue returns an EMPTY LIST for a
# missing tag, which would shift the others. A file without a distance gets none.
_SUBJECT_DISTANCE = (
    '-XMP-exif:SubjectDistance<${FileName;'
    'my ($d,$s,$u,$l)=map{scalar $self->GetValue($_,"ValueConv")}'
    'qw(FocusDistance FocusDistance2 FocusDistanceUpper FocusDistanceLower);'
    '$d="inf" if defined $d and $d==0;'
    '$d=$s unless defined $d;'
    '$d=($u=~/inf/i||$l=~/inf/i||$u>=655||$l>=655)?"inf":($u+$l)/2 '
    'if !defined $d and defined $u and defined $l;'
    '$_=!defined $d?undef:$d=~/inf/i?"inf":$d>0?sprintf("%.3f",$d)+0:undef}')


def sidecar_opts(out_pattern: str = "%d%f.xmp") -> list:
    """The exiftool options that create one XMP sidecar per RAW.

    THE one recipe. It used to live in batch/sv0ReadSDCard.py, because ingest was
    the only thing that ever authored a sidecar, while ensure_xmp below kept a
    near-copy that had quietly drifted: it lacked the DateTimeOriginal-with-offset
    expression, so a sidecar created here was blind to the camera's UTC offset and
    the tracklog geotag had to guess it. Two hand-maintained copies of a fact about
    the world is the same mistake the raw-extension table exists to prevent, so
    there is now one, HERE (engine is the layer batch imports, not the reverse),
    and sv0ReadSDCard imports it.

    ``out_pattern`` is exiftool's -o target; the default writes beside the RAW.
    """
    return ["-tagsfromfile", "@", "-xmp:all<all",
            _SUBJECT_DISTANCE,
            "-XMP-exif:DateTimeOriginal<${DateTimeOriginal}${OffsetTimeOriginal}",
            "-o", out_pattern]


def existing_xmp(raw_path):
    """The RAW's sidecar path if one is already on disk, else None. Creates nothing."""
    base = os.path.splitext(str(raw_path))[0]
    for existing in (base + ".xmp", base + ".XMP"):
        if os.path.exists(existing):
            return existing
    return None


def ensure_xmps(raw_paths):
    """Create a `.xmp` sidecar for every RAW in `raw_paths` that lacks one.

    Batched sibling of ensure_xmp, and for the same reason the culling grid is
    batched: an exiftool run costs ~270 ms almost entirely in spawning the
    process, so twenty-two pictures one at a time is six seconds of startup for a
    write that takes no time. exiftool takes any number of files per run.

    Returns {str(raw_path): str(xmp_path)} for every RAW that HAS a sidecar
    afterwards — created now or already there. A RAW missing from the result is
    one whose sidecar could not be created; the caller decides what that means.
    """
    paths = [str(p) for p in raw_paths]
    out, todo = {}, []
    for rp in paths:
        found = existing_xmp(rp)
        if found:
            out[rp] = found
        else:
            todo.append(rp)
    if todo:
        try:
            from engine.exif_writer import run_exiftool_files
            run_exiftool_files(sidecar_opts(), todo)
        except Exception as e:
            logger.warning(f"ensure_xmps: could not create {len(todo)} sidecar(s): {e}")
        for rp in todo:
            found = existing_xmp(rp)
            if found:
                out[rp] = found
            else:
                logger.warning(f"ensure_xmps: no sidecar for {rp} after exiftool ran")
    return out


def ensure_xmp(raw_path):
    """Return the RAW's `.xmp` sidecar path, CREATING a minimal one if missing.

    Unlike the .dop (see ensure_dop — a from-scratch .dop is impossible because
    PhotoLab matches by a UUID we cannot compute), an .xmp is always safe to
    author: every tool that reads .xmp treats a fresh sidecar as authoritative.
    When none exists we create it exactly the way ingest does — same recipe, one
    function (sidecar_opts): exiftool copies the RAW's own metadata into
    `<stem>.xmp` — so write_xmp_edits below has a real rdf:Description to patch.
    Returns the path, or None if creation failed.
    """
    return ensure_xmps([raw_path]).get(str(raw_path))


def sidecars_for_marks(rows_by_key: dict, create: bool) -> tuple[dict, set]:
    """The .xmp files a colour or star must ALSO go to because the day's file
    list does not have them: {key: file rows} -> ({key: xmp path}, failed keys).

    A colour was written to the .xmp and JPG files in that list only. A RAW that
    never had an .xmp (a folder copied by hand, not read from a card) has neither,
    so its colour lived in the list alone and the next Read & Summarize dropped
    it: 712 of 714 on one day (2026-12-29). An .xmp made since the last read, by
    naming the species, is not in the list either.

    `create` makes the missing .xmp, by the same rule as a species name: only for
    a RAW with no file that can hold it. Pass False when clearing a mark."""
    from utils.raw_extensions import RAW, VIDEO
    found, todo = {}, {}
    for key, rows in rows_by_key.items():
        source, has_jpg, listed = None, False, False
        for row in rows:
            ext = "." + (row.get("WindowsExtension") or "").lower()
            path = row.get("WindowsFileName") or ""
            if ext not in (".xmp", ".jpg", ".jpeg") and ext not in RAW and ext not in VIDEO:
                continue
            if not path or not os.path.exists(path):
                continue
            listed = listed or ext == ".xmp"
            has_jpg = has_jpg or ext in (".jpg", ".jpeg")
            if source is None and (ext in RAW or ext in VIDEO):
                source = (path, ext in RAW)
        if listed or source is None:
            continue
        xmp = existing_xmp(source[0])
        if xmp:
            found[key] = xmp
        elif create and source[1] and not has_jpg:     # a movie's is made by its own route
            todo[key] = source[0]
    made = ensure_xmps(todo.values()) if todo else {}
    failed = set()
    for key, raw in todo.items():
        if raw in made:
            found[key] = made[raw]
        else:
            failed.add(key)
    return found, failed


def _hold_dop_for_photolab(raw_path, res) -> bool:
    """True when the .dop write must wait because PhotoLab is running.

    Any .dop write wakes a running PhotoLab, which then writes its own database
    out over the .xmp — replacing a colour it has not read yet with its old one
    (test T6, docs/plans/photolab_sidecar_fight.md). So while it runs, crop and
    exposure go to the .xmp only; handover_to_photolab() brings the .dop up to
    date at "Open in PhotoLab". Only a RAW that already has a .dop is held —
    without one there is nothing to write anyway (we never create a .dop)."""
    if not os.path.exists(str(raw_path) + ".dop"):
        return False
    from utils.photolab_process import photolab_running
    if not photolab_running():
        return False
    res["dop_held"] = True
    logger.info(f"PhotoLab is running: {os.path.basename(str(raw_path))} edit goes "
                f"to the .xmp now, to the .dop at Open in PhotoLab")
    return True


def _edits_differ(a, b, tol=1e-4):
    if a is None or b is None:
        return (a is None) != (b is None)
    if isinstance(a, dict):
        return not same(a, b, tol)
    return abs(float(a) - float(b)) > tol


def drop_taken_out(raw_path) -> list:
    """Take a crop / exposure of ours out of the .xmp when it was taken out in
    PhotoLab. Returns the fields dropped.

    Only this computer knows it was taken out, and only for this folder
    (held_edits.taken_out); in the master, or on another computer, the .xmp brought
    the old crop back, also into the .dop (PhotoLab 10 test, 30 Dec 2026). Run before
    pictures go anywhere: Read & Summarize and Sync Sidecars. Reads no file for a
    picture we never gave PhotoLab an edit for."""
    from engine.held_edits import forget_in_dop, taken_out, was_in_dop
    fields = [f for f in FIELDS if was_in_dop(raw_path, f)]
    xmp_path = existing_xmp(raw_path) if fields else None
    if not xmp_path or not os.path.exists(str(raw_path) + ".dop"):
        return []
    try:
        x, d = read_xmp_edits(xmp_path), read_dop_overrides(str(raw_path) + ".dop")
    except Exception as e:
        logger.warning(f"Could not compare the sidecars of "
                       f"{os.path.basename(str(raw_path))}: {e}")
        return []
    gone = [f for f in fields if d[f] is None and x[f] and taken_out(raw_path, f, x[f])]
    if not gone or not write_xmp_edits(xmp_path, remove_crop="crop" in gone,
                                       exposure=0.0 if "exposure" in gone else None):
        return []
    for f in gone:
        forget_in_dop(raw_path, f)
    return gone


def waiting_for_photolab(raw_path) -> list:
    """["crop", "exposure"]: what was changed here and PhotoLab does not have yet.

    Either held back because PhotoLab was running, or in the .xmp while the .dop does
    not have it: no .dop yet, or one PhotoLab made without knowing ours (30 Dec: a
    picture without a .dop said nothing). The second kind is said only while PhotoLab
    runs; without PhotoLab it would stand at every crop. Reads the two small files."""
    from engine.held_edits import is_held
    raw, dop = str(raw_path), str(raw_path) + ".dop"
    xmp = existing_xmp(raw)
    if not xmp:
        return []
    try:
        x = read_xmp_edits(str(xmp))
        d = (read_dop_overrides(dop) if os.path.exists(dop)
             else {"crop": None, "exposure": None, "mtime": 0})
    except (OSError, ValueError):
        return []
    held, unknown = [], []
    for f in FIELDS:
        if not _edits_differ(x[f] or None, d[f] or None):
            continue
        if is_held(raw, f, x[f], d[f]):
            held.append(f)
        elif x[f] and d[f] is None and _xmp_counts(f, raw, xmp, x, d):
            unknown.append(f)
    if unknown:
        from utils.photolab_process import photolab_running_lately
        if not photolab_running_lately():
            unknown = []
    return [f for f in FIELDS if f in held or f in unknown]


def saved_where(res) -> str:
    """For the log: which program has the edit that suggest_crop/_exposure wrote."""
    if res.get("dop_held"):
        return ("saved. PhotoLab is running and does not have it yet: it gets it when "
                "you press the PL button (Open in PhotoLab)")
    if res.get("dop") and res.get("xmp"):
        return "written for PhotoLab and Lightroom"
    if res.get("dop"):
        return "written for PhotoLab"
    if res.get("xmp"):
        return ("written for Lightroom; PhotoLab has no recipe for this picture yet, "
                "or crops for PhotoLab are switched off in Settings")
    return "could not be written"


def handover_to_photolab(raw_paths):
    """Bring each RAW's .dop up to date with the crop / exposure in its
    .xmp — the edits held back while PhotoLab was running. One direction only,
    .xmp -> .dop. A crop or exposure made in PhotoLab itself stays: see _xmp_counts.

    Only fields that differ are written. A RAW whose .xmp carries an edit but
    that has NO .dop yet is reported as waiting, not written: PhotoLab creates a
    picture's recipe only when it processes it (scrolling through a new day's
    thumbnails), and we never create one ourselves. Seen live 2026-09-29: a crop
    on a picture PhotoLab had not reached yet looked like a failed handover.

    Returns {"done": [(raw, [fields])], "waiting": [(raw, [fields])]}."""
    from engine.held_edits import given, in_dop
    done, waiting = [], []
    for raw in raw_paths:
        raw = str(raw)
        dop = raw + ".dop"
        base = os.path.splitext(raw)[0]
        xmp = next((p for p in (base + ".xmp", base + ".XMP") if os.path.exists(p)), None)
        if not xmp:
            continue
        try:
            x = read_xmp_edits(xmp)
        except Exception as e:
            logger.warning(f"handover_to_photolab: cannot read {os.path.basename(xmp)}: {e}")
            continue
        if not os.path.exists(dop):
            fields = [f for f, v in (("crop", x["crop"]), ("exposure", x["exposure"]))
                      if v not in (None, 0.0)]
            if fields:
                waiting.append((raw, fields))
            continue
        try:
            d = read_dop_overrides(dop)
        except Exception as e:
            logger.warning(f"handover_to_photolab: cannot read {os.path.basename(dop)}: {e}")
            continue
        crop, exposure = (
            x[f] if x[f] is not None and _edits_differ(x[f], d[f])
            and _xmp_counts(f, raw, xmp, x, d) else None for f in FIELDS)
        if exposure == 0.0 and d["exposure"] is None:
            exposure = None                 # nothing to say
        if crop is None and exposure is None:
            continue
        try:
            # A crop carries the configured denoise with it, as in suggest_crop.
            denoise = None
            if crop:
                from utils.photolab_denoise import denoise_override_for_crop
                denoise = denoise_override_for_crop()
            if write_dop_edits(dop, exposure=exposure,
                               crop=crop, denoise=denoise):
                for f, v in (("crop", crop), ("exposure", exposure)):
                    if v is not None:
                        given(raw, f)
                        in_dop(raw, f, v)
                done.append((raw, [f for f, v in (("crop", crop), ("exposure", exposure))
                                   if v is not None]))
        except Exception as e:
            logger.warning(f"handover_to_photolab: write failed for {dop}: {e}")
    return {"done": done, "waiting": waiting}


def suggest_crop(raw_path, crop):
    """Write a suggested crop to the DxO .dop (and, for a RAW source, the
    Lightroom .xmp) so the next edit in PhotoLab or Lightroom opens with it.
    Creates a sidecar when it's missing (so a fresh off-the-card RAW still gets
    the suggestion). `crop` is the normalised {left,top,width,height} (0-1),
    with an "angle" when the picture is turned (engine.crop_geometry).

    For a JPG/JPEG source only the .dop is written: PhotoLab reads <jpg>.dop, but
    a `<stem>.xmp` sidecar is not a JPG convention (Lightroom stores JPG metadata
    in-file) and would just be clutter the pipeline then picks up. Returns a dict
    describing what was written/created.

    Which sidecars are written is gated by the Sidecar Behaviour settings: the
    .dop is PhotoLab's crop recipe (on by default), while the .xmp crop is off by
    default because PhotoLab watches the .xmp and, on our write, re-derives from
    its own reading and discards the .dop crop (see utils/sidecar_policy.py)."""
    from utils.sidecar_policy import crop_to_dop_enabled, crop_to_xmp_enabled
    res = {"dop": False, "xmp": False, "dop_created": False, "xmp_created": False,
           "dop_held": False}

    before = _dop_values(raw_path)
    if crop_to_dop_enabled() and not _hold_dop_for_photolab(raw_path, res):
        dop_before = os.path.exists(str(raw_path) + ".dop")
        dop_path = ensure_dop(raw_path)
        res["dop_created"] = bool(dop_path) and not dop_before
        if dop_path:
            try:
                # Preparing a JPG (this is the crop) is the one moment we also stamp
                # the configured DxO denoise method into the .dop; returns None when
                # the feature is off, so the write is unchanged then.
                from utils.photolab_denoise import denoise_override_for_crop
                res["dop"] = write_dop_edits(
                    dop_path, crop=crop,
                    denoise=denoise_override_for_crop())
                if res["dop"]:
                    from engine.held_edits import in_dop
                    in_dop(raw_path, "crop", crop)
            except Exception as e:
                logger.warning(f"suggest_crop: DOP write failed for {dop_path}: {e}")

    if os.path.splitext(str(raw_path))[1].lower() in (".jpg", ".jpeg"):
        return res   # JPG source: .dop only, no spurious .xmp sidecar

    if not crop_to_xmp_enabled():
        return res   # crop-to-XMP disabled (default): don't poke PhotoLab's monitor

    xmp_before = os.path.exists(os.path.splitext(str(raw_path))[0] + ".xmp")
    xmp_path = ensure_xmp(raw_path)
    res["xmp_created"] = bool(xmp_path) and not xmp_before
    if xmp_path:
        try:
            res["xmp"] = write_xmp_edits(xmp_path, crop=crop)
        except Exception as e:
            logger.warning(f"suggest_crop: XMP write failed for {xmp_path}: {e}")
    _remember_if_held(raw_path, "crop", crop, before, res)

    return res


def suggest_exposure(raw_path, exposure):
    """Write a suggested exposure adjustment (EV, Lightroom's Exposure2012
    scale) to the DxO .dop (when PhotoLab has already authored one — see
    ensure_dop, never created) and the Lightroom .xmp, so the next edit in
    either app opens with it. Mirrors suggest_crop exactly — see there and
    utils/sidecar_policy for why both channels are written unconditionally.
    `exposure` is a float EV; 0.0 clears back to no adjustment. Returns a dict
    describing what was written/created."""
    res = {"dop": False, "xmp": False, "dop_created": False, "xmp_created": False,
           "dop_held": False}

    before = _dop_values(raw_path)
    dop_path = None
    if not _hold_dop_for_photolab(raw_path, res):
        dop_before = os.path.exists(str(raw_path) + ".dop")
        dop_path = ensure_dop(raw_path)
        res["dop_created"] = bool(dop_path) and not dop_before
    if dop_path:
        try:
            res["dop"] = write_dop_edits(dop_path, exposure=exposure)
            if res["dop"]:
                from engine.held_edits import in_dop
                in_dop(raw_path, "exposure", exposure or None)
        except Exception as e:
            logger.warning(f"suggest_exposure: DOP write failed for {dop_path}: {e}")

    if os.path.splitext(str(raw_path))[1].lower() in (".jpg", ".jpeg"):
        return res   # JPG source: .dop only, no <stem>.xmp convention

    xmp_before = os.path.exists(os.path.splitext(str(raw_path))[0] + ".xmp")
    xmp_path = ensure_xmp(raw_path)
    res["xmp_created"] = bool(xmp_path) and not xmp_before
    if xmp_path:
        try:
            res["xmp"] = write_xmp_edits(xmp_path, exposure=exposure)
        except Exception as e:
            logger.warning(f"suggest_exposure: XMP write failed for {xmp_path}: {e}")
    _remember_if_held(raw_path, "exposure", exposure, before, res)

    return res


def _has_edits(data):
    """True if the sidecar has any non-default crop or exposure."""
    if data["exposure"] is not None and data["exposure"] != 0.0:
        return True
    if data["crop"] is not None:
        return True
    return False


_SYNC_TOL = {"crop": 1e-4, "exposure": 0.011}     # the .xmp holds two decimals


def sync_sidecars(raw_path):
    """Sync crop/exposure between DOP and XMP sidecars.

    Logic (crop and exposure only — keywords/GPS are handled by DxO):
      - Only one has it     -> copied to the other, except a crop / exposure of
                               ours taken out of the .dop in PhotoLab: that
                               goes from the .xmp too (drop_taken_out)
      - Both, and different -> the one that counts (_xmp_counts) to the other
      - The same, or none   -> nothing to do

    Returns a string describing what was done, or None if nothing changed.
    Returns "NO_DOP" if XMP has edits but no DOP file exists.
    """
    dop_path = raw_path + ".dop"
    base = os.path.splitext(raw_path)[0]
    # .xmp first: Windows finds "a.xmp" under the name "a.XMP" as well, and writing
    # it under that name renamed the file.
    xmp_path = existing_xmp(raw_path) or base + ".xmp"

    has_dop = os.path.exists(dop_path)
    has_xmp = os.path.exists(xmp_path)

    if not has_xmp:
        return None

    if not has_dop:
        xmp = read_xmp_edits(xmp_path)
        if _has_edits(xmp):
            return "NO_DOP"
        return None

    gone = drop_taken_out(raw_path)
    d = read_dop_overrides(dop_path)
    x = read_xmp_edits(xmp_path)
    to_xmp, to_dop = {}, {}
    for f in FIELDS:
        if not _edits_differ(x[f] if f == "crop" else x[f] or 0.0,
                             d[f] if f == "crop" else d[f] or 0.0, _SYNC_TOL[f]):
            continue
        if _xmp_counts(f, raw_path, xmp_path, x, d):
            to_dop[f] = x[f]
        else:
            to_xmp[f] = d[f]
    said = [f"DOP->XMP: {' and '.join(gone)} removed"] if gone else []
    for direction, path, write, edits in (
            ("DOP->XMP", xmp_path, write_xmp_edits, to_xmp),
            ("XMP->DOP", dop_path, write_dop_edits, to_dop)):
        if not edits or not write(path, **edits):
            continue
        from engine.held_edits import given, in_dop
        for f in edits:
            if write is write_dop_edits:
                given(raw_path, f)
            # Both files have it now, also when it was made in PhotoLab: taken out
            # there later, it must not come back from the .xmp (N3020594, 30 Dec).
            in_dop(raw_path, f, edits[f])
        parts = [f"exposure={edits['exposure']}"] if "exposure" in edits else []
        if "crop" in edits:
            parts.append("crop")
            if angle_of(edits["crop"]):
                parts.append(f"angle={angle_of(edits['crop']):.2f}")
        said.append(f"{direction}: {', '.join(parts)}")
    return "; ".join(said) or None


# ---- standalone test ----
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        raw = sys.argv[1]
    else:
        raw = "D:/CurrentPictures/2026/2026 Kreta/2026-03-16/2026 Kreta-N3160346.ORF"

    print(f"RAW: {raw}")
    dop_path = raw + ".dop"
    base = os.path.splitext(raw)[0]
    xmp_path = base + ".XMP" if os.path.exists(base + ".XMP") else base + ".xmp"

    if os.path.exists(dop_path):
        dop = read_dop_overrides(dop_path)
        print(f"DOP: exposure={dop['exposure']}, crop={dop['crop']}")
    else:
        dop = None
        print(f"DOP: not found")

    if os.path.exists(xmp_path):
        xmp = read_xmp_edits(xmp_path)
        print(f"XMP: exposure={xmp['exposure']}, crop={xmp['crop']}")
    else:
        xmp = None
        print(f"XMP: not found")

    if dop and xmp:
        print(f"DOP mtime: {dop['mtime']:.0f}, XMP mtime: {xmp['mtime']:.0f}")
        newer = "DOP" if dop["mtime"] > xmp["mtime"] else "XMP"
        print(f"Newer: {newer}")

    if "--sync" in sys.argv:
        result = sync_sidecars(raw)
        print(f"Sync: {result}")
    else:
        print("(dry run — add --sync to apply)")
