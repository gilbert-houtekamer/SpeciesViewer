"""master_transfer.py — take a master to another computer as a folder tree.

ONE JOB: Export Master writes a small description file into the master's
collection folder; Open Master from Folder reads it on the other computer and
works out this computer's settings for that master. No ZIP: the folder tree
(on a drive that moves, or a copy of it) is the transport.

The description (speciesviewer-master.ini, in the collection folder) says
where the master's other folders are RELATIVE to the collection — trips,
albums, pictures (CurrentPictures), GPS logs — and the settings that belong to
the master rather than to a computer (name, website folder, names profile).

INVARIANTS
- Export writes only that file, and the merge record relative to CurrentPictures
  (engine.master_commits, with a backup). Open writes nothing in the master's
  folders: only this computer's settings for the new master.
- Secrets (API keys, the website password) never travel; the publishing target
  on the other computer always starts as "this computer" (the local website),
  so a copy can never publish to the real website by default.
- A folder outside the master's tree (another drive) is named in the report as
  not travelling; the other computer then fills it in by hand.
- Without a description file, Open falls back to the usual layout: the
  collection with trips / albums / CurrentPictures beside it.
"""

from __future__ import annotations

import configparser
import os
import platform
from datetime import datetime
from pathlib import Path

MANIFEST = "speciesviewer-master.ini"

# (manifest key, settings section, settings key, what the user calls it)
FOLDERS = (
    ("trips",    "trip",            "tripsrootdirectory",    "Trips"),
    ("albums",   "virttrip",        "virttriprootdirectory", "Albums"),
    ("pictures", "currentpictures", "rootdirectory",         "Pictures (CurrentPictures)"),
    ("gpslogs",  "gpslogs",         "rootdirectory",         "GPS logs"),
)
# Settings of the master, not of a computer.
CARRIED = (("Global", "names_profile"),)
# Usual folder names beside a collection, for a master exported by nobody.
_USUAL = {"trips": ("Trips", "trips"), "albums": ("albums", "Albums", "virttrips"),
          "pictures": ("CurrentPictures",), "gpslogs": ()}


def _clean(value) -> str:
    return (value or "").replace('"', "").replace("'", "").strip()


def _relative(folder: str, master: Path) -> str | None:
    """`folder` relative to the collection folder, forward slashes; None when it
    is on another drive (cannot travel with the master)."""
    if not folder:
        return None
    try:
        rel = os.path.relpath(os.path.normpath(folder), os.path.normpath(str(master)))
    except ValueError:
        return None
    return rel.replace("\\", "/")


# ── Export ─────────────────────────────────────────────────────────────────
def export_plan(cfg, name: str) -> dict:
    """What Export would write, from this master's settings `cfg`.

    {master, name, web_root, folders: {key: (label, here, relative|None)},
     carried: {(section,key): value}, problems: [sentence]}"""
    master = Path(_clean(cfg.get("master", "masterbiotadatabase", fallback="")))
    plan = {"master": master, "name": name,
            "web_root": _clean(cfg.get("master", "masterbiotawebroot", fallback="")) or "/nature/",
            "folders": {}, "carried": {}, "problems": []}
    if not str(master) or not master.is_dir():
        plan["problems"].append("This master has no collection folder to export.")
        return plan
    for key, section, skey, label in FOLDERS:
        here = _clean(cfg.get(section, skey, fallback=""))
        if key == "gpslogs" and not here:
            continue                    # the default (CurrentPictures/gpslogs) follows the pictures
        rel = _relative(here, master) if here else None
        plan["folders"][key] = (label, here, rel)
        if here and rel is None:
            plan["problems"].append(
                f"{label}: {here} is on another drive than the master, so it does not "
                f"travel with it. Fill it in by hand on the other computer.")
    for section, key in CARRIED:
        value = _clean(cfg.get(section, key, fallback=""))
        if value:
            plan["carried"][(section, key)] = value
    return plan


def write_export(plan: dict) -> Path:
    """Write the description file; make the merge record relative. Returns the
    file written."""
    master: Path = plan["master"]
    ini = configparser.ConfigParser(interpolation=None)
    ini["master"] = {
        "name": plan["name"],
        "web_root": plan["web_root"],
        "exported": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "exported_from": f"{platform.node()} ({platform.system()})",
    }
    ini["folders"] = {key: (rel or "") for key, (_l, _h, rel) in plan["folders"].items()}
    ini["settings"] = {f"{s}.{k}": v for (s, k), v in plan["carried"].items()}
    path = master / MANIFEST
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("# Written by SpeciesViewer ▸ Export Master. Folders are relative to\n"
                "# this collection folder. Open it elsewhere with Master ▸ Masters ▸\n"
                "# Open Master from Folder…\n")
        ini.write(f)
    os.replace(tmp, path)
    pictures = plan["folders"].get("pictures", ("", "", None))[1]
    if pictures:
        from engine import master_commits
        commits = Path(master_commits.commits_path(str(master)))
        changed, _total = master_commits.relativize(str(master), pictures)
        if changed:
            import shutil
            shutil.copy2(commits, commits.with_name(
                f"master_commits_{datetime.now():%Y%m%d_%H%M%S}_pre-export.csv"))
            master_commits.relativize(str(master), pictures, apply=True)
    return path


# ── Open ───────────────────────────────────────────────────────────────────
def is_collection(folder: Path) -> bool:
    return (folder / "metadata" / "active" / "data_pictures.csv").is_file()


def find_collection(chosen: Path) -> Path | None:
    """The collection folder for what the user chose: the folder itself, or a
    collection folder directly inside it (the drive's demo/ holding master/)."""
    chosen = Path(chosen)
    if is_collection(chosen):
        return chosen
    try:
        inside = [p for p in chosen.iterdir() if p.is_dir() and is_collection(p)]
    except OSError:
        return None
    return inside[0] if len(inside) == 1 else None


def open_plan(collection: Path) -> dict:
    """This computer's settings for the master in `collection`.

    {master, name, web_root, from_file: bool, exported: str,
     folders: {key: (label, absolute|"", found: bool)}, carried, problems}"""
    collection = Path(collection)
    plan = {"master": collection, "name": "", "web_root": "/nature/", "from_file": False,
            "exported": "", "folders": {}, "carried": {}, "problems": []}
    manifest = collection / MANIFEST
    rel = {}
    if manifest.is_file():
        from utils.ini_io import read_ini
        ini = configparser.ConfigParser(interpolation=None)
        read_ini(ini, manifest)
        plan["from_file"] = True
        plan["name"] = _clean(ini.get("master", "name", fallback=""))
        plan["web_root"] = _clean(ini.get("master", "web_root", fallback="")) or "/nature/"
        when = _clean(ini.get("master", "exported", fallback=""))
        where = _clean(ini.get("master", "exported_from", fallback=""))
        plan["exported"] = " on ".join(p for p in (when, where) if p)
        rel = {k: _clean(v) for k, v in ini.items("folders")} if ini.has_section("folders") else {}
        if ini.has_section("settings"):
            for k, v in ini.items("settings"):
                section, _, key = k.partition(".")
                for cs, ck in CARRIED:          # only what is meant to travel
                    if cs.lower() == section.lower() and ck.lower() == key.lower():
                        plan["carried"][(cs, ck)] = _clean(v)
    else:
        plan["name"] = collection.parent.name or collection.name
        # The folder's name as it is on disk: on Windows and macOS "albums"
        # also finds "Albums", and the window should show what the user sees.
        try:
            on_disk = {p.name.casefold(): p.name for p in collection.parent.iterdir()
                       if p.is_dir()}
        except OSError:
            on_disk = {}
        for key, names in _USUAL.items():
            for n in names:
                if n.casefold() in on_disk:
                    rel[key] = "../" + on_disk[n.casefold()]
                    break
    for key, _section, _skey, label in FOLDERS:
        r = rel.get(key, "")
        if not r:
            if key != "gpslogs":
                plan["folders"][key] = (label, "", False)
            continue
        here = os.path.normpath(str(collection / r))
        found = os.path.isdir(here)
        plan["folders"][key] = (label, here, found)
        if not found:
            plan["problems"].append(f"{label}: {here} is not there.")
    for key in ("trips", "albums", "pictures"):
        label, here, _found = plan["folders"].get(key, ("", "", False))
        if label and not here:
            plan["problems"].append(f"{label}: not known — fill it in afterwards in "
                                    "Master ▸ Masters ▸ Repository Settings.")
    return plan


def settings_for(plan: dict) -> dict:
    """{(section, key): value} for the new master's settings file."""
    out = {("master", "masterbiotadatabase"): str(plan["master"]),
           ("master", "masterbiotawebroot"): plan["web_root"],
           ("master", "readonly"): "no",
           # Never the real website by default: a copy must not publish there.
           ("websettings", "publish_target"): "local"}
    for key, section, skey, _label in FOLDERS:
        _l, here, found = plan["folders"].get(key, ("", "", False))
        if here and found:
            out[(section, skey)] = here
    out.update(plan["carried"])
    return out


def write_settings(config_file: Path, values: dict) -> None:
    from utils.ini_io import read_ini
    config_file = Path(config_file)
    cfg = configparser.ConfigParser(interpolation=None)
    if config_file.exists():
        read_ini(cfg, config_file)
    for (section, key), value in values.items():
        if not cfg.has_section(section):
            cfg.add_section(section)
        cfg.set(section, key, value)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    with open(config_file, "w", encoding="utf-8") as f:
        cfg.write(f)


def already_open_as(collection: Path) -> str | None:
    """The name of a master on this computer that already uses `collection`."""
    from utils import masters
    from utils.config import CONFIG_FILENAME
    from utils.ini_io import read_ini
    target = os.path.normcase(os.path.normpath(str(collection)))
    try:
        data = masters.load()
    except Exception:
        return None
    for m in data["masters"]:
        f = masters.folder_of(m) / "config" / CONFIG_FILENAME
        if not f.is_file():
            continue
        cfg = configparser.ConfigParser(interpolation=None)
        try:
            read_ini(cfg, f)
        except Exception:
            continue
        mine = _clean(cfg.get("master", "masterbiotadatabase", fallback=""))
        if mine and os.path.normcase(os.path.normpath(mine)) == target:
            return m["name"]
    return None
