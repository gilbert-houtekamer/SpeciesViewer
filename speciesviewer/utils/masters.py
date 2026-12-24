"""Which master this process works on, and where that master's per-machine
files live (docs/plans/multiple_masters_plan.md).

ONE JOB: turn "the active master" into one folder — ACTIVE_DIR — under which
config/, state/, db/ and runtime/ belong to that master alone.

A master's DATA (pictures, CSVs, admin/) lives wherever the user put it; this
module only decides where its SETTINGS, remembered state and SQLite cache live.

    <app-data>/masters.json              which masters exist, which is active,
                                         which one is the main master
    <app-data>/config, state, db, ...    folder "." — the master that existed
                                         before masters.json did
    <app-data>/masters/<name>/...        every master created afterwards

All masters are equal; "main" is a flag that moves. No masters.json means one
master, "Main", folder "." — today's layout, so nothing moves.

INVARIANT: a process opens the folder of exactly ONE master, chosen once at
import. SV_MASTER (environment) overrides masters.json; it is set here for the
whole process, so every batch step the GUI launches inherits the same master
even if masters.json changes meanwhile. Switching master = restart.

Imported by utils.config before anything else is read — so no logging and no
import of utils.config here.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from utils.cache_paths import app_data_dir
from utils.mac_files import rmtree as mac_rmtree  # tolerates the Mac's ._ files

ENV_VAR = "SV_MASTER"
MASTERS_FILE = app_data_dir() / "masters.json"
_DEFAULT = {"active": "Main",
            "masters": [{"name": "Main", "folder": ".", "main": True}]}


class MasterError(RuntimeError):
    """masters.json unreadable, or a master name that does not exist. Raised
    rather than silently falling back to the main master: working on the
    wrong master without knowing it is the one thing this module must prevent."""


def load() -> dict:
    """masters.json as a dict; the one-master default when the file is absent."""
    if not MASTERS_FILE.exists():
        return json.loads(json.dumps(_DEFAULT))
    try:
        data = json.loads(MASTERS_FILE.read_text(encoding="utf-8"))
        names = [m["name"] for m in data["masters"]]
        mains = [m for m in data["masters"] if m.get("main")]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise MasterError(f"{MASTERS_FILE} cannot be read ({e}). "
                          "Fix or remove it; removing it means one master, 'Main'.")
    if len(mains) != 1 or len(set(names)) != len(names):
        raise MasterError(f"{MASTERS_FILE}: need exactly one main master and "
                          f"unique names, found {names} (main: "
                          f"{[m['name'] for m in mains]}).")
    return data


def save(data: dict) -> None:
    """Write masters.json atomically (tmp + replace)."""
    MASTERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MASTERS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, MASTERS_FILE)


def find(data: dict, name: str) -> dict:
    for m in data["masters"]:
        if m["name"] == name:
            return m
    raise MasterError(f"No master named {name!r}. Known: "
                      f"{', '.join(m['name'] for m in data['masters'])}.")


def folder_of(master: dict) -> Path:
    return app_data_dir() / master["folder"]


def _folder_name(name: str) -> str:
    """A folder name that is valid on Windows, macOS and Linux."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return safe or "master"


def _new_folder(data: dict, name: str) -> str:
    """A folder (relative to app-data) that no master uses and does not exist."""
    used = {m["folder"].lower() for m in data["masters"]}
    base = f"masters/{_folder_name(name)}"
    folder, n = base, 2
    while folder.lower() in used or (app_data_dir() / folder).exists():
        folder, n = f"{base} {n}", n + 1
    return folder


def check_new_name(name: str) -> str:
    """The stripped name, or MasterError when it is empty or taken. Separate so
    a caller can check BEFORE doing work it would otherwise have to undo."""
    name = name.strip()
    if not name:
        raise MasterError("A master needs a name.")
    if any(m["name"].lower() == name.lower() for m in load()["masters"]):
        raise MasterError(f"A master named {name!r} already exists.")
    return name


def add(name: str) -> dict:
    """Register a new, empty master (not main, not active). Its folder is
    created on first use. Returns the new entry."""
    name = check_new_name(name)
    data = load()
    entry = {"name": name, "folder": _new_folder(data, name), "main": False}
    data["masters"].append(entry)
    save(data)
    return entry


# Sections that describe a COLLECTION (where its data lives, where it is
# published, what is open in it) rather than this computer. "Copy machine
# settings" leaves these out, so a new master never points at another
# master's data or website.
COLLECTION_SECTIONS = ("master", "trip", "virttrip", "project", "repository",
                       "Repositories", "websettings", "currentpictures",
                       "gpslogs", "addmaster", "utilities")


def create(name: str, copy_machine_settings_from: Path | None = None) -> dict:
    """Register a new master (not main, not active). With
    `copy_machine_settings_from` (the main master's sv_config file) its config
    starts as a copy of that file minus COLLECTION_SECTIONS — DxO path,
    exiftool workers, window sizes, but no paths to data and no website.
    Without it, the config starts with nothing but the website choice, as for
    a brand-new user. Never copies state/ or db/.

    Either way the new master's website is on this computer: the safe choice
    (nothing is uploaded), and the setup checklist does not stop at it. A web
    server is chosen later in Settings."""
    import configparser
    from utils.config import CONFIG_FILENAME
    from utils.ini_io import read_ini
    entry = add(name)
    cfg = configparser.ConfigParser()   # same parser settings as utils.config
    if copy_machine_settings_from:
        read_ini(cfg, copy_machine_settings_from)
        for section in COLLECTION_SECTIONS:
            cfg.remove_section(section)
    else:
        # What utils.config writes for a master that has no config yet.
        cfg.read_string("[Global]\nconfig_version=1.0\nusername=\n"
                        "[Repositories]\nrepo_paths=\n")
    cfg.add_section("websettings")
    cfg.set("websettings", "publish_target", "local")
    dest = folder_of(entry) / "config" / CONFIG_FILENAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        cfg.write(f)
    return entry


def main_master(data: dict) -> dict:
    return next(m for m in data["masters"] if m.get("main"))


def make_main(name: str) -> None:
    """Move the "main" flag to `name`. Exactly one master is main, always."""
    data = load()
    target = find(data, name)
    for m in data["masters"]:
        m["main"] = m is target
    save(data)


def rename(old: str, new: str) -> None:
    """Change a master's display name. Its folder keeps its name. When `old`
    is the master THIS process has open, the process follows (ACTIVE and
    SV_MASTER) — otherwise the next batch step would ask for a master that no
    longer exists, and stop."""
    new = new.strip()
    if not new:
        raise MasterError("A master needs a name.")
    data = load()
    entry = find(data, old)
    if any(m is not entry and m["name"].lower() == new.lower() for m in data["masters"]):
        raise MasterError(f"A master named {new!r} already exists.")
    entry["name"] = new
    if data["active"] == old:
        data["active"] = new
    save(data)
    if ACTIVE["name"] == old:
        ACTIVE["name"] = new
        os.environ[ENV_VAR] = new


def trash_dir() -> Path:
    return app_data_dir() / ".trash"


def remove(name: str) -> Path:
    """Zip a master's app-data folder to .trash, verify the zip, then delete
    the folder and its entry. Returns the zip. Never touches the master's
    DATA (pictures, CSVs) — only its settings, state and cache here.

    Refused for the main master, and for the one that is open (here or as
    the next start's). db/*.db is left out of the zip: it is rebuilt from the
    CSVs and can be hundreds of MB. The pending-writes log beside it is kept.
    The local website (website/) is left out too and deleted: it is a copy
    the collection publishes again, and took a 4 GB zip and minutes for
    Taxonomy 3 (Gilbert, 2026-10-18: a master is hardly ever restored)."""
    import shutil
    import time
    import zipfile
    data = load()
    entry = find(data, name)
    if entry.get("main"):
        raise MasterError(f"“{name}” is the main master. Make another master "
                          "the main one first.")
    if name in (ACTIVE["name"], data["active"]):
        raise MasterError(f"“{name}” is open. Switch to another master first.")
    folder = folder_of(entry)
    if folder.resolve() == app_data_dir().resolve():
        raise MasterError(f"“{name}” uses the shared app-data folder and "
                          "cannot be removed this way.")
    trash_dir().mkdir(parents=True, exist_ok=True)
    zip_path = trash_dir() / f"master {_folder_name(name)} {time.strftime('%Y-%m-%d %H%M%S')}.zip"
    def _kept(p):
        rel = p.relative_to(folder).parts
        return not (rel[0] == "website" or (p.parent.name == "db" and p.suffix == ".db"))
    files = [p for p in folder.rglob("*") if p.is_file() and _kept(p)] if folder.exists() else []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(_ENTRY_FILE, json.dumps(entry, indent=2, ensure_ascii=False))
        for p in files:
            z.write(p, p.relative_to(folder))
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad or len(z.namelist()) != len(files) + 1:
            raise MasterError(f"The backup {zip_path} did not verify ({bad or 'file count'}); "
                              "nothing was removed.")
    data["masters"].remove(entry)
    save(data)
    if folder.exists():
        mac_rmtree(folder)
    return zip_path


_ENTRY_FILE = "masters-entry.json"


def trashed_masters() -> list[tuple[Path, dict]]:
    """The removed masters that can be restored: (zip, its masters.json
    entry), newest first. Anything in .trash that is not a master zip is
    ignored."""
    import zipfile
    found = []
    for z in sorted(trash_dir().glob("master *.zip"), key=lambda p: p.stat().st_mtime,
                    reverse=True) if trash_dir().exists() else []:
        try:
            with zipfile.ZipFile(z) as zf:
                found.append((z, json.loads(zf.read(_ENTRY_FILE).decode("utf-8"))))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue
    return found


def restore(zip_path: Path) -> dict:
    """Bring a removed master back: its old name (or "<name> (restored)" when
    that is taken), a fresh folder, never main. The zip is deleted only after
    the files are out and the entry is saved — the restored folder is then
    the copy. Returns the new entry."""
    import zipfile
    data = load()
    with zipfile.ZipFile(zip_path) as zf:
        old = json.loads(zf.read(_ENTRY_FILE).decode("utf-8"))
        taken = {m["name"].lower() for m in data["masters"]}
        name, n = old["name"], 1
        while name.lower() in taken:
            name = f"{old['name']} (restored)" if n == 1 else f"{old['name']} (restored {n})"
            n += 1
        entry = {"name": name, "folder": _new_folder(data, name), "main": False}
        folder = folder_of(entry).resolve()
        for member in zf.namelist():
            if member == _ENTRY_FILE:
                continue
            target = (folder / member).resolve()
            if folder not in target.parents:
                raise MasterError(f"{zip_path.name}: unexpected path {member!r}; nothing restored.")
        folder.mkdir(parents=True)
        zf.extractall(folder, [m for m in zf.namelist() if m != _ENTRY_FILE])
    data["masters"].append(entry)
    save(data)
    zip_path.unlink()
    return entry


def set_active(name: str) -> None:
    """Make `name` the master the NEXT start opens. The running process keeps
    its own (see INVARIANT)."""
    data = load()
    find(data, name)
    data["active"] = name
    save(data)


def _resolve() -> tuple[dict, Path]:
    data = load()
    name = os.environ.get(ENV_VAR) or data.get("active") or "Main"
    master = find(data, name)
    os.environ[ENV_VAR] = name        # every child process: the same master
    return master, folder_of(master)


ACTIVE, ACTIVE_DIR = _resolve()
IS_MAIN = bool(ACTIVE.get("main"))
# The master that existed before masters.json: the only one whose files were
# ever in the repository root, so the only one the old-location migration is for.
IS_LEGACY_FOLDER = ACTIVE["folder"] in (".", "")


def banner_text() -> str:
    """What the window says about the master: "" for the main master (no
    change to its look), otherwise the master's name — not "test": a second
    master may be a real one (birds and plants)."""
    return "" if IS_MAIN else ACTIVE["name"]


def title_name() -> str:
    """The master's name for the window title: shown whenever this computer
    has more than one master — also for the main one (on the Mac the Demo
    master was the main master, and the title gave no hint which was open),
    and for a main master renamed from "Main" (Master ▸ Masters ▸ Rename).
    "" for a single master still called "Main": its title looks as before."""
    if not IS_MAIN or ACTIVE["name"] != "Main":
        return ACTIVE["name"]
    try:
        return ACTIVE["name"] if len(load()["masters"]) > 1 else ""
    except Exception:
        return ""


def first_start() -> bool:
    """True exactly once per master: on the first start in which this asks.
    Records the start in masters.json, so the next start answers False. For
    the orange strip — a clear signal right after creating or switching to a
    master, not a nag on every start of a master you keep (birds, plants)."""
    data = load()
    entry = find(data, ACTIVE["name"])
    if entry.get("started"):
        return False
    entry["started"] = True
    save(data)
    return True


def describe() -> str:
    """One line for the start-up log."""
    role = "the main master" if IS_MAIN else "not the main master"
    return f"Master: {ACTIVE['name']} — {role} — settings in {ACTIVE_DIR}"


if __name__ == "__main__":
    # Until the Master menu exists:  python -m utils.masters list | add NAME | use NAME
    import sys
    cmd, *rest = sys.argv[1:] or ["list"]
    if cmd == "add" and rest:
        print(f"Added: {add(' '.join(rest))}")
    elif cmd == "use" and rest:
        set_active(" ".join(rest))
        print(f"Next start opens: {' '.join(rest)}")
    elif cmd == "list":
        d = load()
        for m in d["masters"]:
            flags = (" [main]" if m.get("main") else "") + \
                    (" [active]" if m["name"] == d["active"] else "")
            print(f"{m['name']}{flags}  ->  {folder_of(m)}")
    else:
        print(__doc__.split("\n\n")[0])
        print("usage: python -m utils.masters list | add NAME | use NAME")
