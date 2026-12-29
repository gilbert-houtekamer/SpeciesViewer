"""The files of one picture: which there are, who made each JPG, which JPG
stands for the picture, and which JPG may be deleted.

INVARIANT: read-only, and it asks the disk, never a list.

best_jpg is the ONE rule for a TRIP picture with several JPGs, used by the step
that fills the website lists (projectlib.addSpeciesInformation) and by the
viewers. They had a rule each and could show different JPGs (2026-12-29). The
master has its own rule (db.master_db._offer_jpg): your choice, else the biggest.
"""
import ast
import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path

from engine.handling import deriveUniquePictureName
from utils.raw_extensions import SIDECAR, ext_of, is_jpeg, is_raw_or_heic, is_video

logger = logging.getLogger("speciesviewer")


def is_web_copy(name) -> bool:
    """A '-small' file: made for the website, never a picture's JPG."""
    return "-small" in Path(str(name)).name.lower()


def best_jpg(names) -> str:
    """The JPG that represents the picture, "" when there is none: a PhotoLab
    (DxO) export goes before any other JPG; of several exports the last by name,
    of several others the first. The order of `names` does not matter."""
    jpgs = sorted((str(n) for n in names
                   if Path(str(n)).suffix.lower() in (".jpg", ".jpeg") and not is_web_copy(n)),
                  key=lambda n: Path(n).name.lower())
    dxo = [n for n in jpgs if "dxo" in Path(n).name.lower()]
    return dxo[-1] if dxo else jpgs[0] if jpgs else ""


@dataclass
class PictureFiles:
    originals: list = field(default_factory=list)   # RAW, HEIC, movie
    jpgs: list = field(default_factory=list)        # without the -small web copies
    edits: list = field(default_factory=list)       # .xmp, .dop


def files_of(folder, picture: str) -> PictureFiles:
    """What the folder holds NOW for this picture (its unique picture name).
    Raises OSError when the folder cannot be read."""
    out = PictureFiles()
    for p in sorted(Path(folder).iterdir(), key=lambda p: p.name.lower()):
        if p.name.startswith("._") or deriveUniquePictureName(p.name) != picture.lower():
            continue
        if ext_of(p) in SIDECAR:
            out.edits.append(p)
        elif is_jpeg(p):
            if not is_web_copy(p):
                out.jpgs.append(p)
        elif is_raw_or_heic(p) or is_video(p):
            out.originals.append(p)
    return out


_EDITORS = (("photolab", "PhotoLab"), ("pureraw", "PureRAW"), ("dxo", "PhotoLab"),
            ("lightroom", "Lightroom"), ("photoshop", "Photoshop"),
            ("capture one", "Capture One"), ("nx studio", "NX Studio"),
            ("digital photo professional", "Canon DPP"))
OURS, CAMERA, UNKNOWN = "Make JPG", "Camera", "Unknown"


def maker_of(name, tags: dict) -> str:
    """Who made this JPG, from its tags ({"Group:Tag": value}): "Make JPG", an
    editing program, "Camera", or "Unknown"."""
    from gui.preview_extract import MAKE_JPG_SOFTWARE
    said = " ".join(str(v) for k, v in tags.items()
                    if k.split(":")[-1] in ("Software", "CreatorTool")).strip("\0 ")
    if MAKE_JPG_SOFTWARE in said:
        return OURS
    for mark, program in _EDITORS:
        if mark in said.lower():
            return program
    if "dxo" in Path(name).name.lower():
        return "PhotoLab"
    if any(k.startswith("MakerNotes:") for k in tags):
        return CAMERA
    return UNKNOWN


def keep_reason(jpg, files: PictureFiles, makers: dict) -> str:
    """Why this JPG must stay, "" when it may go. `makers`: {file name: maker_of}."""
    if len(files.jpgs) < 2:
        return "This is the picture's only JPG."
    if files.originals:
        return ""
    # No RAW: one of the JPGs is the original.
    maker = makers.get(Path(jpg).name, UNKNOWN)
    if maker in (CAMERA, UNKNOWN):
        return "There is no RAW, so this may be the original."
    if str(jpg) == best_jpg(files.jpgs):
        return "There is no RAW, so the stars and colour may be in this JPG."
    if not any(makers.get(p.name) in (CAMERA, UNKNOWN) for p in files.jpgs):
        return "There is no RAW and no camera JPG."
    return ""


def goes_along(jpg) -> list:
    """Files that belong to this JPG alone and leave with it: its -small web copy
    and its own .dop. Never an .xmp: that may be the RAW's."""
    jpg = Path(jpg)
    return [p for p in (jpg.with_name(f"{jpg.stem}-small{jpg.suffix}"),
                        jpg.with_name(f"{jpg.name}.dop")) if p.is_file()]


def blog_jpgs(trip_root):
    """The JPG names used in this trip's blogs; an empty set when it has none,
    None when the list exists but cannot be read."""
    if not trip_root:
        return set()
    path = Path(trip_root) / "admin" / "blog_admin.csv"
    if not path.exists():
        return set()
    out = set()
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter=";"):
                raw = (row.get("BestJPGs", "") or "").strip()
                names = ast.literal_eval(raw) if raw else []
                for name in (names if isinstance(names, (list, tuple)) else []):
                    if isinstance(name, str) and name.strip():
                        out.add(name.strip())
    except Exception as e:
        logger.warning(f"Could not read {path.name} ({e}); the blog's JPGs are not known.")
        return None
    return out


def drop_jpgs(row: dict, files_dict: dict, names, best) -> None:
    """Take JPGs out of a trip day's lists: the file rows, and the picture row's
    Files, BestJPG and JPGSize. `best`: the JPG that stands for the picture now."""
    gone = {n.lower() for n in names}
    for f in [f for f in files_dict if f.lower() in gone]:
        files_dict.pop(f)
    if not row:
        return
    if isinstance(row.get("Files"), list):
        row["Files"] = [f for f in row["Files"] if f.lower() not in gone]
    if (row.get("BestJPG") or "").lower() in gone:
        row["BestJPG"] = Path(best).name
    size = (files_dict.get(Path(best).name) or {}).get("ImageSize", "")
    if size:
        row["JPGSize"] = size
