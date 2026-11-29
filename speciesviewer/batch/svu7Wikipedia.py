#!/usr/bin/env python3
"""Get Wikipedia texts for the master's species — the fetch step of backlog 4.4.

ONE JOB: fill the master's Wikipedia store (engine/wikipedia_info) for every
species that has master pictures: the English article's opening paragraph, its
link, a small range map, the IUCN status and the Observation.org number.

INVARIANT: writes only <master>/metadata/wikipedia/. Saves after every 100
species, so a run that stops keeps what it fetched. By default only species
never fetched are asked; [utilities] wikipedia_all = 1 also refreshes the ones
fetched more than a year ago.

    python batch/svu7Wikipedia.py [--config svconfig.ini] [--all]
"""
from __future__ import annotations

import argparse
import configparser
import csv
import logging
import os
import sys
import time

if __name__ == "__main__":
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from engine.exceptions import SVException
from engine import wikipedia_info as wi
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path

logger = logging.getLogger("speciesviewer")
CHUNK = 100


def pictured_species(master_root: str) -> list[str]:
    """Scientific names (lower case) of the species with master pictures."""
    path = os.path.join(master_root, "metadata", "active", "species.csv")
    out = set()
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if (r.get("Level") == "Level.SPECIES"
                    and int(r.get("iPictureCollectionCount") or 0) > 0
                    and not (r.get("TargetPath") or "").startswith("topics/")
                    and (r.get("ScientificName") or "").strip()):
                out.add(r["ScientificName"].strip().lower())
    return sorted(out)


def main(args, config):
    t0 = time.time()
    master = (config.get("master", "MasterBiotaDatabase", fallback="")
              or config.get("repository", "BiotaDatabase", fallback="")).strip("'\"")
    if not master or not os.path.isdir(master):
        raise SVException(f"Master not found: {master!r}")
    everything = config.get("utilities", "wikipedia_all", fallback="0").strip() == "1"

    names = pictured_species(master)
    todo = wi.due(master, names, older_than_days=365 if everything else 10 ** 6)
    logger.info(f"Wikipedia: {len(names)} species with pictures, {len(todo)} to look up"
                + (" (including those older than a year)" if everything else " (not looked up before)"))
    if not todo:
        return f"Wikipedia: all {len(names)} species were already looked up — nothing to do."

    rows = dict(wi.load(master))
    maps = wi.store_dir(master) / "maps"
    found = with_map = 0
    for i in range(0, len(todo), CHUNK):
        part = todo[i:i + CHUNK]
        try:
            got = wi.lookup(part, maps)
        except Exception as e:
            # Kept: everything saved so far. Start again later and it goes on
            # from here (only what is not looked up yet is asked).
            msg = (f"Wikipedia: stopped after {i} of {len(todo)} species — Wikipedia did not "
                   f"answer ({e}). What was found so far is kept; press Start again later "
                   f"and it continues where it stopped.")
            logger.warning(msg)
            raise SVException(msg) from e
        rows.update(got)
        wi.save(master, rows)
        found += sum(r["Found"] == "yes" for r in got.values())
        with_map += sum(bool(r["MapFile"]) for r in got.values())
        done = i + len(part)
        elapsed = time.time() - t0
        left = elapsed / done * (len(todo) - done)
        logger.info(f"  Wikipedia: {done} of {len(todo)} looked up, {found} with an article, "
                    f"{with_map} with a range map — {elapsed / 60:.0f} min so far, "
                    f"about {left / 60:.0f} min left")
    missing = len(wi.due(master, todo, older_than_days=10 ** 6)) if not everything else 0
    again = (f" {missing} did not answer and are tried again at the next Start." if missing else "")
    msg = (f"Wikipedia: {len(todo)} species looked up — {found} with an article, "
           f"{with_map} with a range map.{again} "
           f"Time: {(time.time() - t0) / 60:.1f} min. The species pages show it after the next "
           f"website build.")
    logger.info(msg)
    return msg


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.environ.get("SVCONFIG") or str(svconfig_path()))
    ap.add_argument("--all", action="store_true", help="also refresh texts older than a year")
    a = ap.parse_args()
    cfg = configparser.ConfigParser()
    read_ini(cfg, a.config)
    if a.all:
        if not cfg.has_section("utilities"):
            cfg.add_section("utilities")
        cfg["utilities"]["wikipedia_all"] = "1"
    logging.basicConfig(level=logging.INFO)
    print(main(a, cfg))
