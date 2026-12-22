import os
import csv
import logging
from pathlib import Path, PureWindowsPath
import engine
from utils.paths import (is_windows_absolute, to_fs_path, relative_to_root,
                         to_relative, relative_beyond_root)

logger = logging.getLogger("speciesviewer")


def relativize_path(abs_path, root):
    """Convert an absolute path (Windows, Mac or Linux) to a /-prefixed path
    relative to root; a path beside root on the same drive as "../…"
    (utils.paths.relative_beyond_root).
    Returns abs_path unchanged when it is already relative, empty, or on
    another drive. Drive detection and the relative_to use PureWindowsPath so this behaves
    the same on Windows and macOS (a Windows-authored path carries no drive when
    parsed by the host Path on macOS). A Mac path has no drive letter: until
    2026-12-21 it came back unchanged, so a day read on a Mac was stored with
    full "/Users/…" paths, which Windows cannot find."""
    if not abs_path:
        return abs_path
    if not is_windows_absolute(abs_path):
        return to_relative(abs_path, root)
    try:
        return "/" + PureWindowsPath(abs_path).relative_to(PureWindowsPath(root)).as_posix()
    except ValueError:
        # Outside root on the same drive: "../../CurrentPictures/…" (2026-12-22).
        return relative_beyond_root(abs_path, root)


def resolve_path(stored_path, root):
    """Resolve a stored path back to absolute.
    Absolute Windows paths (drive letter / UNC) are returned as-is; /-prefixed
    relative paths are joined with root. Returns stored_path unchanged when root
    is None/empty. Host-independent: a '\\'-separated or drive-letter value from
    a Windows-authored CSV is classified correctly on macOS too, instead of being
    mis-joined onto root."""
    if not stored_path or not root:
        return stored_path
    if is_windows_absolute(stored_path):
        return stored_path
    return str(to_fs_path(stored_path, root))


def repository_root_of(csv_path):
    """The repository folder whose OWN file list this is, or None.

    A repository's `metadata/active/data_files.csv` stores its paths relative to
    the repository folder ("/biota/aves/…"), which is always three levels up — so
    no setting is needed to find it, and a master read from another drive or from
    the Mac resolves against wherever it is now. Any other file list (a day's
    `metadata/review/<day>/data_files.csv`) is relative to the pictures folder:
    None here, and the caller keeps that rule.

    ⚠ Resolving a master row against the pictures folder instead turned
    "/biota/aves/…" into "<pictures>/biota/aves/…" in memory, and Freeze writes
    every master row back from memory (docs/plans/master_relative_paths_plan.md)."""
    p = Path(csv_path)
    if p.parent.name.lower() == "active" and p.parent.parent.name.lower() == "metadata":
        return p.parent.parent.parent
    return None


def file_list_is_relative(csv_path, repo_root) -> bool:
    """Does this repository file list store its paths relative to `repo_root`?

    THE RULE for every writer: write a file list in the form it is already in.
    Full stays full, relative stays relative, and a new or empty list is
    relative. Only the conversion tool (tools/svr_relativize_master_paths.py)
    turns a full list into a relative one — the master lives in Dropbox, and an
    older SpeciesViewer on another machine read relative master rows against
    its pictures folder, so they must never appear in a master by surprise.

    Decided on the first row with a path: relative when it is neither a drive
    path nor a full path inside `repo_root`, and its top folder ("/biota/…")
    is a folder of the repository."""
    try:
        with open(csv_path, "r", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter=";"):
                v = (row.get("WindowsFileName") or row.get("File:Directory") or "").strip()
                if not v:
                    continue
                if is_windows_absolute(v) or relative_to_root(v, repo_root) != v:
                    return False
                top = v.replace("\\", "/").lstrip("/").split("/")[0]
                return bool(top) and (Path(repo_root) / top).is_dir()
    except FileNotFoundError:
        return True
    return True       # no rows yet: a new list starts relative


# strip all suffixes for files from Lightroom, DxO PureRaw, DxO Photolab, Capture etc
def deriveUniquePictureName(windows_filename):
    """The picture a file belongs to: its name, lower-cased, with the extension
    and every derivative marker cut off ("Foo-ORF_DxO.jpg" -> "foo").

    The markers are matched AFTER lower-casing, so each must be spelled in lower
    case — the old "-DxO", "_DxO" and "-JPG" could never match. Changing a marker
    re-keys pictures, so a change here needs a dry run over the master first
    (2026-10-01: lower-casing them and adding "-heic" re-keyed 0 of 162,172)."""
    uniquename, extension = os.path.splitext(windows_filename)
    if extension.lower() == ".dop":  # DOP sidecars carry a double extension (e.g. foo.ORF.dop)
        uniquename, extension = os.path.splitext(uniquename)
    uniquename = uniquename.lower()
    uniquename = uniquename.split("-small")[0]  # SpeciesViewer
    uniquename = uniquename.replace("-nef", "")
    uniquename = uniquename.split("-orf")[0]
    uniquename = uniquename.split("-dxo")[0]   # PureRaw 4
    uniquename = uniquename.split("_dxo")[0]   # PureRaw 3, PhotoLab
    uniquename = uniquename.split("-jpg")[0]   # PhotoLab
    uniquename = uniquename.split("-heic")[0]  # PhotoLab export of a HEIC
    uniquename = uniquename.replace(" - copy", "")  # Windows copy
    return uniquename

# Read EXIF data file, one record for each file (ORF, jpg, XMP, etc)
# For second call, additional data is appended
# Check if is does not create a duplicaete
def read_file(MyProject, filename, silent=False):
    from_time = ""
    last_time = ""
    filecount = len(MyProject.files_dict)
    pictures_root = Path(MyProject.getProjectPath()).parent if MyProject is not None else None
    # A repository's own file list is relative to the repository, not the pictures.
    pictures_root = repository_root_of(filename) or pictures_root
    duplicates = []
    with open(filename, "r", newline="", encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile, delimiter=';')
        for row in reader:
            if pictures_root:
                row["File:Directory"] = resolve_path(row.get("File:Directory", ""), pictures_root)
                row["WindowsFileName"] = resolve_path(row.get("WindowsFileName", ""), pictures_root)
            if row['File:FileName'] not in MyProject.files_dict:
                MyProject.files_dict[row['File:FileName']] = row
                if row['EXIF:DateTimeOriginal'] != "":
                    if from_time == "" or from_time > row['EXIF:DateTimeOriginal']: 
                        from_time = row['EXIF:DateTimeOriginal']
                    if last_time < row['EXIF:DateTimeOriginal']:
                        last_time = row['EXIF:DateTimeOriginal']
            elif not silent:
                duplicates.append((row['WindowsFileName'],
                                   MyProject.files_dict[row['File:FileName']]['WindowsFileName']))
    _report_duplicates(duplicates)
    logger.debug(f'Read EXIF data for {len(MyProject.files_dict)-filecount} files from CSV file {filename}.')
    return len(MyProject.files_dict), from_time, last_time

def _report_duplicates(duplicates):
    """One warning for files that are already there (e.g. a trip added to the
    master twice: 23 pairs of warnings in the 0.5.0 release test). Nothing is
    added twice either way; the pairs are in the debug log."""
    if not duplicates:
        return
    for new, old in duplicates:
        logger.debug(f"Duplicate file not added: {new} (already: {old})")
    first_new, first_old = duplicates[0]
    logger.warning(f"{len(duplicates)} file(s) were already there and were not added "
                   f"again — e.g. {os.path.basename(first_new)}, already in "
                   f"{os.path.dirname(first_old)}.")

# read picture data file, one record for each picture, with links to files (ORF, jpg, XMP, etc)
# For second call, additional data is appended
# Check if is does not create a duplicaete
def read_pictures(MyProject, picturefile):
    picturecount = len(MyProject.UniquePictureName_dict)
    with open(picturefile, "r", newline="", encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile, delimiter=';')
        for row in reader:
            if row['UniquePictureName'] not in MyProject.UniquePictureName_dict:
                MyProject.UniquePictureName_dict[row['UniquePictureName']] = row
                # restore file list
                if row["Files"] == '[]':           # update in place
                    row["Files"] = []
                else:
                    try:
                        # remove additional quoting
                        liststring = row["Files"][1:-1].replace("'","")
                        listvalues = liststring.split(',')
                        # remove possible leading spaces
                        row["Files"] = []                    
                        for value in listvalues:
                            if value.lstrip() not in row["Files"]:
                                row["Files"].append(value.lstrip())
                    except ValueError:
                        pass  # Handle non-numeric values gracefully

    logger.debug(f'Read data for {len(MyProject.UniquePictureName_dict)-picturecount} pictures from CSV file {picturefile}.')
    return len(MyProject.UniquePictureName_dict)

def read_Files_CSV():
    return

def parseListFromCSV(rawstring):
    if rawstring == '[]' or rawstring == '':           # update in place
        cleanListString = [] 
    else:
        try:
            # remove additional quoting
            liststring = rawstring[1:-1].replace("'","")
            listvalues = liststring.split(',')
            # remove possible leading spaces
            cleanListString = []                    
            for value in listvalues:
                if value.lstrip() not in cleanListString:
                    cleanListString.append(value.lstrip())
        except ValueError:
            cleanListString = [] 
            pass  # Handle non-numeric values gracefully

    return cleanListString