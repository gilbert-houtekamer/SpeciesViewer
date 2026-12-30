#!/usr/bin/env python3

# Synchronize crop and exposure edits between DxO PhotoLab (.dop) and Lightroom (.xmp) sidecar files.

import argparse
import configparser
import os
import sys
import time
import logging
from utils.raw_extensions import RAW_OR_HEIC
from utils.runtime_files import svconfig_path

# add directory to python path (only when run as executable)
if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

from engine.sidecarlib import sync_sidecars
import engine.projectlib
from utils.ini_io import read_ini

RAW_EXTENSIONS = RAW_OR_HEIC  # canonical table — see utils/raw_extensions.py
logger = logging.getLogger("speciesviewer")


def main(args, config):
    starttime = time.time()
    MyProject = engine.projectlib.Project(
        config.get("repository", "BiotaDatabase"),
        config.get("project", "PictureDirectory"),
        config.get("repository", "BiotaWebRoot"),
    )

    picture_dir = MyProject.getProjectPath()
    if not os.path.isdir(picture_dir):
        logger.warning(f"Directory {picture_dir} cannot be found.")
        return

    logger.info(f"Scanning for sidecars in {picture_dir} ...")

    dop_to_xmp = 0
    xmp_to_dop = 0
    no_dop = []
    skipped = 0

    for root, dirs, files in os.walk(picture_dir):
        for filename in files:
            _, ext = os.path.splitext(filename)
            if ext.lower() in RAW_EXTENSIONS:
                raw_path = os.path.join(root, filename)
                result = sync_sidecars(raw_path)
                if result == "NO_DOP":
                    no_dop.append(filename)
                elif result:
                    logger.info(f"  {filename}: {result}")
                    if result.startswith("DOP->XMP"):
                        dop_to_xmp += 1
                    else:
                        xmp_to_dop += 1
                else:
                    skipped += 1

    total_synced = dop_to_xmp + xmp_to_dop
    totaltime = time.time() - starttime

    summary_lines = []
    if dop_to_xmp:
        msg = f"Synced DOP\u2192XMP: {dop_to_xmp} file(s)  \u2192 reload metadata in Lightroom."
        logger.info(msg)
        summary_lines.append(msg)
    if xmp_to_dop:
        msg = f"Synced XMP\u2192DOP: {xmp_to_dop} file(s)  \u2192 read sidecars in PhotoLab."
        logger.info(msg)
        summary_lines.append(msg)
    if not total_synced:
        msg = f"No sidecar changes detected ({skipped} file(s) checked, {totaltime:.1f}s)."
        logger.info(msg)
        summary_lines.append(msg)
    if no_dop:
        msg = f"No DOP found for {len(no_dop)} file(s) \u2192 add to PhotoLab first, then re-run sync."
        logger.warning(msg)
        summary_lines.append(msg)
        for filename in no_dop:
            logger.warning(f"    {filename}")

    from utils.photolab_process import photolab_running
    if photolab_running():
        msg = ("PhotoLab is running, and it saves its changes only about once a minute. "
               "Changed something there just now? Then run this again in a minute.")
        logger.info(msg)
        summary_lines.append(msg)

    return "\n".join(summary_lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="svu5SyncSidecars")
    parser.add_argument(
        "--config",
        type=str,
        default=os.environ.get("SVCONFIG") or str(svconfig_path()),
        help="Module Configuration File",
    )
    args = parser.parse_args()
    config = configparser.ConfigParser()
    read_ini(config, args.config)
    logging.basicConfig(level=logging.INFO)
    try:
        main(args, config)
    except Exception as e:
        logger.warning(f"{parser.description} failed: {e}")
    else:
        logger.info(f"{parser.description} succeeded")
