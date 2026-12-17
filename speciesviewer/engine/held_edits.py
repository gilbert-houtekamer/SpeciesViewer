"""The crops and exposures that wait for PhotoLab.

While PhotoLab runs, SpeciesViewer writes a crop only to the .xmp and hands it to the
.dop at "Open in PhotoLab" (docs/plans/photolab_sidecar_fight.md). Until then the two
files disagree, exactly as they do after a re-crop in PhotoLab. Nothing in the files
tells which of the two it is, and their times do not either: PhotoLab rewrites .dop
files by itself, and every star or colour renews the .xmp.

ONE JOB: remember what was held back — our value, and the .dop's at that moment.

INVARIANT: an entry counts only while BOTH values still stand in the files. Once
PhotoLab changes the crop, its own counts. Entries go by file name, not folder, so
they also hold for a copy of the picture in the master. Losing this file is harmless:
our crop is then not handed over by itself, but it stays in the .xmp.
"""

import json
import logging
import os
import threading
from pathlib import Path

from engine.crop_geometry import same

logger = logging.getLogger("speciesviewer")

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


def given(raw_path, field: str) -> None:
    """The .dop has it now. Should PhotoLab go back to the old value, that is a
    choice made there, not a crop of ours still waiting."""
    with _lock:
        e = _load().get(_key(raw_path, field))
        if e is not None and _folder(raw_path) not in e["given"]:
            e["given"].append(_folder(raw_path))
            _save()
