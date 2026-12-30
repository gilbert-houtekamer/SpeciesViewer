#!/usr/bin/env python3

# Scan the files in a directory, and keep selected EXIF properties in a CSV file.
#
# The files are specified in "svReadDir.ini" file, 
# currently stored in INI_LOCATION relative to program code.
#

import argparse
import configparser
import csv
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
import exiftool
import logging
from utils.raw_extensions import (is_raw, RAW, JPEG, CAMERA_PHOTO, PICTURE,
                                  SIDECAR, VIDEO, bare)

# add directory to python path (only when run as executable)
if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

from engine import COLUMN_NAMES, SELECTED_FIELDS, SVException
from engine.capture_time import capture_datetime_str
import engine.projectlib
from engine.focus_distance import focus_distance
from engine.handling import deriveUniquePictureName, relativize_path
from engine.exif_writer import exiftool_write
import engine.exceptions
import engine.statemachine
import engine.exifcache as exifcache
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path
from utils.exiftool_path import exe as exiftool_exe

# What a day folder may contribute to the trip data: pictures, video, and the
# sidecars that belong to one. From the ONE table (utils/raw_extensions.py).
#
# This used to be a three-item DENY list ('txt', 'ico', 'html'), which meant any
# other file dropped into a day folder became a picture — with no image, no GPS
# and no species. A manifest.json copied in from the laptop duly turned up in the
# culling grid as a card titled "manifest", flagged for missing GPS (2026-09-22).
# A deny list cannot be complete; the question "is this a picture?" already has an
# answer in one place.
#
# An allow list CAN be too narrow, though, and that is how 218 Nikon .nrw raws
# were once left behind in silence — so everything it rejects is counted and
# reported, exactly as the card ingest reports what it did not copy.
KNOWN_EXTENSIONS = bare(PICTURE | VIDEO | SIDECAR)


def _append_dop_rows(all_rows, root, recurse):
    """DxO .dop sidecars carry the edit recipe (crop, light, …) to regenerate
    the JPG from the RAW — small and worth keeping in the master. exiftool emits
    no row for them, so enumerate them here and synthesise minimal rows. They
    derive the RAW's UniquePictureName, so they group under the RAW's picture and
    get copied into the biota tree with it (projectlib copies every file in a
    picture's Files list)."""
    seen = {(r.get("File:Directory", ""), r.get("File:FileName", "")) for r in all_rows}
    added = 0
    for dirpath, dirs, files in os.walk(root):
        # Skip dot-folders and housekeeping dirs (e.g. _dup_trash) so a trashed
        # duplicate .dop isn't re-added — matches the main scan in exifcache.partition.
        dirs[:] = [d for d in dirs
                   if not d.startswith(".") and d.lower() not in exifcache.SKIP_DIRS]
        if not recurse:
            dirs[:] = []
        directory = dirpath.replace("\\", "/")
        for fn in files:
            if not fn.lower().endswith(".dop") or (directory, fn) in seen:
                continue
            if fn.startswith("._"):
                continue        # a Mac's shadow file ('._X.ORF.dop'), not a recipe
            all_rows.append({
                "File:FileName": fn,
                "File:Directory": directory,
                "WindowsExtension": "dop",
                "WindowsFileName": directory + "/" + fn,
                "UniquePictureName": deriveUniquePictureName(fn),
            })
            added += 1
    if added:
        logger.debug(f"Included {added} DxO .dop recipe sidecar(s).")
    return added
# Real photo types whose Headline/Description we translate. Excludes PNG etc.,
# so Apple's auto "Screenshot" headline on a .PNG isn't flagged. Mirrors
# qt/gui/trip_overview.py PHOTO_EXTENSIONS.
TRANSLATABLE_EXTENSIONS = bare(CAMERA_PHOTO)  # canonical table — see utils/raw_extensions.py
logger = logging.getLogger("speciesviewer")


def _warn_dateless(all_rows, extensions):
    """A picture without a capture date cannot be placed in a day, so the blog
    leaves it out. WhatsApp and other forwarded pictures lose their date — and
    are usually not the user's own photo either. One line in total, one name per
    picture (UPN), not per file: the _DxO.jpg twin has no date either. Returns
    the names warned about."""
    dateless = {}
    for r in all_rows:
        if (not r.get("EXIF:DateTimeOriginal")
                and r.get("WindowsExtension", "") in extensions):
            dateless.setdefault(r.get("UniquePictureName", ""), r.get("File:FileName", "?"))
    names = list(dateless.values())
    if names:
        shown = ", ".join(names[:5]) + (", …" if len(names) > 5 else "")
        logger.warning(
            f"No capture date on {len(names)} picture(s): {shown} — these stay "
            f"out of the blog. WhatsApp downloads and pictures received from "
            f"others usually have no date; use the original file from the "
            f"camera or phone.")
        for n in names:
            logger.debug(f"No capture date: {n}")
    return names


def _report_unverified_translations(MyProject, all_rows):
    """Log each Headline/Description text whose translation isn't human-verified
    yet. Pure cache lookup — no prompt, no network. Normalization matches the
    blog render (Headline raw; Description with a leading '#' stripped) so the
    crc keys line up. Feeds the trip-overview "Translations" count."""
    ct = getattr(MyProject, "ct", None)
    if ct is None:
        return
    texts = set()
    for r in all_rows:
        if (r.get("WindowsExtension") or "").lower() not in TRANSLATABLE_EXTENSIONS:
            continue  # skip PNG screenshots etc. — only types we support
        h = r.get("XMP:Headline") or ""
        if h != "":
            texts.add(h)
        d = r.get("XMP:Description") or ""
        if d != "":
            if d[0:1] == "#":
                d = d[1:]
            texts.add(d)
    unverified = sorted(t for t in texts if not ct.is_verified(t))
    if unverified:
        logger.info(f"{len(unverified)} text(s) still need translation validation:")
        for t in unverified:
            snippet = t if len(t) <= 80 else t[:77] + "..."
            logger.info(f"   not validated: {snippet}")

def _drop_crops_removed_in_photolab(root, recurse):
    """Before the day is read, and long before it is copied to the master: only this
    computer knows that a crop was taken out in PhotoLab (sidecarlib.drop_taken_out)."""
    from engine.sidecarlib import drop_taken_out
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]      # not the .trash
        for f in files:
            if is_raw(f):
                gone = drop_taken_out(os.path.join(folder, f))
                if gone:
                    logger.info(f"{f}: {' and '.join(gone)} removed in PhotoLab; "
                                f"now also gone from its .xmp.")
        if not recurse:
            break


def main(args, config):
    starttime = time.time()
    MyProject = engine.projectlib.Project(config.get("repository","BiotaDatabase"), 
                                          config.get("project","PictureDirectory"),
                                          config.get("repository","BiotaWebRoot"))  
    
    logger.debug(f'Will read files recursively from {MyProject.getProjectPath()}.')
    dop_added = 0
    # logging.basicConfig(level=logging.DEBUG)
    # exiftool.ExifTool.__init__(None, common_args=['-G'])
    # ExifToolHelper(check_execute=True) raises on any non-zero exit
    # status — including the routine status=1 that exiftool emits when
    # there are non-fatal warnings (very common at large file counts:
    # unreadable thumbnails, ignorable extensions, etc.). The JSON
    # payload is still on stdout in that case, so we'd rather see the
    # data than discard it.
    # -charset utf8 / filename=utf8 makes exiftool interpret file contents and
    # filenames as UTF-8 (instead of the Windows local code page). encoding="utf-8"
    # is also required: without it, pyexiftool decodes the subprocess pipe via
    # locale.getpreferredencoding() (cp1252 on Windows), so even when exiftool
    # outputs UTF-8 we'd see mojibake (e.g. ü → Ã¼). Both are needed.
    with exiftool.ExifToolHelper(
        executable=exiftool_exe(),
        logger=logging.getLogger("speciesviewer"),
        common_args=["-G", "-charset", "utf8", "-charset", "filename=utf8"],
        encoding="utf-8",
        check_execute=False,
    ) as et:
        if not os.path.isdir(MyProject.getProjectPath()):
            raise SVException(f"Directory {MyProject.getProjectPath()} cannot be found, or refers to a file.")

        logger.info("Reading the pictures in the day folder — this may take a while…")
        file_extension_count = {}
        # Files the allow list rejected: {ext: count}, plus the first few names,
        # so "not a picture" is always something you can look at and judge.
        ignored_extensions: dict = {}
        ignored_names: list = []

        # EXIF read via the global cache (engine/exifcache.py). Immutable files
        # (RAW/HEIC) and untouched mutable sidecars are served from cache; only
        # new or edited files are sent to exiftool. --no-cache reproduces the
        # old full scan (reads nothing, writes nothing); --rebuild-cache
        # re-reads everything and rewrites the cache.
        fingerprint = exifcache.field_fingerprint(SELECTED_FIELDS)
        cache_path = exifcache.exif_cache_path(config)
        if getattr(args, "no_cache", False):
            cache, persist = exifcache.new_cache(), False
        elif getattr(args, "rebuild_cache", False):
            logger.info("EXIF cache: --rebuild-cache, re-reading all files.")
            cache, persist = exifcache.load_cache(cache_path), True
            cache.clear()
        else:
            cache, persist = exifcache.load_cache(cache_path), True

        root = MyProject.getProjectPath()
        # Recurse into sub-directories by default (a trip day with no subdirs is
        # unaffected). The Add-to-Master micro-trip sets [project] Recurse=0 to
        # read just the chosen folder's own pictures.
        recurse = config.getboolean("project", "Recurse", fallback=True)
        _drop_crops_removed_in_photolab(root, recurse)
        hits, misses, stats = exifcache.partition(root, cache, fingerprint, recurse)
        # Split the uncached files across N parallel exiftool workers. N scales
        # per-machine (physical-core count, capped) and down for small folders —
        # see engine.exifcache.auto_worker_count. `et` is reused as the primary
        # worker, so the single-worker case is byte-for-byte the old path.
        workers = exifcache.auto_worker_count(
            len(misses), config.get("performance", "exif_workers", fallback="auto"))
        try:
            fresh = []
            for batch in exifcache.read_metadata_parallel(
                    misses, SELECTED_FIELDS, workers, et):
                fresh.extend(batch)
        except Exception as e:
            raise SVException(f"No files found in the directory {root}\nError {e}: {e.stderr}{e.stdout}.")
        if misses and workers > 1:
            logger.debug(f"EXIF read split across {workers} parallel exiftool workers.")
        metadata = hits + fresh
        if persist:
            exifcache.update(cache, fresh, fingerprint)
            # LRU sweep: drop entries not seen in the last 90 days (old trips /
            # deleted files) so the day/trip cache stays trip-sized. Active paths
            # were just stamped by partition()/update(), so they never age out.
            evicted = exifcache.prune_expired(cache)
            if evicted:
                logger.info(f"EXIF cache: pruned {evicted:,} stale entries "
                            f"(unused > {exifcache.CACHE_TTL_DAYS} days).")
            # The cache is a pure optimization — a failed save (e.g. a Dropbox/AV
            # lock that outlasts the retries) must NOT cost us the directory read.
            # Log and continue; the next scan re-reads the un-cached files.
            try:
                exifcache.save_cache(cache_path, cache)
            except (OSError, exifcache.sqlite3.Error) as e:
                logger.warning(f"EXIF cache not saved ({e}); the next scan will "
                               f"re-read those files. Read continues.")
        cache.close()

        datafilelocation = MyProject.getMetaDirReview()
        os.makedirs(datafilelocation, exist_ok=True)
        datafilelocation = os.path.join(datafilelocation, "data_files.csv")

        metadatareadertime = time.time() - starttime
        total_hits = stats["imm_hit"] + stats["mut_hit"]
        logger.debug(
            f"Reading EXIF metadata took {metadatareadertime:.1f} seconds for "
            f"{len(metadata)} files ({total_hits} from cache, {len(misses)} read)."
        )
        logger.debug(f"EXIF cache: immutable {stats['imm_hit']}h/{stats['imm_miss']}m, "
                     f"mutable {stats['mut_hit']}h/{stats['mut_miss']}m.")

        # Build all rows first (needed for GPS backfill)
        all_rows = []
        for d in metadata:
            row = {}
            for selected_field in SELECTED_FIELDS:
                if (
                    selected_field in COLUMN_NAMES
                    and COLUMN_NAMES[selected_field] in d
                ):
                    row[COLUMN_NAMES[selected_field]] = d[
                        COLUMN_NAMES[selected_field]
                    ]
                # some fields are merged
                elif selected_field == "-IFD0:Model" and "EXIF:Model" in d:
                    row["CameraModel"] = d["EXIF:Model"]
                    if row["CameraModel"] == "OM-1MarkII":
                        row["CameraModel"] = "OM-1 Mark II"
                elif selected_field == "-XMP-tiff:Model" and "XMP:Model" in d:
                    row["CameraModel"] = d["XMP:Model"]
                elif selected_field == "-IFD0:Make" and "EXIF:Make" in d:
                    row["CameraMake"] = d["EXIF:Make"]
                elif selected_field == "-XMP-tiff:Make" and "XMP:Make" in d:
                    row["CameraMake"] = d["XMP:Make"]
                elif (
                    selected_field == "-lensserialnumber"
                    and "MakerNotes:LensSerialNumber" in d
                ):
                    row["LensSerialNumber"] = d["MakerNotes:LensSerialNumber"]
                elif (
                    selected_field == "-exifIFD:lensserialnumber"
                    and "EXIF:LensSerialNumber" in d
                ):
                    row["LensSerialNumber"] = d["EXIF:LensSerialNumber"]
                elif selected_field == "-ImageSize" and "Composite:ImageSize" in d:
                    row["ImageSize"] = d["Composite:ImageSize"]
                elif (
                    selected_field == "-imagesize" and "Composite:ImageSize_1" in d
                ):
                    row["ImageSize"] = d["Composite:ImageSize_1"]

            # One focus distance, whatever the maker called it. Canon writes a range
            # and Sony an exiftool composite, neither of which lands in the loop
            # above because neither has a CSV column of its own — on purpose, since
            # COLUMN_NAMES.values() is the CSV header and a new column is a schema
            # change to every data_pictures.csv in the library.
            merged_distance = focus_distance(d)
            if merged_distance:
                row["MakerNotes:FocusDistance"] = merged_distance

            # One altitude, wherever the file keeps it. The column is named after
            # the camera's EXIF tag, but a sidecar holds it as XMP:GPSAltitude —
            # that is where the card-read tracklog geotag writes it — so the loop
            # above never saw it, and a whole trip of OM-1 pictures (whose RAW says
            # "undef") ended up with no altitude in the CSVs although ~90% of their
            # sidecars had one. Composite:GPSAltitude is exiftool's merge of either
            # source (the same way Composite:GPSPosition already feeds the
            # coordinates), and it is already in every read, so no re-read and no
            # new column. "undef" is cleared too: as a non-empty value it would win
            # findAnySourceItem over the sidecar's real one.
            if row.get("EXIF:GPSAltitude", "") in ("", "undef"):
                row["EXIF:GPSAltitude"] = d.get("Composite:GPSAltitude", "")

            # One capture time, chosen by ONE rule for photos and movies alike
            # (engine.capture_time). A movie carries no EXIF:DateTimeOriginal,
            # and the QuickTime tag a phone fills is not the one a camera fills
            # — picking between them here, rather than trusting whichever the
            # loop above happened to copy, is what keeps a movie in the right
            # day folder and in the right place in the day's chronology. An
            # unparseable placeholder ("0000:00:00 00:00:00") becomes "", never
            # a date-shaped string that crashes a later step.
            row["EXIF:DateTimeOriginal"] = capture_datetime_str(d)

            # find unique identifier for all files based on a file click
            row["UniquePictureName"] = deriveUniquePictureName(
                row[COLUMN_NAMES["-filename"]]
            )
            # derived values for easy of use
            name, extension = os.path.splitext(row["File:FileName"])
            row["WindowsExtension"] = extension[1:].lower()
            row["WindowsFileName"] = (
                row["File:Directory"] + "/" + row["File:FileName"]
            )
            # do not introduce noise: only pictures, video and their sidecars
            # become rows. Anything else is counted and named below.
            if row["WindowsExtension"] in KNOWN_EXTENSIONS:
                all_rows.append(row)
                # maintain counters per type
                file_extension_count[extension[1:].lower()] = (
                    file_extension_count.get(extension[1:].lower(), 0) + 1
                )
            else:
                key = row["WindowsExtension"] or "(no extension)"
                ignored_extensions[key] = ignored_extensions.get(key, 0) + 1
                if len(ignored_names) < 10:
                    ignored_names.append(row["File:FileName"])

        # An XMP whose picture is still on its card (choose before copying) is
        # not a picture yet: no row, so no later step sees it (and the GPS
        # backfill below writes nothing into it). See engine/waiting_pictures.
        from engine.waiting_pictures import split_waiting, describe as describe_waiting
        all_rows, waiting = split_waiting(all_rows)
        if waiting:
            file_extension_count["xmp"] = file_extension_count.get("xmp", 0) - len(waiting)
            if not file_extension_count["xmp"]:
                del file_extension_count["xmp"]
            logger.info(describe_waiting(waiting))

        # GPS backfill.
        #
        # Pass 1 (forward window): fill missing GPS from the first later picture
        # that has GPS, within GPS_BACKFILL_SECONDS. Compensates for Bluetooth GPS
        # connection delay at the start of a shooting session.
        #
        # Pass 2 (bracket fill): for rows still missing GPS, look at the nearest
        # GPS-bearing photo before AND after. If those two known positions are
        # within GPS_BRACKET_MAX_DISTANCE_M of each other, the subject barely moved
        # (typical slow birding), so copy the closer-in-time donor's position.
        # The distance gate naturally rejects bracketing across separate sessions.
        GPS_BACKFILL_SECONDS = 120
        GPS_BRACKET_MAX_DISTANCE_M = 100
        GPS_FIELDS = ["EXIF:GPSLatitude", "EXIF:GPSLongitude", "Composite:GPSPosition", "EXIF:GPSAltitude"]
        LOCATION_FIELDS = ["XMP:Location", "XMP:City", "XMP:State", "XMP:Country"]
        WARN_EXTENSIONS = bare(RAW | JPEG)  # canonical table; HEIC deliberately out

        def _parse_dt(row):
            dt_str = row.get("EXIF:DateTimeOriginal", "")
            if not dt_str:
                return None
            try:
                return datetime.strptime(dt_str, "%Y:%m:%d %H:%M:%S")
            except ValueError:
                return None

        def _has_gps(row):
            return bool(row.get("EXIF:GPSLatitude") or row.get("Composite:GPSPosition"))

        _dms_re = re.compile(
            r"(\d+(?:\.\d+)?)\s*deg\s*(\d+(?:\.\d+)?)['’]\s*"
            r"(\d+(?:\.\d+)?)[\"”]\s*([NSEW])",
            re.IGNORECASE,
        )

        def _parse_position(pos_str):
            # exiftool's Composite:GPSPosition format: '41 deg 10\' 53.34" N, 23 deg 6\' 14.94" E'
            if not pos_str:
                return None, None
            matches = _dms_re.findall(pos_str)
            if len(matches) != 2:
                return None, None
            coords = []
            for deg, minutes, sec, hemi in matches:
                val = float(deg) + float(minutes) / 60.0 + float(sec) / 3600.0
                if hemi.upper() in ("S", "W"):
                    val = -val
                coords.append(val)
            return coords[0], coords[1]

        def _haversine_m(lat1, lon1, lat2, lon2):
            R = 6371000.0
            p1, p2 = math.radians(lat1), math.radians(lat2)
            dp = math.radians(lat2 - lat1)
            dl = math.radians(lon2 - lon1)
            a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            return 2 * R * math.asin(math.sqrt(a))

        # Build a lookup from UniquePictureName to rows by extension
        upn_index = {}
        for row in all_rows:
            upn = row.get("UniquePictureName", "")
            ext = row.get("WindowsExtension", "")
            if upn:
                upn_index.setdefault(upn, {})[ext] = row

        # Sort by DateTimeOriginal for chronological processing
        all_rows.sort(key=lambda r: r.get("EXIF:DateTimeOriginal", ""))

        # Pass 0: sibling fill. A previous Read Directory run may have written
        # GPS to the XMP file on disk while leaving the RAW unchanged (we never
        # modify RAW). On the next run, the ORF row reads as missing GPS even
        # though the XMP sibling has it. Copy from the sibling — same UPN, same
        # picture — before going looking for time-based donors. No XMP write
        # needed since the data is already on disk.
        sibling_fill_count = 0
        for row in all_rows:
            if _has_gps(row):
                continue
            upn = row.get("UniquePictureName", "")
            if not upn:
                continue
            for sibling_row in upn_index.get(upn, {}).values():
                if sibling_row is row or not _has_gps(sibling_row):
                    continue
                for field in GPS_FIELDS:
                    if sibling_row.get(field):
                        row[field] = sibling_row[field]
                sibling_fill_count += 1
                logger.debug(
                    f"GPS backfill: {row.get('File:FileName', '?')} "
                    f"<- {sibling_row.get('File:FileName', '?')}"
                )
                break

        backfilled_pairs = []  # (target_upn, donor_upn) — for Pass 1/2 XMP writes

        def _record_backfill(target, donor, reason):
            for field in GPS_FIELDS:
                if donor.get(field):
                    target[field] = donor[field]
            backfilled_pairs.append((
                target.get("UniquePictureName", ""),
                donor.get("UniquePictureName", ""),
            ))
            logger.debug(
                f"GPS backfill: {target.get('File:FileName', '?')} "
                f"<- {donor.get('File:FileName', '?')} ({reason})"
            )

        # Pass 1: forward window
        for i, row in enumerate(all_rows):
            if _has_gps(row) or _parse_dt(row) is None:
                continue
            row_dt = _parse_dt(row)
            for j in range(i + 1, len(all_rows)):
                candidate = all_rows[j]
                cand_dt = _parse_dt(candidate)
                if cand_dt is None:
                    continue
                if (cand_dt - row_dt) > timedelta(seconds=GPS_BACKFILL_SECONDS):
                    break
                if _has_gps(candidate):
                    _record_backfill(row, candidate, f"+{(cand_dt - row_dt).seconds}s forward")
                    break

        # Pass 2: bracket fill with distance gate
        for i, row in enumerate(all_rows):
            if _has_gps(row) or _parse_dt(row) is None:
                continue
            row_dt = _parse_dt(row)
            before = None
            for j in range(i - 1, -1, -1):
                c = all_rows[j]
                c_dt = _parse_dt(c)
                if c_dt is None:
                    continue
                if _has_gps(c):
                    before = (c, c_dt)
                    break
            after = None
            for j in range(i + 1, len(all_rows)):
                c = all_rows[j]
                c_dt = _parse_dt(c)
                if c_dt is None:
                    continue
                if _has_gps(c):
                    after = (c, c_dt)
                    break
            if before is None or after is None:
                continue
            b_lat, b_lon = _parse_position(before[0].get("Composite:GPSPosition", ""))
            a_lat, a_lon = _parse_position(after[0].get("Composite:GPSPosition", ""))
            if b_lat is None or a_lat is None:
                continue
            dist_m = _haversine_m(b_lat, b_lon, a_lat, a_lon)
            if dist_m > GPS_BRACKET_MAX_DISTANCE_M:
                continue
            b_gap = (row_dt - before[1]).total_seconds()
            a_gap = (after[1] - row_dt).total_seconds()
            donor = before[0] if b_gap <= a_gap else after[0]
            gap = int(min(b_gap, a_gap))
            _record_backfill(row, donor, f"bracket fill (donors {dist_m:.0f}m apart, {gap}s away)")

        gps_backfill_count = len(backfilled_pairs)

        # Second pass: propagate donor's GPS and (when available) location text
        # to the target's XMP sibling, and write the new fields to disk.
        # GPS and location are handled independently — a donor with only GPS
        # still gets GPS written, even if it has no city/location text yet.
        # Collected and written in ONE exiftool run at the end of the loop.
        pending_gps_writes: list = []
        gps_xmp_written_count = 0
        location_xmp_written_count = 0
        xmp_already_complete_count = 0
        xmp_sibling_missing_count = 0
        for target_upn, donor_upn in backfilled_pairs:
            target_xmp = upn_index.get(target_upn, {}).get("xmp")
            donor_xmp = upn_index.get(donor_upn, {}).get("xmp")
            if not (target_xmp and donor_xmp):
                xmp_sibling_missing_count += 1
                continue

            target_has_gps = any(target_xmp.get(f) for f in GPS_FIELDS)
            target_has_location = any(target_xmp.get(f) for f in LOCATION_FIELDS)

            exif_args = []
            wrote_gps = False
            wrote_location = False
            if not target_has_gps:
                for field in GPS_FIELDS:
                    if donor_xmp.get(field):
                        target_xmp[field] = donor_xmp[field]
                        exif_args.append(f"-{field}={donor_xmp[field]}")
                        wrote_gps = True
            if not target_has_location:
                for field in LOCATION_FIELDS:
                    if donor_xmp.get(field):
                        target_xmp[field] = donor_xmp[field]
                        exif_args.append(f"-{field}={donor_xmp[field]}")
                        wrote_location = True

            if not exif_args:
                xmp_already_complete_count += 1
                continue

            xmp_filepath = target_xmp.get("WindowsFileName", "")
            if not xmp_filepath:
                continue
            parts = []
            if wrote_gps:
                parts.append("GPS")
            if wrote_location:
                parts.append("location")
            # Queued, not written here: every picture gets its OWN coordinates,
            # so there is no shared value to write once — but exiftool can still
            # do the lot in a single process (see exiftool_write_batch). Spawning
            # it per picture cost ~270 ms each, which on a day of backfills was
            # nearly all of the step's time.
            pending_gps_writes.append((xmp_filepath, exif_args))
            logger.debug(
                f"GPS backfill: queued {' + '.join(parts)} for "
                f"{target_xmp.get('File:FileName', '?')}"
            )
            if wrote_gps:
                gps_xmp_written_count += 1
            if wrote_location:
                location_xmp_written_count += 1

        if pending_gps_writes:
            from engine.exif_writer import exiftool_write_batch
            t0 = time.time()
            n = exiftool_write_batch(pending_gps_writes)
            logger.debug(f"GPS backfill: wrote {n} sidecar(s) in one exiftool run "
                        f"({time.time() - t0:.1f}s).")
            pending_gps_writes.clear()

        if sibling_fill_count:
            logger.debug(
                f"GPS backfill: copied GPS from XMP to RAW picture in "
                f"{sibling_fill_count} CSV row(s)."
            )
        if gps_backfill_count:
            logger.info(
                f"GPS backfill: filled GPS in {gps_backfill_count} CSV row(s) "
                f"from neighbouring pictures."
            )
            xmp_summary = (
                f"GPS backfill: XMP siblings — wrote GPS to {gps_xmp_written_count}, "
                f"location to {location_xmp_written_count}; "
                f"{xmp_already_complete_count} already complete"
            )
            if xmp_sibling_missing_count:
                xmp_summary += f"; {xmp_sibling_missing_count} XMP sibling(s) not found"
            xmp_summary += "."
            logger.info(xmp_summary)

        # Warn loudly for any picture still lacking GPS after both passes.
        # Sidecar .xmp twins are skipped to avoid double-warning per UPN.
        unfilled = [
            r for r in all_rows
            if not _has_gps(r) and r.get("WindowsExtension", "") in WARN_EXTENSIONS
        ]
        # ONE line, not one per picture: a day shot without the GPS logger
        # running printed 130 red lines. The names stay in the debug log.
        if unfilled:
            names = [r.get('File:FileName', '?') for r in unfilled]
            shown = ", ".join(names[:5]) + (", …" if len(names) > 5 else "")
            logger.warning(f"GPS missing on {len(names)} picture(s): {shown}"
                           + (" — the full list is in the log with debug on."
                              if len(names) > 5 else ""))
            for n in names:
                logger.debug(f"GPS missing: {n}")

        _warn_dateless(all_rows, WARN_EXTENSIONS)

        # Pull in DxO .dop recipe sidecars (exiftool skips them) so they travel
        # into the master with their RAW.
        dop_added = _append_dop_rows(all_rows, root,
                                     config.getboolean("project", "Recurse", fallback=True))

        # Write all rows to CSV.  Paths are stored relative to the pictures root
        # (parent of the day folder) so the CSV is portable across machines.
        # The in-memory all_rows keeps absolute paths — they are still needed above
        # for the GPS XMP write-back (exiftool_write must receive an absolute path).
        # The Add-to-Master micro-trip sets [project] Relativize=0 so its throwaway
        # scratch keeps ABSOLUTE paths — its review window must resolve files
        # regardless of which trip is active.
        relativize = config.getboolean("project", "Relativize", fallback=True)
        pic_parent = Path(root).parent
        with open(datafilelocation, "w", newline="", encoding='utf-8') as csvfile:
            writer = csv.DictWriter(
                csvfile, fieldnames=COLUMN_NAMES.values(), quoting=csv.QUOTE_MINIMAL, delimiter=';'
            )
            writer.writeheader()
            for row in all_rows:
                csv_row = dict(row)
                if relativize:
                    csv_row["File:Directory"] = relativize_path(csv_row.get("File:Directory", ""), pic_parent)
                csv_row["WindowsFileName"] = csv_row["File:Directory"] + "/" + csv_row.get("File:FileName", "")
                writer.writerow(csv_row)

        # Report Headline/Description texts still needing translation validation.
        _report_unverified_translations(MyProject, all_rows)

    # One line: the per-type list used to take a heading, a line per type and
    # two blank lines around it.
    counts = ", ".join(f"{count} {extent.upper()}"
                       for extent, count in file_extension_count.items())
    logger.info(f"Files: {counts or 'none'}"
                + (f"; {dop_added} DxO .dop recipe(s)" if dop_added else "") + ".")
    # Never silently: a file left out of the trip data is named here, because the
    # cost of a wrong allow list is invisible otherwise (see KNOWN_EXTENSIONS).
    if ignored_extensions:
        listed = ", ".join(f"{n} .{ext}" for ext, n in
                           sorted(ignored_extensions.items(), key=lambda kv: (-kv[1], kv[0])))
        logger.warning(f"⚠️ Not read as pictures: {listed} — e.g. "
                       f"{', '.join(ignored_names[:5])}. These file types are not "
                       f"pictures, video or sidecars, so they are not part of the "
                       f"trip data. If one of them should be, say so — the list of "
                       f"known types lives in utils/raw_extensions.py.")

    totaltime = time.time() - starttime
    logger.debug(
        f'CSV file written to {datafilelocation}, total time {totaltime:.1f} seconds.'
    )


if __name__ == "__main__":
    # get commandline parameters
    parser = argparse.ArgumentParser(description="ReadDirExif")
    parser.add_argument(
        "--config",
        type=str,
        default=os.environ.get("SVCONFIG") or str(svconfig_path()),
        help="Module Configuration File",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass the EXIF cache entirely: full scan, nothing read or "
             "written. Reproduces pre-cache behaviour / the A-B oracle.",
    )
    parser.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="Re-read every file from disk and overwrite the cache. Use after "
             "a schema change you want forced now, or if a cache entry is suspect.",
    )
    args = parser.parse_args()
    # get configuration
    INI_LOCATION = args.config
    config = configparser.ConfigParser()
    read_ini(config, INI_LOCATION)
    # init the logging subsystem
    logging.basicConfig(level=logging.INFO)
    # define state machine and see if we can run this step
    statemachine = engine.statemachine.StateMachine(config.get("repository","BiotaDatabase"), config.get("project","PictureDirectory"))
    # call the actual code
    try:
        if not statemachine.stateOKtorun(parser.description):
            statemachine.explainAbort(parser.description)        
        main(args, config)
    except Exception as e:
        logger.warning(f"{parser.description} failed: {e}")
        statemachine.updateState(parser.description, False, e.args[0])
    else:
        logger.info(f"{parser.description} succeeded")
        statemachine.updateState(parser.description, True, "Succesfully run.")
    # Store state in statemachine file for this project
    statemachine.writeState()

