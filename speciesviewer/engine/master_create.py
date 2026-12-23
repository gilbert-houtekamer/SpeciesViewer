"""Create a new, empty master collection in a folder (docs/plans/setup_checklist_plan.md).

ONE JOB: turn an empty folder into a master collection (make_collection) and
point a master's settings at it — the open master's (create_master_collection,
Setup Checklist ▸ Create…) or a new one's (point_master_at, New Test Master).
It reuses Create Trip's module (batch/sv1MakeReposity.py):
with [master] MasterBiotaDatabase empty, that module makes the folder THE
master — data skeleton, starter species list, local web pages.

INVARIANT: never in a folder that holds anything. sv1MakeReposity copies the
empty CSVs into metadata/active/, so pointed at an existing collection it
would overwrite its data_pictures.csv and species list.

No website is needed: the web root is left empty, so nothing is uploaded.
"""

from __future__ import annotations

import configparser
import logging
from pathlib import Path

from utils.config import _config, persist_config

logger = logging.getLogger("speciesviewer")


class CreateMasterError(RuntimeError):
    pass


def check_folder(folder: Path) -> None:
    """Raise CreateMasterError unless `folder` is new or empty."""
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise CreateMasterError(
            f"{folder} is not empty. Choose an empty folder, or a new one — "
            "creating a master in a folder that holds files could overwrite them.")


def make_collection(folder, second: str = "nl") -> None:
    """Build the collection in `folder` — data skeleton, starter species list,
    local web pages — WITHOUT touching any master's settings, so it serves both
    the open master (create_master_collection) and a master that is only being
    registered (New Test Master). The module gets an explicit config: this
    folder is THE master (MasterBiotaDatabase empty) and has no web root, so
    nothing is uploaded. `second` is the master's second language
    (utils/languages.py: a code, or "none" = English only), chosen once, here."""
    from batch import sv1MakeReposity
    from utils.languages import write_setting
    folder = Path(folder)
    check_folder(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # The language first: the starter pages below are built in it (an
    # English-only master gets no Dutch pages).
    write_setting(folder, second)
    cfg = configparser.ConfigParser()
    # The starter pages are BUILT with the web root they will live under (else
    # their links lose /nature/ and point at the site's top level — found by
    # crawling the local website, 2026-10-11), but NOT published here: New Master
    # makes a collection for a master that is not the open one, whose website is
    # elsewhere. engine.site_init supplies them once that master has a website.
    web_root = collection_settings(folder)["masterbiotawebroot"]
    cfg["repository"] = {"BiotaDatabase": str(folder), "BiotaWebRoot": web_root,
                         "ReferenceSpecies": str(folder / "metadata" / "active" / "species.csv")}
    cfg["master"] = {"MasterBiotaDatabase": "", "MasterBiotaWebRoot": web_root}
    cfg["project"] = {"PictureDirectory": ""}
    cfg["websettings"] = {"Sftppwd": ""}
    cfg["utilities"] = {"build_only": "yes"}
    sv1MakeReposity.main(None, cfg)
    logger.info(f"New master collection created in {folder}.")


# What a master's settings say about its own collection. readonly "no": a
# collection you just made is yours to edit (the default "yes" is for a machine
# that holds only part of someone's master). Web root "/nature/": the site
# layout SpeciesViewer assumes elsewhere (utils/batch_config's fallback) — the
# master's pages need their own place on the website, local or on a server,
# so trips (/trips/<trip>/) cannot collide with them.
def collection_settings(folder) -> dict:
    return {"masterbiotadatabase": str(folder), "masterbiotawebroot": "/nature/",
            "readonly": "no"}


def create_master_collection(folder, second: str = "nl") -> None:
    """Create the collection in `folder` and point the OPEN master at it.
    The setting is only changed after the collection exists."""
    make_collection(folder, second)
    for key, value in collection_settings(folder).items():
        _config.set("master", key, value)
    persist_config()


# Where a master's other folders go, beside its collection — only for the
# suggested layout <base>/<master>/nature; a collection anywhere else gets no
# siblings (the Setup Checklist then suggests per-master folders).
_SIBLINGS = {("trip", "tripsrootdirectory"): "trips",
             ("virttrip", "virttriprootdirectory"): "albums",
             ("currentpictures", "rootdirectory"): "CurrentPictures"}


def sibling_folders(collection) -> dict | None:
    collection = Path(collection)
    if collection.name.lower() != "nature":
        return None
    return {key: collection.parent / name for key, name in _SIBLINGS.items()}


def point_master_folders(config_file, collection) -> None:
    """Give a NEW master its own trips, albums and pictures folders beside its
    collection (made here), so it never shares them with another master."""
    from utils.ini_io import read_ini
    sib = sibling_folders(collection)
    if not sib:
        return
    config_file = Path(config_file)
    cfg = configparser.ConfigParser()
    if config_file.exists():
        read_ini(cfg, config_file)
    for (section, key), folder in sib.items():
        folder.mkdir(parents=True, exist_ok=True)
        if not cfg.has_section(section):
            cfg.add_section(section)
        cfg.set(section, key, str(folder))
    with open(config_file, "w", encoding="utf-8") as f:
        cfg.write(f)


def point_master_at(config_file, folder) -> None:
    """Point ANOTHER master's settings file at the collection in `folder`
    (New Test Master: the new master is not the one this process has open).
    Creates the file when the master has none yet."""
    from utils.ini_io import read_ini
    config_file = Path(config_file)
    cfg = configparser.ConfigParser()
    if config_file.exists():
        read_ini(cfg, config_file)
    if not cfg.has_section("master"):
        cfg.add_section("master")
    for key, value in collection_settings(folder).items():
        cfg.set("master", key, value)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    with open(config_file, "w", encoding="utf-8") as f:
        cfg.write(f)
