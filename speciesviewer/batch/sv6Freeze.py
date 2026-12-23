import argparse
import configparser
import os
import shutil
import sys
import time
from datetime import datetime
from collections import OrderedDict
import csv
import logging

if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

import engine
import engine.projectlib
import engine.specieslib
import engine.speciesclassification
from engine import COLUMN_NAMES, SELECTED_FIELDS, SVException
from engine.species_count import counts_as_species
from engine.csv_columns import PICTURE_FIELDS
from engine.handling import read_file, read_pictures
from engine.specieslib import Level
import engine.exceptions
import engine.statemachine
import engine.triplib
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path

logger = logging.getLogger("speciesviewer")

# Copy progress for the wait box: the box shows the latest log line, and during a
# master freeze the last one was "Species pages updated in 0.3 seconds" for minutes.
_copy_total = 0          # files the plan says will be copied (set by _check_room_for_copy)
_copied = 0              # files actually copied so far
_COPY_EVERY = 100        # one progress line per this many copies


def _report_copy():
    global _copied
    _copied += 1
    if _copied % _COPY_EVERY == 0 or _copied == _copy_total:
        elapsed = time.time() - starttime
        of = f" of {_copy_total}" if _copy_total else ""
        logger.info(f"Copying pictures: {_copied}{of} files ({elapsed:.0f} s)")

def getTemplateFileAsString():
    global soort_template_lines                     # will be re-read
    fileasstring = ""
    for line in soort_template_lines:
        fileasstring += line
    return fileasstring

def getDateFromPictures(MyProject):
    for filename in MyProject.files_dict:
        filedata = MyProject.files_dict[filename]
        parsed_date = datetime.strptime(filedata["EXIF:DateTimeOriginal"][0:10], '%Y:%m:%d') 
        return parsed_date.strftime('Blog Pictures %Y-%m-%d')
    return ""

def _same_file_on_disk(src, dst):
    """True when src and dst refer to the same on-disk file even if
    the path strings differ (Windows is case-insensitive, mixes
    forward and back slashes, etc.). Falls back to a normalised
    string compare when one of the paths doesn't yet exist — so the
    skip-guard still fires before the copy on a clean target."""
    try:
        if os.path.exists(src) and os.path.exists(dst):
            return os.path.samefile(src, dst)
    except OSError:
        pass
    return (os.path.normcase(os.path.normpath(src))
            == os.path.normcase(os.path.normpath(dst)))


def makeSpeciesDirectory(MyProject, leaf, planner=None):
    # planner: None = copy for real. A list = plan only: append (source, target)
    # for every copy the real run would make, and touch nothing on disk. The
    # free-space pre-flight uses it, so plan and copy can never disagree.
    global debugfile, count, copy_failures
    species = MyProject.sp.species_dict[leaf]
    # os.path.join handles a missing trailing separator on the repository
    # path; raw '+' concat produced 'naturedbbiota/...' for repositories
    # configured without a trailing slash, which broke both the file
    # copies and the != skip-guard a few lines below.
    directoryname = os.path.join(MyProject.getRepositoryPath(),
                                  species['TargetPath']).lower()
    if planner is None:
        os.makedirs(directoryname, exist_ok=True)

    # find all files in this directory, this is an expensive scan, let's find out how slow it is
    for picture in MyProject.UniquePictureName_dict:
        if MyProject.UniquePictureName_dict[picture]['WetSoortNaam'] == leaf:        # we want this
            for filename in MyProject.UniquePictureName_dict[picture]['Files']:
                sourcefile = ""
                targetfile = ""
                try:
                    sourcefile = MyProject.files_dict[filename]['WindowsFileName']
                    targetfile = os.path.join(
                        MyProject.getRepositoryPath(),
                        MyProject.UniquePictureName_dict[picture]['TargetPath'],
                        MyProject.files_dict[filename]['File:FileName'])
                    if planner is not None:
                        if not _same_file_on_disk(sourcefile, targetfile):
                            planner.append((sourcefile, targetfile))
                        continue
                    print(f"File {filename:40}: {sourcefile:64} to {targetfile}",
                          file=debugfile)
                    # samefile() catches the cases plain != misses on
                    # Windows: forward vs back slashes, case differences,
                    # symlinks. Falls back to a normalised string compare
                    # when the destination doesn't exist yet so a clean
                    # first run still skips no-op copies.
                    if not _same_file_on_disk(sourcefile, targetfile):
                        # Create THIS file's target directory from the exact target
                        # path — the directoryname made above is lowercased and
                        # built from species['TargetPath'], which can be empty for
                        # an undeveloped species or differ in case (Mac). This
                        # guarantees the destination folder exists before the copy.
                        os.makedirs(os.path.dirname(targetfile), exist_ok=True)
                        shutil.copy(sourcefile, targetfile)
                        _report_copy()
                    # Verify the master now physically holds a byte-for-byte copy.
                    # A CSV row must NEVER be published for a file that did not
                    # actually land (the ghost-row incident). A size mismatch means
                    # a partial/aborted copy — just as bad. Any miss is collected
                    # and fails the whole freeze in main() before sv7 commits.
                    if (not os.path.exists(targetfile)
                            or os.path.getsize(targetfile) != os.path.getsize(sourcefile)):
                        copy_failures.append((sourcefile, targetfile, "missing or size mismatch"))
                    count += 1
                except Exception as exc:
                    if planner is not None:
                        continue        # the real run records and reports it
                    copy_failures.append((sourcefile, targetfile,
                                          f"{type(exc).__name__}: {exc}"))
                    logger.warning(
                        f"Species copy failed {sourcefile} -> {targetfile}: "
                        f"{type(exc).__name__}: {exc}"
                    )
        #logger.info(f"Species: Directory {directoryname} created for {species['ScientificName'] + '.html'}.")
    return

# create website based on current count setting, now to test iSpeciesThisRunCount
def makeDirectories(MyProject, speciesname, all_or_new, copy_gate="jpg", planner=None):
    # copy_gate selects which counter decides whether a subtree's files are
    # copied into the master:
    #   "pictures" — any picture identified this run (has a species), developed
    #                or not. This is what the master needs: EVERY named file must
    #                be backed up, including undeveloped ORF/XMP pairs. Gating on
    #                JPGs (the old behaviour) skipped species whose new pictures
    #                had no rendered JPG, writing CSV rows for files it never
    #                copied — the root of the ghost-row data-loss incident.
    #   "jpg"      — only subtrees with a rendered JPG this run (unchanged legacy
    #                behaviour; kept for the topics/landscape branch, which is
    #                ch.12 territory and deliberately left as-is here).
    species = MyProject.sp.species_dict[speciesname]
    # create database to store pictures as needed
    directoryname = os.path.join(MyProject.getRepositoryPath(),
                                  species['TargetPath']).lower()
    try:
        if planner is None:
            os.makedirs(directoryname, exist_ok=True)
        for leaf in species['Leaves']:
            species = MyProject.sp.species_dict[leaf]
            gate_count = (int(species['iPictureThisRunCount']) if copy_gate == "pictures"
                          else int(species['iPicturesWithJPGsThisRun']))
            if gate_count > 0:
                if species['Level'] != Level.SPECIES:
                    try:
                        makeDirectories(MyProject, leaf, all_or_new, copy_gate, planner)
                    except Exception as e:
                        logger.info(f"makeDirectories failed ()  {e.strerror} {e.filename}")
                else: # only species store actual data
                    makeSpeciesDirectory(MyProject, leaf, planner)
    except Exception as e:
        print(f"makeDirectories failed: {e.strerror} {e.filename}")
        logger.info(f'Cannot create "{e.filename}": {e.strerror}')
    return

def _check_room_for_copy(MyProject):
    """None when the files this Freeze is about to copy fit on the repository's
    disk; otherwise a plain sentence for the user.

    Plans the copy with the very same walk the real copy uses (planner mode),
    so the byte total is exact. A file that will overwrite an existing copy only
    counts what it adds. Without this, a full master drive surfaced as hundreds
    of failed copies halfway through, leaving a half-filled species tree."""
    from utils.disk_space import check_free_space
    gate = "pictures" if MyProject.isMasterRepository() else "jpg"
    plan = []
    if 'biota' in MyProject.sp.species_dict:
        makeDirectories(MyProject, 'biota', 'New', copy_gate=gate, planner=plan)
    if 'topics' in MyProject.sp.species_dict:
        makeDirectories(MyProject, 'topics', 'New', planner=plan)
    need = 0
    for src, dst in plan:
        try:
            size = os.path.getsize(src)
        except OSError:
            continue                    # the real copy reports a missing source
        try:
            size -= os.path.getsize(dst)
        except OSError:
            pass                        # new file: counts in full
        need += max(size, 0)
    global _copy_total
    _copy_total = len(plan)
    where = "the master" if MyProject.isMasterRepository() else "the trip"
    problem = check_free_space(MyProject.getRepositoryPath(), need,
                               what=f"Copying {len(plan)} file(s) into {where}")
    if problem:
        return f"{problem} Nothing was copied. Free some space and run this step again."
    return None


def AppendChangedFileData(MyProject, firstNewFile):
    # Rewrite the frozen data_files.csv from scratch with the CURRENT-schema
    # header, emitting both the existing master rows and the new ones in one
    # consistent layout. Previously this copied the active master file (whose
    # header can predate added columns) and only appended new rows, producing
    # a frozen file whose header was narrower than its rows. sv7 copies this
    # file straight onto active/data_files.csv, so this also re-heads (migrates)
    # the master to the current schema. restval='' fills columns missing from
    # older master rows; extrasaction='ignore' drops any stray keys.
    targetpathbase = MyProject.getRepositoryPath()
    datafilename = os.path.join(MyProject.ReviewFrozen(), "frozen_data_files.csv")
    os.makedirs(MyProject.ReviewFrozen(), exist_ok=True)
    SC = engine.speciesclassification.SpeciesClassification
    all_files = list(MyProject.files_dict.values())
    written = 0
    # Write in the form the repository's own file list is in (engine.handling.
    # file_list_is_relative): relative stays relative — paths inside the
    # repository stored as "/biota/…" — full stays full. A file outside the
    # repository (an un-gated one still in the pictures folder) is stored with
    # "../" steps when it is on the same drive ("../../CurrentPictures/…"), so
    # the list works on the Mac and on Windows alike (2026-12-22); on another
    # drive it stays full.
    from engine.handling import file_list_is_relative
    from utils.paths import to_relative
    active_files = os.path.join(MyProject.getMetaDir(), "active", "data_files.csv")
    relative = file_list_is_relative(active_files, targetpathbase)
    with open(datafilename, 'w', newline='', encoding='utf-8') as frozencsv:
        csv_writer = csv.DictWriter(frozencsv, fieldnames=list(COLUMN_NAMES.values()),
                                    restval='', extrasaction='ignore',
                                    quoting=csv.QUOTE_MINIMAL, delimiter=';')

        class _Writer:
            """csv_writer, storing the two path columns in the list's form."""
            @staticmethod
            def writerow(spec):
                if relative:
                    spec = dict(spec)
                    for col in ("WindowsFileName", "File:Directory"):
                        spec[col] = to_relative(spec.get(col) or "", targetpathbase)
                csv_writer.writerow(spec)

        writer = _Writer()
        csv_writer.writeheader()
        for idx, filespec in enumerate(all_files):
            upn = filespec['UniquePictureName']
            # Blog extras (landscape/context photos) that COULD be routed into
            # the topics/ branch now have a WetSoortNaam + TargetPath and are
            # committed like any picture. Only an UN-routed extra (e.g. no
            # capture date -> no year leaf) is still excluded from the master.
            extra_picture = MyProject.UniquePictureName_dict.get(upn)
            if (extra_picture is not None and SC.isBlogExtra(extra_picture['subject'])
                    and not extra_picture.get('WetSoortNaam')):
                continue
            if idx >= firstNewFile:
                # NEW file. In a master commit an untagged picture (no species and
                # not a routed landscape) is NOT part of the master: writing its
                # row would create a ghost entry at the master root (empty
                # TargetPath) with no physical file — the ghost-row incident. Skip
                # it. Existing master rows are left untouched (historical cleanup
                # is a separate, explicit prune).
                if MyProject.isMasterRepository() and not (
                        extra_picture and extra_picture.get('WetSoortNaam')):
                    continue
                # A new file's stored path may point at the repository ONLY when
                # the file will actually be copied there. The copy is gated per
                # species by makeDirectories/makeSpeciesDirectory: master mode
                # copies every identified species (iPictureThisRunCount), a trip
                # only the developed ones (iPicturesWithJPGsThisRun — the JPG gate).
                # Rewriting the path for a file whose species is NOT gated-in this
                # run wrote a ghost row: a CSV entry pointing at a repo file that
                # was never copied. A later run that DOES develop that species
                # (a multi-day species: e.g. alectoris chukar undeveloped on 03-16,
                # a _DxO on 03-20) then read the ghost path as the copy SOURCE and
                # the freeze aborted. Keep the real (CurrentPictures) source path
                # for an un-gated file so a subsequent gated-in freeze copies it
                # from where it actually lives. [[project-ghost-row-incident]]
                leaf = extra_picture.get('WetSoortNaam') if extra_picture else None
                sp_node = MyProject.sp.species_dict.get(leaf) if leaf else None
                gate_counter = ('iPictureThisRunCount' if MyProject.isMasterRepository()
                                else 'iPicturesWithJPGsThisRun')
                will_copy = False
                if sp_node is not None:
                    try:
                        will_copy = int(sp_node.get(gate_counter, 0) or 0) > 0
                    except (TypeError, ValueError):
                        will_copy = False
                if will_copy:
                    # Rewrite its path to the repository location. TargetPath comes
                    # from getPathToSpecies with '/' seps and a trailing '/';
                    # normpath collapses the trailing sep and unifies separators
                    # (the '/\\' path-hygiene bug) and we rebuild the filename from
                    # the authoritative File:FileName, not a fragile str.replace.
                    targetpath = MyProject.UniquePictureName_dict[upn]['TargetPath']
                    wfn = filespec['WindowsFileName']
                    fd = filespec['File:Directory']
                    new_dir = os.path.normpath(os.path.join(targetpathbase, targetpath))
                    filespec['File:Directory'] = new_dir
                    filespec['WindowsFileName'] = os.path.join(new_dir, filespec['File:FileName'])
                    writer.writerow(filespec)
                    # restore actual situation for the subsequent file move
                    filespec['WindowsFileName'] = wfn
                    filespec['File:Directory'] = fd
                else:
                    # Not copied this run (species not gated-in): keep the real
                    # source path so no ghost row is published.
                    writer.writerow(filespec)
            else:
                # Existing master file: already at its repository path.
                writer.writerow(filespec)
            written += 1

    logger.debug(f'{written} file records written to {datafilename} (current-schema header).')
    return

_COLLECTION_COUNTERS = ("iSpeciesCollectionCount", "iPictureCollectionCount",
                        "iPicturesWithJPGsCollection")

def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

def _species_with_jpgs(species_dict):
    """Species leaves that get a card on the all-species page."""
    return sum(1 for s in species_dict.values()
               if s['Level'] in (Level.SPECIES, 'Level.SPECIES')
               and _int(s['iPicturesWithJPGsCollection']) + _int(s['iPicturesWithJPGsThisRun']) > 0)

def mergeCurrentTripTotals(MyProject):
    """Add this day to the trip totals as they are NOW, not as they were when
    the day was summarized.

    review/<day>/species.csv is a snapshot: Write Pictures copies active/species.csv
    and adds this day's counts. Freeze used to write that snapshot back as the new
    active/species.csv, so a day summarized BEFORE other days were published wiped
    their species from the trip (Brazil 2026: publishing 09-19, summarized on
    10-03, erased 63 birds from 09-15..09-18). Here the collection counters come
    from active/ for every node, nodes only in active/ are added, and this day's
    ThisRun counters stay as they are. INVARIANT: a publish never lowers the
    number of species with a picture on the website — checked, and the freeze
    aborts if it would."""
    active_csv = os.path.join(MyProject.getMetaDir(), "active", "species.csv")
    if not os.path.isfile(active_csv):
        return
    active = engine.specieslib.Species(None)
    active.readSpeciesInfo(active_csv, False)
    day = MyProject.sp.species_dict

    added = corrected = 0
    for name, a in active.species_dict.items():
        d = day.get(name)
        if d is None:
            day[name] = a                       # committed node, ThisRun is 0
            added += 1
            continue
        for col in _COLLECTION_COUNTERS:
            if _int(d[col]) != _int(a[col]):
                corrected += 1
                break
        for col in _COLLECTION_COUNTERS:
            d[col] = _int(a[col])
        for jpg in a['JPGmap']:
            if jpg not in d['JPGmap']:
                d['JPGmap'].append(jpg)
        if a['BestJPG'] and (not d['BestJPG']
                             or _int(a['currentHighestRating']) > _int(d['currentHighestRating'])):
            for col in ('BestJPG', 'BestUPN', 'BestJPGPathName'):
                d[col] = a[col]
            d['currentHighestRating'] = _int(a['currentHighestRating'])
        if not d['TargetPath']:
            d['TargetPath'] = a['TargetPath']
    # A node in the snapshot but no longer in active/ (trip reset since the
    # summary) has no committed pictures: its collection is 0.
    for name, d in day.items():
        if name not in active.species_dict:
            for col in _COLLECTION_COUNTERS:
                d[col] = 0
    # Re-link Leaves for the nodes that came from active/.
    for name, d in day.items():
        up = d['Up']
        if up and up in day and name not in day[up]['Leaves']:
            day[up]['Leaves'].append(name)
    # the species this day brings a picture of that COUNTS (certain, real species)
    counting = {(u.get('WetSoortNaam') or '') for u in MyProject.UniquePictureName_dict.values()
                if counts_as_species(u.get('WetSoortNaam') or '', u.get('certainty') or '')}
    species_count = _recountSpeciesTotals(day, getattr(getattr(MyProject, 'sc', None), 'sc_dict', {}),
                                          counting)

    before = _species_with_jpgs(active.species_dict)
    after = _species_with_jpgs(day)
    if added or corrected:
        logger.warning(f"This day's species list was older than the trip data: took "
                       f"{added} species/groups from the current trip and updated the totals of {corrected} more.")
    logger.debug(f"Species with a picture on the trip website: {before} before this day, {after} after.")
    if after < before:
        raise SVException(
            f"Publishing this day would drop the trip website from {before} to {after} "
            f"species with a picture. Nothing was published; please report this.")
    return (*species_count, after) if species_count else None

def _recountSpeciesTotals(day, sc_dict=None, counting=None):
    """Species counters are COUNTED from the tree, never added up.

    A species is 1 in the trip collection when the trip already holds a picture
    of it, else 1 "this run" when this day brings its first pictures; every
    group above is the sum of its species. The day's own "new this run" mark
    was set at Read & Summarize, against the trip as it was THEN: summarizing
    every day before publishing any made each day count each of its species as
    new, and adding those marks up put Brazil 2026 at 705 species instead of
    328 (2026-10-09). Counted here, at publish time, the order of the steps no
    longer matters. Picture counters are real per-day sums and are untouched.
    A species and its subspecies count once (engine/subspecies.py).

    `counting` (the names this day has a picture of that counts) switches the
    species rule to "only a certain picture counts" (uncertain IDs phase 2);
    without it the old picture-count rule applies."""
    from engine.subspecies import fold_species_flags

    def walk(name, seen):
        node = day[name]
        if node['Level'] in (Level.SPECIES, 'Level.SPECIES') and counting is not None:
            # Only a picture that COUNTS makes a species (engine/species_count.py).
            # The trip's own count says whether it already holds one; `counting`
            # whether this day brings one. Picture counters can't tell: a species
            # with only "probable" pictures has pictures but is no species.
            if _int(node['iSpeciesCollectionCount']) > 0 and counts_as_species(name):
                coll, new = 1, 0
            elif name in counting:
                coll, new = 0, 1
            else:
                coll, new = 0, 0
        elif node['Level'] in (Level.SPECIES, 'Level.SPECIES'):
            if _int(node['iPictureCollectionCount']) > 0:
                coll, new = 1, 0
            elif _int(node['iPictureThisRunCount']) > 0:
                coll, new = 0, 1
            else:
                coll, new = 0, 0
        else:
            children = []
            for leaf in node['Leaves']:
                if leaf in day and leaf not in seen:
                    seen.add(leaf)
                    c, n = walk(leaf, seen)
                    children.append((leaf, c, n))
            coll, new = fold_species_flags(sc_dict or {}, children)
        node['iSpeciesCollectionCount'] = coll
        node['iSpeciesThisRunCount'] = new
        return coll, new

    for name, node in day.items():
        if not node['Up'] or node['Up'] not in day:     # a root: biota, topics
            walk(name, {name})
    if 'biota' not in day:
        return None
    b = day['biota']
    return (_int(b['iSpeciesCollectionCount']) + _int(b['iSpeciesThisRunCount']),
            _int(b['iSpeciesThisRunCount']))

def AppendChangedPictureData(MyProject, firstNewPicture):
    # Rewrite the frozen data_pictures.csv from scratch with the current-schema
    # header (see AppendChangedFileData for the rationale and the master
    # migration via sv7). firstNewPicture is no longer needed to slice — every
    # row is re-emitted uniformly — but is kept for call-site compatibility.
    picturename = os.path.join(MyProject.ReviewFrozen(), "frozen_data_pictures.csv")
    os.makedirs(MyProject.ReviewFrozen(), exist_ok=True)
    SC = engine.speciesclassification.SpeciesClassification
    written = 0
    extras_skipped = 0
    untagged_skipped = 0
    with open(picturename, 'w', newline='', encoding='utf-8') as frozencsv:
        ordered_fieldnames = OrderedDict((field, None) for field in PICTURE_FIELDS)
        writer = csv.DictWriter(frozencsv, fieldnames=ordered_fieldnames,
                                restval='', extrasaction='ignore',
                                quoting=csv.QUOTE_MINIMAL, delimiter=';')
        writer.writeheader()
        for idx, picture in enumerate(MyProject.UniquePictureName_dict.values()):
            # A blog extra now lives in the master under topics/<topic>/<leaf>
            # once it was routed (it has a WetSoortNaam). Only an UN-routed
            # extra (no leaf, e.g. missing capture date) stays out.
            if SC.isBlogExtra(picture['subject']) and not picture.get('WetSoortNaam'):
                extras_skipped += 1
                continue
            # NEW untagged pictures (no species, not a routed landscape) are not
            # part of the master — skip them in a master commit so they never
            # become ghost picture rows. Existing master rows pass through
            # (historical cleanup is a separate, explicit prune).
            if (idx >= firstNewPicture and MyProject.isMasterRepository()
                    and not picture.get('WetSoortNaam')):
                untagged_skipped += 1
                continue
            writer.writerow(picture)
            written += 1

    if extras_skipped:
        logger.info(f'{extras_skipped} un-routed blog-extra picture(s) excluded from the master collection.')
    if untagged_skipped:
        logger.info(f'{untagged_skipped} untagged picture(s) excluded from the master (no species).')
    logger.debug(f'{written} picture records written to {picturename} (current-schema header).')
    return

def main(args, config):
    global starttime, species_dict, debugfile, count, copy_failures, _copied, _copy_total
    starttime = time.time()
    copy_failures = []
    _copied = _copy_total = 0

    MyProject = engine.projectlib.Project(config.get("repository","BiotaDatabase"), 
                                          config.get("project","PictureDirectory"),
                                          config.get("repository","BiotaWebRoot"))
    # if trip, initialze master
    MyProject.initMasterAndTrip(config, inittrip=True)
    if not MyProject.isMasterRepository():
        from engine.conversion_guard import refuse_if_behind
        refuse_if_behind(MyProject.getRepositoryPath(), MyProject.getMasterRepository(),
                         "Publish Day")

    # metafiles
    # get repository-wide sc and per project sp.
    sc = engine.speciesclassification.SpeciesClassification(MyProject)
    MyProject.registerSpeciesClassification(sc)
    sp = engine.specieslib.Species(MyProject)
    MyProject.registerSpecies(sp)   
    
    logger.debug(f"Freeze: Freeze data for project {MyProject.ProjectName()} on local copy on Windows")

    logger.info("Freezing: reading the pictures and their files…")
    RepositoryFileCount, RepositoryPictureCount, from_time, last_time = MyProject.readProject()
    species_count = mergeCurrentTripTotals(MyProject)

    logger.debug(f'Now writing consolidated data to a frozen directory for manual review as desired')
    # change and append
    AppendChangedFileData(MyProject, RepositoryFileCount)
    AppendChangedPictureData(MyProject, RepositoryPictureCount)

    # Room on the destination BEFORE the first file is copied. The frozen CSVs
    # above only live in the review folder; raising here keeps Write Commit from
    # running, exactly like a failed copy does below.
    space_error = _check_room_for_copy(MyProject)
    if space_error:
        raise SVException(space_error)

    # copy all files to big file depository based on classification of data
    # logger.info(f"Will copy all files to destination.")
    # The per-file copy trace (logs/Species print.txt) only with debug on: it
    # used to be written on every Publish, headed "Debug enabled".
    from utils.logger_support import log_file
    from utils.config import debug_enabled
    debugfile = (open(log_file("Species print.txt"), "w", encoding="utf-8")
                 if debug_enabled() else open(os.devnull, "w", encoding="utf-8"))
    count = 0
    print(f"Debug enabled for Species copy.", file=debugfile)
    # Copy gate by mode (confirmed live on Kreta 2026-07-24):
    #   MASTER  -> "pictures": copy EVERY file of every identified picture,
    #     developed or not (undeveloped ORF/XMP included). The master is the
    #     backup that makes deleting the local originals safe, so it MUST hold
    #     them all. The master gets the undeveloped ones from D:\CurrentPictures
    #     during "Merge Pictures into Master".
    #   TRIP    -> "jpg": a trip repo only needs the website (developed) files;
    #     it is transient (retired once the album is set up). Copying undeveloped
    #     RAWs there is pure bloat — the master already backs them up via Merge.
    # SAFETY DEPENDS ON: run Merge (reads D:\CurrentPictures) BEFORE deleting
    # locals; and the delete gate refuses to remove any file not physically in
    # the master, so a wrong order still can't lose a picture. See docs/DataFlow.
    MyProject.setLanguage('en')
    biota_gate = "pictures" if MyProject.isMasterRepository() else "jpg"
    if _copy_total:
        logger.info(f"Copying {_copy_total} files into "
                    f"{'the master' if MyProject.isMasterRepository() else 'the trip'}…")
    makeDirectories(MyProject, 'biota', 'New', copy_gate=biota_gate)
    pages = {"n": 0}

    def _page_done():
        pages["n"] += 1
        if pages["n"] % 50 == 0:
            logger.info(f"Making species pages: {pages['n']} ({time.time() - starttime:.0f} s)")
    logger.info("Making the species pages…")
    MyProject.makeWebDirectories('biota', 'New', progress_cb=_page_done)
    # web in both language
    MyProject.setLanguage('nl')
    MyProject.makeWebDirectories('biota', 'New', progress_cb=_page_done)

    # Build the all-species index (writes frozen/allspecies.csv, which sv7
    # WriteCommit reads) + the intro pages — the work the retired "Build Website"
    # (sv5) step used to do. Freeze now publishes the COMPLETE trip website, so
    # Publish Day (Freeze + Write Commit) needs no separate build step. Trip only:
    # the master keeps its own build (_master_build still runs sv5). Guard on a
    # 'biota' root so a species-less day doesn't KeyError (mirrors sv5).
    if not MyProject.isMasterRepository() and 'biota' in MyProject.sp.species_dict:
        _saveSkip = MyProject.getSkipJPGs()
        MyProject.setSkipJPGs(False)
        if MyProject.has_second():          # the first language copies the pictures
            MyProject.makeAllSpeciesPage('biota', 'nl')
            MyProject.setSkipJPGs(_saveSkip)
        MyProject.makeAllSpeciesPage('biota', 'en')
        MyProject.setSkipJPGs(_saveSkip)
        MyProject.setLanguage('nl')
        MyProject.makeIntro('intro', 'nl')
        MyProject.makeIntro('intro-link', 'nl')
        MyProject.setLanguage('en')
        MyProject.makeIntro('intro', 'en')
        MyProject.makeIntro('intro-link', 'en')

    # Copy the topics/ branch FILES into the master tree so landscapes are
    # backed up (topics/<topic>/<leaf>/). Deliberately NO makeWebDirectories for
    # topics: they carry no species pages / occurrence map (on_website=no). The
    # biota walk above never reaches this sibling root, so species pages are
    # unaffected. Left on the legacy JPG gate on purpose — landscapes in the
    # master are ch.12 territory, out of scope for this fix. See engine/topics.py.
    if 'topics' in MyProject.sp.species_dict:
        makeDirectories(MyProject, 'topics', 'New')

    #logger.info(f"{count} files copied to species picture repository in {time.time() - starttime:.1f} seconds.")
    debugfile.close()

    # Fail the freeze LOUDLY if any file did not physically land in the master.
    # The frozen CSVs already list these files at their master paths; letting sv7
    # promote those rows would recreate the ghost-row condition. Aborting here
    # keeps sv7 from running (statemachine gate / GUI step loop both stop on the
    # exception), so no CSV claiming a missing file is ever committed.
    if copy_failures:
        for src, dst, why in copy_failures[:30]:
            logger.warning(f"Freeze: master copy NOT confirmed: {src} -> {dst} ({why})")
        raise SVException(
            f"{len(copy_failures)} file(s) could not be copied into the master (see log). "
            f"Commit aborted so no CSV row is published for a file that isn't there.")
    # simply append new files and pictures, based on the new files.
    logger.info("Writing the frozen species lists…")
    sp.writeSpeciesInfo(os.path.join(MyProject.ReviewFrozen(), "species.csv"), commit_counters=True)
    sc.updateSpeciesCollection(os.path.join(MyProject.ReviewFrozen(),"speciescollection.csv")) 

    totaltime = time.time() - starttime      
    logger.debug(f'Total time for all other work {totaltime:.1f} seconds.')
    # The one number to check after a publish: it ends up as the step's own
    # result line ("✅ Day published — …") instead of drowning in the log.
    # Two different numbers, both true: every species NAMED on the trip (RAW or
    # JPG), and those with a JPG, i.e. what the trip website shows. One line
    # used to call the first "on the trip website" (0.5.0 release test: "8
    # species" there while the website showed 5).
    if species_count:
        total, new, on_website = species_count
        return (f"{total} species on this trip ({new} new this day); "
                f"{on_website} with a picture on the trip website")
    return None

if __name__ == "__main__":
    # get commandline parameters
    parser = argparse.ArgumentParser(description="Freeze")
    parser.add_argument(
        "--config",
        type=str,
        default=os.environ.get("SVCONFIG") or str(svconfig_path()),
        help="Module Configuration File",
    )
    args = parser.parse_args()
    # get configuration
    INI_LOCATION = args.config
    config = configparser.ConfigParser()
    read_ini(config, INI_LOCATION)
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
