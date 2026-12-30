"""The crops and exposures that wait for PhotoLab.

While PhotoLab runs, SpeciesViewer writes a crop only to the .xmp and hands it to the
.dop at "Open in PhotoLab" (docs/plans/photolab_sidecar_fight.md). Until then the two
files disagree, exactly as they do after a re-crop in PhotoLab. Nothing in the files
tells which of the two it is, and their times do not either: PhotoLab rewrites .dop
files by itself, and every star or colour renews the .xmp.

ONE JOB: remember what we gave PhotoLab — what was held back (our value, and the
.dop's at that moment), and what reached the .dop.

INVARIANT: a held entry counts only while BOTH values still stand in the files. Once
PhotoLab changes the crop, its own counts. Entries go by file name, not folder, so
they also hold for a copy of the picture in the master. Losing this file is harmless:
our crop is then not handed over by itself, but it stays in the .xmp.

What reached the .dop answers the one question the files cannot: a .dop without a
crop next to an .xmp with ours — did PhotoLab never know it, or was it taken out
there? If ours was in that very .dop, it was taken out (in_dop / taken_out). Losing
this record brings back the old answer: our crop shows again.
"""

import json
import logging
import os
import threading
from pathlib import Path

from engine.crop_geometry import same

logger = logging.getLogger("speciesviewer")

FIELD_NAMES = ("crop", "exposure")
_KEEP = 5000            # entries; the oldest go first
_lock = threading.RLock()
_entries = None         # {"<file name>|<field>": {"ours", "dop", "given": [folders]}}


def _file() -> Path:
    from utils.cache_paths import app_data_dir
    return app_data_dir() / "held_edits.json"


def _load() -> dict:
    global _entries
    if _entries is None:
        try:
            _entries = json.loads(_file().read_text(encoding="utf-8"))
        except FileNotFoundError:
            _entries = {}
        except (OSError, ValueError) as e:
            logger.warning(f"Could not read the list of crops waiting for PhotoLab: {e}")
            _entries = {}
    return _entries


def _save() -> None:
    while len(_entries) > _KEEP:
        _entries.pop(next(iter(_entries)))
    f = _file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_text(json.dumps(_entries), encoding="utf-8")
        os.replace(tmp, f)
    except OSError as e:
        logger.warning(f"Could not save the list of crops waiting for PhotoLab: {e}")


def _key(raw_path, field: str) -> str:
    return f"{Path(str(raw_path)).name.lower()}|{field}"


def _folder(raw_path) -> str:
    return os.path.normcase(os.path.abspath(str(Path(str(raw_path)).parent)))


def equal(a, b) -> bool:
    """The same crop or exposure, whatever file it was read from."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, dict):
        return same(a, b, 1e-3, 0.02)
    return abs(float(a) - float(b)) <= 0.011      # the .xmp holds two decimals


def hold(raw_path, field: str, ours, dop_value) -> None:
    """`ours` went to the .xmp only; the .dop still says `dop_value`."""
    with _lock:
        entries = _load()
        entries.pop(_key(raw_path, field), None)
        entries[_key(raw_path, field)] = {"ours": ours, "dop": dop_value, "given": []}
        _save()


def is_held(raw_path, field: str, xmp_value, dop_value) -> bool:
    with _lock:
        e = _load().get(_key(raw_path, field))
        return (e is not None and equal(e["ours"], xmp_value)
                and equal(e["dop"], dop_value) and _folder(raw_path) not in e["given"])


def maybe_held(raw_path, field: str) -> bool:
    """Something of ours was held back and not handed over; is_held() then tells,
    with the values in the files, whether it still counts. Reads no picture files."""
    with _lock:
        e = _load().get(_key(raw_path, field))
        return e is not None and _folder(raw_path) not in e["given"]


def given(raw_path, field: str) -> None:
    """The .dop has it now. Should PhotoLab go back to the old value, that is a
    choice made there, not a crop of ours still waiting."""
    with _lock:
        e = _load().get(_key(raw_path, field))
        if e is not None and _folder(raw_path) not in e["given"]:
            e["given"].append(_folder(raw_path))
            _save()


def _dop_key(raw_path, field: str) -> str:
    return _key(raw_path, field) + "|in_dop"


def in_dop(raw_path, field: str, value) -> None:
    """This RAW's .dop has `value` (a crop or an exposure), and so does its .xmp:
    we wrote it, or Sync took it over from PhotoLab."""
    with _lock:
        entries = _load()
        k, folder = _dop_key(raw_path, field), _folder(raw_path)
        e = entries.get(k)
        if value is None:
            if e is not None:
                del entries[k]
                _save()
            return
        if e is not None and equal(e["value"], value):
            if folder in e["folders"]:
                return
            e["folders"].append(folder)
        else:
            entries.pop(k, None)
            entries[k] = {"value": value, "folders": [folder]}
        _save()


def was_in_dop(raw_path, field: str) -> bool:
    """We once gave this very .dop a value. Reads no picture files."""
    with _lock:
        e = _load().get(_dop_key(raw_path, field))
        return e is not None and _folder(raw_path) in e["folders"]


def forget_in_dop(raw_path, field: str) -> None:
    """The .xmp no longer has it either: nothing left to remember for this folder."""
    with _lock:
        entries, k = _load(), _dop_key(raw_path, field)
        e = entries.get(k)
        if e is None or _folder(raw_path) not in e["folders"]:
            return
        e["folders"].remove(_folder(raw_path))
        if not e["folders"]:
            del entries[k]
        _save()


def taken_out(raw_path, field: str, xmp_value) -> bool:
    """The .dop has no `field` now, and `xmp_value` was in that same .dop: it was
    taken out in PhotoLab, not unknown to it."""
    if xmp_value is None:
        return False
    with _lock:
        e = _load().get(_dop_key(raw_path, field))
        return (e is not None and equal(e["value"], xmp_value)
                and _folder(raw_path) in e["folders"])
