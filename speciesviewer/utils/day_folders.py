"""Days, and the picture folders that hold them.

ONE JOB: the ONLY place that turns a picture folder into a day and a day into
a picture folder. Everything else in SpeciesViewer works with the day as our
own string, YYYY-MM-DD: it is searched, compared, sorted and stored as that.

INVARIANT: the folder's name is read here and built here, nowhere else.
Today a day folder's name IS the day (YYYY-MM-DD). The next step lets a
trip's picture folders keep the user's own naming (2016_03_17, 17-03-2016),
with the format saved with the trip; only these functions will change. So:

  - is_day(text)         a string that is one of OUR days. For names
                         SpeciesViewer makes itself (the trip repository's
                         metadata/review/<day>, the trash, keys, headers).
                         Never converts.
  - day_of(folder)       the day a PICTURE folder stands for, or ''. Pass the
                         folder's path, not just its name: the format will
                         belong to the folder above it.
  - day_or_name(folder)  day_of, or the folder's own name for a non-day folder.
  - day_folder(root, d)  the picture folder of day d under root.
  - day_folders(root)    the day folders under root, in day order.

Folders whose name starts with "." (tool caches such as .preview_cache) are
never a day and never a trip root.
"""
import os
import re
from pathlib import Path

DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_day(text) -> bool:
    """True when `text` is one of our days: exactly YYYY-MM-DD."""
    return bool(DAY_RE.match(str(text or "")))


def day_of(folder) -> str:
    """The day (YYYY-MM-DD) a picture folder stands for, or '' when it is not
    a day folder. `folder` is a path (str or Path)."""
    name = Path(str(folder or "")).name
    return name if is_day(name) else ""


def day_or_name(folder) -> str:
    """The day a picture folder stands for; for a folder that is not a day
    (an 'iphone' folder beside the days), its own name. For callers that
    key on both, such as the overview's rows and the review folders."""
    return day_of(folder) or Path(str(folder or "")).name


def day_folder(root, day: str) -> Path:
    """The picture folder of `day` under `root` (whether it exists or not)."""
    return Path(root) / day


def day_folders(root) -> list[Path]:
    """The day folders directly under `root`, in day order; [] when `root`
    cannot be read."""
    try:
        entries = [Path(e.path) for e in os.scandir(root) if e.is_dir()]
    except OSError:
        return []
    days = [(day_of(p), p) for p in entries]
    return [p for d, p in sorted(x for x in days if x[0])]


def strip_to_project_root(path: str) -> str:
    """Walk a project picture path up past any trailing day folder
    and/or tool-cache folder (.preview_cache etc.) so the SD-card target defaults
    to the project root — never a specific day or a cache subdir."""
    if not path:
        return path
    p = Path(path)
    while p.name and (p.name.startswith(".") or day_of(p)):
        if p.parent == p:
            break
        p = p.parent
    return str(p)


def first_day_under(root: str) -> str:
    """The first day folder directly under `root`, or '' if none.
    WP8: [project] picturedirectory must stay a DAY (day-navigation relies on
    parent()==trip root), so when the user selects a trip ROOT we map it to a
    day here rather than storing the root itself."""
    days = day_folders(root)
    # os.path.join, not str(Path): the result is stored in the config, and
    # Path would rewrite the slashes of the root the user chose.
    return os.path.join(root, days[0].name) if days else ""
