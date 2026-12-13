"""Days, and the picture folders that hold them.

ONE JOB: the ONLY place that turns a picture folder into a day and a day into
a picture folder. Everything else in SpeciesViewer works with the day as our
own string, YYYY-MM-DD: it is searched, compared, sorted and stored as that.

INVARIANT: the folder's name is read here and built here, nowhere else. A
folder named YYYY-MM-DD is always its day. A trip may also keep the user's
own naming (2016_03_17, 17-03-2016, 20160317 Monteverde): its format is saved
in trip.ini (`day_format`) and registered here, per picture root. Reading
converts the name to our day at once; writing converts back only at the
last step, and finds the user's existing folder first (it may carry a label).

  - is_day(text)         a string that is one of OUR days. For names
                         SpeciesViewer makes itself (the trip repository's
                         metadata/review/<day>, the trash, keys, headers).
                         Never converts.
  - day_of(folder)       the day a PICTURE folder stands for, or ''. Pass the
                         folder's path, not just its name: the format belongs
                         to the folder above it (the trip's picture root).
  - day_or_name(folder)  day_of, or the folder's own name for a non-day folder.
  - day_folder(root, d)  the picture folder of day d under root.
  - day_folders(root)    the day folders under root, in day order.

  - FORMATS, parse_day(name, fmt), folder_name(day, fmt): the formats.
  - suggest_formats(root, picture_days)   which format the folders follow;
                         the pictures' own dates settle 03-04 vs 04-03.
  - set_format(root, fmt) / format_for(root): the registry, filled lazily from
                         the trips' trip.ini files.

Folders whose name starts with "." (tool caches such as .preview_cache) are
never a day and never a trip root.
"""
import logging
import os
import re
import threading
from datetime import date
from pathlib import Path

logger = logging.getLogger("speciesviewer")

DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO = "YYYY-MM-DD"


# ── formats ──────────────────────────────────────────────────────────────────
# Tokens YYYY, YY, MM, DD; everything else is literal. After the date a name
# may carry a label ("2016_03_17 Monteverde"), as long as it does not start
# with a digit: "201603171" is not a date with a label.
FORMATS = (
    "YYYY-MM-DD", "YYYY_MM_DD", "YYYY.MM.DD", "YYYY MM DD", "YYYYMMDD",
    "DD-MM-YYYY", "DD_MM_YYYY", "DD.MM.YYYY", "DD MM YYYY", "DDMMYYYY",
    "MM-DD-YYYY", "MM_DD_YYYY", "MM.DD.YYYY", "MM DD YYYY", "MMDDYYYY",
    "YY-MM-DD", "YY_MM_DD", "YY.MM.DD", "YYMMDD",
    "DD-MM-YY", "DD.MM.YY", "MM-DD-YY", "MM.DD.YY",
)
_TOKEN = re.compile(r"YYYY|YY|MM|DD")
_GROUP = {"YYYY": r"(?P<y>\d{4})", "YY": r"(?P<yy>\d{2})",
          "MM": r"(?P<m>\d{2})", "DD": r"(?P<d>\d{2})"}
_PATTERNS: dict[str, re.Pattern] = {}


def _pattern(fmt: str) -> re.Pattern:
    pat = _PATTERNS.get(fmt)
    if pat is None:
        parts, pos = [], 0
        for m in _TOKEN.finditer(fmt):
            parts.append(re.escape(fmt[pos:m.start()]))
            parts.append(_GROUP[m.group()])
            pos = m.end()
        parts.append(re.escape(fmt[pos:]))
        pat = _PATTERNS[fmt] = re.compile("^" + "".join(parts) + r"(?:\D.*)?$")
    return pat


def parse_day(name: str, fmt: str) -> str:
    """The day (YYYY-MM-DD) a folder name stands for in format `fmt`, or ''
    when the name does not follow it or is no real date."""
    m = _pattern(fmt).match(name or "")
    if not m:
        return ""
    g = m.groupdict()
    if g.get("y"):
        year = int(g["y"])
    else:                      # two digits: the most recent such year, not ahead
        yy, now = int(g["yy"]), date.today().year
        year = 2000 + yy if 2000 + yy <= now + 1 else 1900 + yy
    try:
        d = date(year, int(g["m"]), int(g["d"]))
    except ValueError:
        return ""
    if not 1900 <= d.year <= date.today().year + 1:
        return ""
    return d.isoformat()


def folder_name(day: str, fmt: str) -> str:
    """The folder name for `day` (YYYY-MM-DD) in format `fmt`."""
    y, m, d = day.split("-")
    return _TOKEN.sub(lambda t: {"YYYY": y, "YY": y[2:], "MM": m, "DD": d}[t.group()],
                      fmt)


def describe_format(fmt: str) -> str:
    """'2016_03_17 — year, month, day' — for a person, not a pattern."""
    order = [{"YYYY": "year", "YY": "year", "MM": "month", "DD": "day"}[t]
             for t in _TOKEN.findall(fmt)]
    return f"{folder_name('2016-03-17', fmt)}  ({', '.join(order)})"


# ── the registry: picture root → its trip's day_format ───────────────────────
_lock = threading.RLock()
_formats: dict[str, str] = {}
_loaded = None          # (trips root, active trip) the registry was read for
_existing_cache: dict[str, tuple] = {}


def _key(root) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(root))))


def set_format(root, fmt: str) -> None:
    """Register (or with fmt '' / ISO, forget) the day format of a picture root."""
    with _lock:
        _ensure_loaded()
        if fmt and fmt != ISO:
            _formats[_key(root)] = fmt
        else:
            _formats.pop(_key(root), None)
        _existing_cache.pop(_key(root), None)


def forget_formats() -> None:
    """Start over: the registry is read again from trip.ini on next use."""
    global _loaded
    with _lock:
        _formats.clear()
        _existing_cache.clear()
        _loaded = None


def format_for(root) -> str:
    """The day format of a picture root, or '' (plain YYYY-MM-DD)."""
    if not root or str(root) in (".", ""):
        return ""
    with _lock:
        _ensure_loaded()
        return _formats.get(_key(root), "")


def _ensure_loaded() -> None:
    """Fill the registry from every trip.ini that has a day_format. Reads the
    picture_root straight from the file: going through the trip resolver
    would come back here (it looks for day folders) and never end. Read again
    when the trips folder or the active trip changes (another master, an
    imported trip); set_format() covers a trip created in this session."""
    global _loaded
    try:
        from utils.config import _config, get_trips_root
        trips_root = get_trips_root()
        active = _config.get("trip", "tripbiotadatabase", fallback="").strip().strip("'\"")
    except Exception:
        return
    if _loaded == (trips_root, active):
        return
    _loaded = (trips_root, active)
    _formats.clear()
    _existing_cache.clear()
    try:
        from configparser import ConfigParser
        from utils.config import get_currentpictures_root
        base = get_currentpictures_root()
        dirs = set()
        if trips_root and os.path.isdir(trips_root):
            dirs.update(e.path for e in os.scandir(trips_root) if e.is_dir())
        if active:
            dirs.add(active)
        for d in dirs:
            ini = os.path.join(d, "trip.ini")
            if not os.path.isfile(ini):
                continue
            cp = ConfigParser(interpolation=None, strict=False)
            try:
                with open(ini, "rb") as f:
                    raw = f.read()
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    text = raw.decode("cp1252")
                from utils.trip_config import coerce_orphan_continuations
                cp.read_string(coerce_orphan_continuations(text))
            except Exception:
                continue
            fmt = cp.get("trip_config", "day_format", fallback="").strip()
            pr = cp.get("trip_config", "picture_root", fallback="").strip()
            if not fmt or fmt == ISO or not pr:
                continue
            if fmt not in FORMATS:
                logger.warning(f"{ini}: day_format '{fmt}' is not one SpeciesViewer "
                               f"knows; its day folders are read as YYYY-MM-DD.")
                continue
            if not os.path.isabs(pr):
                if not base:
                    continue
                pr = os.path.join(base, pr.replace("/", os.sep))
            _formats[_key(pr)] = fmt
    except Exception as e:               # never let a lookup break a caller
        logger.debug(f"day_folders: trip formats not read: {e}")


def _existing(root, fmt: str) -> dict:
    """{day: folder} of the existing day folders under a formatted root,
    re-listed only when the root itself changes (a folder added or gone)."""
    key = _key(root)
    try:
        mtime = os.stat(root).st_mtime_ns
    except OSError:
        return {}
    with _lock:
        hit = _existing_cache.get(key)
        if hit and hit[0] == mtime:
            return hit[1]
    found: dict = {}
    try:
        names = sorted(e.name for e in os.scandir(root)
                       if e.is_dir() and not e.name.startswith("."))
    except OSError:
        names = []
    for name in names:
        day = name if is_day(name) else parse_day(name, fmt)
        if not day:
            continue
        if day in found:
            logger.warning(f"Two folders in {root} are both {day}: "
                           f"{found[day].name} and {name}. Using {found[day].name}.")
            continue
        found[day] = Path(root) / name
    with _lock:
        _existing_cache[key] = (mtime, found)
    return found


# ── folder ↔ day ─────────────────────────────────────────────────────────────

def is_day(text) -> bool:
    """True when `text` is one of our days: exactly YYYY-MM-DD."""
    return bool(DAY_RE.match(str(text or "")))


def day_of(folder) -> str:
    """The day (YYYY-MM-DD) a picture folder stands for, or '' when it is not
    a day folder. `folder` is a path (str or Path)."""
    p = Path(str(folder or ""))
    name = p.name
    if is_day(name):
        return name
    if not name or name.startswith("."):
        return ""
    fmt = format_for(p.parent) if str(p.parent) not in (".", "") else ""
    return parse_day(name, fmt) if fmt else ""


def day_or_name(folder) -> str:
    """The day a picture folder stands for; for a folder that is not a day
    (an 'iphone' folder beside the days), its own name. For callers that
    key on both, such as the overview's rows and the review folders."""
    return day_of(folder) or Path(str(folder or "")).name


def day_folder(root, day: str) -> Path:
    """The picture folder of `day` under `root` (whether it exists or not).
    Under a root with its own format: the existing folder of that day (it
    may carry a label), else a new name in that format. A name that is not a
    day ('iphone', the unknown-date folder) is used as it is."""
    fmt = format_for(root) if is_day(day) else ""
    if not fmt:
        return Path(root) / day
    found = _existing(root, fmt).get(day)
    if found is not None:
        return found
    if (Path(root) / day).is_dir():    # one SpeciesViewer made before the format
        return Path(root) / day
    return Path(root) / folder_name(day, fmt)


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


# ── which format does a folder follow? ───────────────────────────────────────

def duplicate_days(root, fmt: str) -> dict:
    """{day: [names]} for days that two or more folders under `root` claim."""
    seen: dict = {}
    try:
        names = [e.name for e in os.scandir(root) if e.is_dir()
                 and not e.name.startswith(".")]
    except OSError:
        return {}
    for name in sorted(names):
        day = name if is_day(name) else parse_day(name, fmt)
        if day:
            seen.setdefault(day, []).append(name)
    return {d: n for d, n in seen.items() if len(n) > 1}


def suggest_formats(root, picture_days=None, sample: int = 6) -> list[dict]:
    """The formats the folders under `root` follow, best first. Each:
    {"format", "matched" (folders read as a day), "total" (folders),
     "example" (a name and its day), "checked", "agree"}.

    Only formats that read the MOST folders are kept. `picture_days`, when
    given, is called with a few folders and returns {folder: day of a
    picture in it}; a candidate whose reading agrees (within a day: a shot
    after midnight) wins. It is what settles 03-04-2016 (3 April or 4 March)
    and 160317, and it catches a folder named after the wrong day."""
    try:
        names = sorted(e.name for e in os.scandir(root) if e.is_dir()
                       and not e.name.startswith("."))
    except OSError:
        return []
    if not names:
        return []
    readings = {fmt: {n: parse_day(n, fmt) for n in names} for fmt in FORMATS}
    counts = {fmt: sum(1 for v in r.values() if v) for fmt, r in readings.items()}
    best = max(counts.values())
    if best == 0:
        return []
    cands = [f for f in FORMATS if counts[f] == best]
    # Folders where the candidates disagree tell them apart; otherwise any.
    readable = [n for n in names if readings[cands[0]][n]]
    differ = [n for n in readable if len({readings[f][n] for f in cands}) > 1]
    pick = (differ or readable)
    step = max(1, len(pick) // sample)
    probe = pick[::step][:sample]
    shot = {}
    if picture_days and probe:
        try:
            got = picture_days([Path(root) / n for n in probe]) or {}
            shot = {Path(k).name: v for k, v in got.items() if v}
        except Exception as e:
            logger.debug(f"suggest_formats: picture dates not read: {e}")

    def near(a, b):
        try:
            return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) <= 1
        except ValueError:
            return False

    out = []
    for fmt in cands:
        agree = sum(1 for n, d in shot.items() if near(readings[fmt][n], d))
        ex = next(n for n in names if readings[fmt][n])
        out.append({"format": fmt, "matched": best, "total": len(names),
                    "example": (ex, readings[fmt][ex]),
                    "checked": len(shot), "agree": agree})
    out.sort(key=lambda c: (-c["agree"], FORMATS.index(c["format"])))
    return out
