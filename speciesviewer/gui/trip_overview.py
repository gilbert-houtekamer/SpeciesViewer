import csv
import logging
import os

from fastcrc import crc32
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTableWidgetItem, QCheckBox
)
from pathlib import Path
from engine.statemachine import StateMachine, NOTHING_TO_DO_PREFIX, is_nothing_to_do
from gui import theme
from gui.overview_table import make_overview_table
from utils.config import _config
from utils.day_folders import day_folder, day_or_name
from utils.virttrip_config import read_excluded_days, write_excluded_days
from utils.raw_extensions import CAMERA_PHOTO, PICTURE, VIDEO, bare

GPS_COL = 3
# Geotag (🛰️) sits right after GPS: it is the ANSWER to what the GPS column
# reports. Not a pipeline step — a row action, like Sync Sidecars beside it, and
# the same one Unfiled and Days already offer (unfiled_overview's TRACK_COL).
# Every column from here on is addressed through these constants, never a
# literal, so inserting one only moves the numbers below.
GEOTAG_COL = 4
SYNC_COL = 5
# On card (📇): the day's pictures chosen before copying that are still on their
# card (docs/plans/cull_on_card_plan.md). Before the pipeline steps because
# copying them comes before Read & Summarize. Hidden in a trip that never chose
# before copying. Double-click: Copy the keepers (gui.keepers_window).
ON_CARD_COL = 6
# In Blog sits here — before the pipeline steps — because it is a decision about
# the day, taken early, that step 2 (Write Blog) then obeys.
INBLOG_COL = 7
STATE_COL_START = 8

# ── Trip-overview pipeline state columns ─────────────────────────────────────
# Single source of truth shared by trip_overview (rendering) and mainwindow
# (the double-click / column-run / context-menu handlers). Each column maps to
# one or more statemachine keys:
#   - "Read & Summarize" combines Read Directory (sv2) + Write Summary (sv3).
#     run_keys are listed in RUN ORDER so updateState's downstream invalidation
#     resolves correctly (set ReadDirExif first, then WritePictures).
#   - "gate" is the key used for eligibility (stateOKtorun / explainAbort) and
#     the WriteBlog no-JPGs special case; a multi-key column is ✅ only when ALL
#     its run_keys are done.
#   - "menu" is the Trip-menu DICT KEY used to look up the action to run when a
#     column header/cell is double-clicked. It must match the key in the Trip
#     menu spec (which stays unnumbered even though the display titles carry the
#     1.–5. prefixes), so it is NOT the same as the numbered "label" shown here.
STATE_COLUMNS = [
    {"label": "1 Read &\nSummarize", "menu": "Read & Summarize",
     "gate": "ReadDirExif", "run_keys": ["ReadDirExif", "WritePictures"],
     "before": "Reading and summarizing picture directory...",
     "after": "✅ Read & Summarize complete."},
    {"label": "2 Write\nBlog", "menu": "Write Blog",
     "gate": "WriteBlog", "run_keys": ["WriteBlog"],
     "before": "Create a blog entry ...",
     "after": "✅ Blog successfully created."},
    # Build Website (sv5) retired — Freeze already builds the site; Publish Day
    # (Freeze + Commit) covers it. Publish Day combines Freeze (sv6) + Write
    # Commit (sv7) — ✅ only when BOTH keys are done; gate is Freeze (the first,
    # for eligibility). Mirrors the combined "Read & Summarize" column.
    {"label": "3 Publish\nDay", "menu": "Publish Day",
     "gate": "Freeze", "run_keys": ["Freeze", "WriteCommit"],
     "before": "Publishing the day (freeze + website commit) ...",
     "after": "✅ Day published."},
]
STATE_LABELS = [c["label"] for c in STATE_COLUMNS]

# Metadata back up (💾) is a row action like Geotag and Sync Sidecars, not a
# pipeline step — it writes one ZIP of the day's WORK to a spare card and
# never touches a RAW. It sits LAST because that is where it falls in the
# day's timeline: the evening job, after everything else has been done.
# RAW backup (💿) sits right after it — the other half of "protect today's
# work": a plain folder copy of the day's PICTURES to a spare card/HDD. Same
# timeline slot, same "row action, not a pipeline step" reasoning.
TRANSLATIONS_COL = STATE_COL_START + len(STATE_COLUMNS)
BACKUP_COL = TRANSLATIONS_COL + 1
RAW_BACKUP_COL = BACKUP_COL + 1


# A day without JPGs can never grow a blog, so that 🚫 cell is dead (not
# clickable). The other 🚫 — a step that ran but had nothing to build — MUST stay
# clickable: add a species to the day and re-running it becomes meaningful.
NO_JPG_TOOLTIP = "No JPGs available — blog step suppressed."


def cell_is_inert(symbol, tooltip):
    """True when a trip-overview cell must not react to a click."""
    return symbol == "🚫" and tooltip == NO_JPG_TOOLTIP


def state_cell_symbol(sm, col, jpgs):
    """(symbol, tooltip) for one trip-overview state column from a StateMachine.

    A multi-key column (Read & Summarize) is ✅ only when ALL run_keys are done;
    failure and eligibility use the gate key. Mirrors the symbol rules used
    across populate / refresh so both paths stay identical."""
    keys = col["run_keys"]
    gate = col["gate"]
    write_commit_done = sm.Taskstate.get("WriteCommit", [False])[0]

    if any(k not in sm.Taskstate for k in keys):
        return "⚪", "Unknown step."

    states = [sm.Taskstate[k] for k in keys]
    all_done = all(done and (msg == "Successfully run." or is_nothing_to_do(msg))
                   for done, msg, *_ in states)
    failed = next(((done, msg) for done, msg, *_ in states
                   if (not done) and "failed" in msg.lower()), None)

    if all_done:
        # A step that ran fine but had nothing to produce (a day without any
        # recognized species) is not a ✅ — nothing was published. Show the
        # suppressed sign with the module's own explanation.
        nothing = next((msg for _done, msg, *_ in states if is_nothing_to_do(msg)), None)
        if nothing:
            return "🚫", nothing[len(NOTHING_TO_DO_PREFIX):].capitalize()
        if write_commit_done:
            return "🔒", "Step completed. Workflow is frozen after WriteCommit."
        return "✅", "Successfully run."
    if failed:
        return "❌", failed[1]
    if gate == "WriteBlog" and jpgs == 0:
        return "🚫", NO_JPG_TOOLTIP
    if sm.stateOKtorun(gate):
        return "🔘", "Click on the sphere to run this step."
    return "⚪", sm.explainAbort(gate, raiseSV=False)


def _dot_icon(color_hex: str, size: int = 10):
    """A small solid-colour circle icon. Used (not just a text/foreground
    colour) for the Write Blog draft/reviewed tint because Qt's item-view
    :selected style-sheet rule (trip_table's "strong selection colour")
    unconditionally overrides an item's text colour once it's the selected
    cell — an icon paints independently of that and stays visible either way."""
    from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QBrush
    from PyQt6.QtCore import Qt as _Qt
    pm = QPixmap(size, size)
    pm.fill(_Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor(color_hex)))
    p.setPen(_Qt.PenStyle.NoPen)
    p.drawEllipse(0, 0, size, size)
    p.end()
    return QIcon(pm)


_DRAFT_TINT    = "#c9770a"
_REVIEWED_TINT = "#2f7d43"


def _tint_write_blog_cell(item, tooltip, day_path):
    """Once the '2 Write Blog' step shows ✅, tint it orange while the blog
    text is still an untouched default and green once it's been reviewed or
    edited — the same distinction Edit Blogs' tab dots already show (🟠/🟢),
    now visible at a glance in the main grid without opening the editor.
    A day without any blog text yet is orange too: its blog shows a stand-in text.
    No-op when the day folder itself is not there (deleted, or its drive is unplugged)."""
    from utils.trip_config import trip_blog_review_state
    from PyQt6.QtGui import QColor
    ini_path = day_path / "blog.ini"
    if not day_path.is_dir():
        return
    if not ini_path.is_file():
        color, tip = _DRAFT_TINT, "\nNo blog text of your own yet. Double-click to write it."
    elif trip_blog_review_state(ini_path):
        color, tip = _DRAFT_TINT, "\nStill an auto-written draft — open Edit Blogs to review it."
    else:
        color, tip = _REVIEWED_TINT, "\nBlog text reviewed."
    item.setForeground(QColor(color))
    item.setIcon(_dot_icon(color))
    item.setToolTip(tooltip + tip)


def state_cell_item(sm, col, jpgs, day_path=None):
    """state_cell_symbol wrapped in a centered QTableWidgetItem."""
    symbol, tooltip = state_cell_symbol(sm, col, jpgs)
    item = QTableWidgetItem(symbol)
    item.setToolTip(tooltip)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    if cell_is_inert(symbol, tooltip):
        item.setFlags(Qt.ItemFlag.NoItemFlags)
    if symbol == "✅" and col["gate"] == "WriteBlog" and day_path is not None:
        _tint_write_blog_cell(item, tooltip, day_path)
    return item

# Extensions the image preview dialog considers "photo files" — matches the
# affirmative filter in ImagePreviewDialog.discover_images. _day_health uses
# the same set so its no-GPS count aligns with the dialog's view (PNG
# screenshots and other non-image rows in data_files.csv are ignored).
PHOTO_EXTENSIONS = bare(CAMERA_PHOTO)  # canonical table — see utils/raw_extensions.py

# Families whose location must be hidden on the public site (GPS stripped from
# the website copy). Keep in sync with engine/websupport.py OBSCURE_FAMILIES.
# A day whose only special status is such "obscured" species is marked with a
# lock 🔒 rather than a warning ⚠️ (which is reserved for real species typos).
OBSCURE_FAMILIES = {"orchidaceae"}


def _verified_crc_set(trip_root):
    """crc32 keys whose translation a human has verified, read straight from the
    per-trip cache (NOT the GUI's master translator) so the count reflects THIS
    trip. Matches CachedTranslate.getCRC32 (crc32.aixm of the utf-8 text)."""
    from engine.translatelib import memory_file
    from utils.languages import second
    cachefile = trip_root / "admin" / memory_file(second())     # the open master's language pair
    verified = set()
    if not cachefile.exists():
        return verified
    try:
        with open(cachefile, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="^")
            next(reader, None)  # header
            for row in reader:
                if len(row) > 3 and row[0] and row[3] == "1":
                    verified.add(int(row[0]))
    except Exception:
        pass
    # Plus the computer-wide memory: the validation panel ticks a text verified
    # on another trip or master, so the sphere must agree with what it shows.
    try:
        from engine.translatelib import shared_verified_crcs
        verified |= shared_verified_crcs()
    except Exception:
        pass
    return verified


def _has_supported_file(files_cell):
    """True if a data_pictures.csv 'Files' cell (e.g. "['a.HEIC', 'a_DxO.jpg']")
    lists at least one supported photo file — excludes PNG-only screenshots."""
    for fn in files_cell.strip("[]").replace("'", "").replace('"', "").split(","):
        fn = fn.strip()
        if "." in fn and fn.rsplit(".", 1)[-1].lower() in PHOTO_EXTENSIONS:
            return True
    return False


def _translation_counts(review_day_path, verified_crcs):
    """(total, unverified) distinct Headline/Description texts for the day, read
    from data_pictures.csv — the per-UPN RESOLVED text the panel validates and
    the blog renders (NOT data_files.csv, whose per-file rows can hold divergent
    variants and over-count). None if data_pictures.csv is absent. Normalization
    mirrors the render (Description '#'-stripped); PNG-only UPNs are excluded."""
    pics_csv = review_day_path / "data_pictures.csv"
    if not pics_csv.exists():
        return None
    texts = set()
    try:
        with open(pics_csv, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                if not _has_supported_file(row.get("Files") or ""):
                    continue
                h = row.get("Headline") or ""
                if h != "":
                    texts.add(h)
                d = row.get("Description") or ""
                if d != "":
                    if d[0:1] == "#":
                        d = d[1:]
                    texts.add(d)
    except Exception:
        return None
    unverified = sum(1 for t in texts
                     if crc32.aixm(t.encode("utf-8")) not in verified_crcs)
    return len(texts), unverified


def _format_translations_cell(counts, none_tooltip="No translation data yet."):
    """Shared Trip/Album renderer: a sphere showing translation-validation
    state from a precomputed (total, unverified) tuple — 🟢 all verified, 🔵
    at least one pending, blank when there are no translatable texts. counts
    is None when there is no data to judge yet (caller supplies the tooltip
    for that case, since "why" differs between Trip and Album)."""
    if counts is None:
        text, tip = "", none_tooltip
    else:
        total, unverified = counts
        if total == 0:
            text, tip = "", "No texts to translate on this day."
        elif unverified == 0:
            text, tip = "🟢", f"All {total} translation{'s' if total != 1 else ''} verified."
        else:
            text, tip = "🔵", (f"{unverified} of {total} translation"
                               f"{'s' if total != 1 else ''} still need validation.")
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setToolTip(tip)
    return item


def _format_translations_item(review_day_path, verified_crcs):
    """Trip-overview cell — counts read from data_pictures.csv (Trip-specific
    disk source); see _format_translations_cell for the shared rendering."""
    counts = _translation_counts(review_day_path, verified_crcs)
    return _format_translations_cell(
        counts, none_tooltip="Write Summary not yet run for this day.")


def _count_pictures(day_path, files=None):
    """Distinct UniquePictureNames among the day folder's own picture files
    (top level only) — the picture count, matching what PhotoLab shows. A RAW
    and its XMP sidecar / DxO render share one UPN, so they count once (not as
    separate files).

    `files` lets a caller that already listed the folder (e.g. the bulk
    populate loop, which also needs the plain file/JPG counts) pass that
    listing in rather than have this glob the same folder again."""
    from engine.filecsv import deriveUniquePictureName
    # Count only primary images, not sidecars: an orphan .xmp/.dop is not a
    # picture, and a present one shares its RAW's UPN anyway — and PICTURE
    # holds no sidecar extensions, so no subtraction is needed.
    #
    # This used to import PICTURE_EXTS from engine.trip_delete_scan. A display
    # count has no business depending on the DELETE scanner's constant, and the
    # coupling had teeth: when every other list learned .nrw, this one did not,
    # and the Pictures column read 342 for a day the pipeline had just written
    # 377 rows for. Same table as everyone else now. A movie is a picture of
    # the day too: without VIDEO a reset day counted 9 of its 10.
    from utils.mac_files import is_mac_shadow
    primary = PICTURE | VIDEO
    upns = set()
    for f in (files if files is not None else day_path.glob("*")):
        if is_mac_shadow(f):
            continue                    # '._X.jpg' would count as picture '._x'
        if f.is_file() and f.suffix.lower() in primary:
            u = (deriveUniquePictureName(f.name) or "").strip()
            if u:
                upns.add(u)
    return len(upns)


def on_card_status(trip_root, day_name):
    """engine.card_catalogue.day_overview for one day, or None — for the
    single-row refreshes (the full overview reads it once for all days)."""
    try:
        from engine.card_catalogue import day_overview
        return day_overview(trip_root).get(day_name)
    except Exception:
        return None


def _on_card_part(on_card):
    """(how many, tooltip line) for the pictures of a day still on a card
    (choose before copying): not copied yet plus left there blue or purple.
    (0, "") for a day with none."""
    if not on_card:
        return 0, ""
    from engine.card_catalogue import stayed_shown
    waiting, stayed = on_card.get("waiting", 0), on_card.get("stayed", 0)
    shown = stayed_shown()
    n = waiting + (stayed if shown else 0)
    cards = ", ".join(on_card.get("cards", [])) or "a card"
    if not n:
        return 0, (f"{stayed} blue or purple picture(s) left on {cards}, out of sight "
                   f"(Settings ▸ Cards)." if stayed else "")
    parts = []
    if waiting:
        parts.append(f"{waiting} not copied yet")
    if stayed and shown:
        parts.append(f"{stayed} blue or purple, left there")
    tip = (f"{n} picture(s) still on {cards}: {', '.join(parts)}. "
           f"They show in the day's pictures; Copy the keepers brings them in.")
    if stayed and not shown:
        tip += f" {stayed} blue or purple left there are out of sight (Settings ▸ Cards)."
    return n, tip


def _format_total_files_item(pictures, health, on_card=None):
    """Build the Pictures cell with the species-health marker and tooltip,
    from a precomputed picture count and _day_health() result (or None). Both
    are cheap to recompute for one day — refresh_day_health does exactly
    that — but the bulk populate loop computes them once per day and shares
    them with _format_gps_item rather than re-reading the same folder/CSVs
    for each cell.

    `on_card`: the day's day_overview entry — pictures still on a card are
    added as "+ N on card" (they are not in the folder, so not in `pictures`)."""
    total = pictures
    n_card, card_tip = _on_card_part(on_card)
    if n_card:
        total = f"{pictures} + {n_card} on card" if pictures else f"{n_card} on card"
    if health is None:
        text = str(total)
        tooltip = "Read & Summarize has not run for this day yet."
    else:
        warnings, no_gps, obscured = health
        # Priority: a real species typo (⚠️) outranks an obscured-location
        # species (🔒); a clean day is ✅. Obscured species are intentional
        # (location hidden on the website), so they must not look like an error.
        if warnings > 0:
            species_mark = "⚠️"
            species_tip = f"{warnings} species typo{'s' if warnings != 1 else ''}"
        elif obscured > 0:
            species_mark = "🔒"
            species_tip = f"{obscured} obscured-location species (GPS hidden on the website)"
        else:
            species_mark = "✅"
            species_tip = "All species OK"
        text = f"{total}  {species_mark}"
        tooltip = species_tip
    if card_tip:
        tooltip = f"{tooltip}\n{card_tip}"
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    item.setToolTip(tooltip)
    return item


def _format_gps_item(pictures, health):
    """Build the GPS cell — styled to match the Album overview's GPS column
    (✅ vs an amber '📍 N missing' count) instead of Trip's old binary
    📍/❓ glyph — from the same precomputed picture count and _day_health()
    result _format_total_files_item uses (see its docstring)."""
    from PyQt6.QtGui import QColor
    if health is None:
        item = QTableWidgetItem("")
        item.setToolTip("Read & Summarize has not run for this day yet.")
    else:
        total = pictures
        _warnings, no_gps, _obscured = health
        if no_gps == 0:
            item = QTableWidgetItem("✅")
            item.setToolTip("Every picture of this day has GPS.")
        else:
            item = QTableWidgetItem(f"📍 {no_gps}")
            item.setForeground(QColor("#b26500"))
            all_missing = (no_gps == total)
            if all_missing:
                item.setToolTip(f"ALL {no_gps} pictures of this day are missing GPS.")
            else:
                item.setToolTip(f"{no_gps} of {total} pictures have no GPS.")
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _format_backup_item(day_dir):
    """Build the Back-up (💾) cell for one day.

    Like the geotag glyph beside it, the cell reports rather than decorates: it
    says whether this day's work is already on the card, so the column answers
    "what is protected?" at a glance instead of only offering an action.

    Costs one directory scan plus one small read from the day's existing ZIP —
    the manifest, through the central directory, not the whole archive.
    """
    from PyQt6.QtGui import QColor
    from gui.overview_table import action_cell
    from gui.work_backup_dialog import backup_location
    dest = backup_location()
    if not dest:
        item = action_cell("💾", "Back up the day's work — no SV INDEX card chosen yet. "
                                 "Opens so you can pick one.")
        item.setForeground(QColor(theme.INK_FAINT))
        return item
    try:
        from engine import work_backup as wb
        st = wb.day_status(day_dir, dest)
    except Exception:      # a report, never a blocker
        return action_cell("💾", "Back up the day's work.")
    if st["state"] == "current":
        return action_cell("💾", f"Work backed up {st['reason']}.")
    if st["state"] == "stale":
        item = action_cell("💾", f"Work has changed since the last backup "
                                 f"({st['reason']}). Click to back it up again.")
        item.setForeground(QColor(theme.WARN))
        return item
    if st["state"] == "empty":
        item = action_cell("💾", "Nothing to back up yet — this day has no "
                                 "sidecars, JPGs or blog text.")
        item.setForeground(QColor(theme.INK_FAINT))
        return item
    item = action_cell("💾", "The work on this day has NEVER been backed up. "
                             "Click to write it to the SV INDEX card.")
    item.setForeground(QColor(theme.WARN))
    return item


def _format_raw_backup_item(day_dir, trip_name: str, total_pictures: int, state: dict):
    """Build the RAW backup (💿) cell for one day, from the REMEMBERED status
    (engine.raw_backup.backup_status_verified) rather than a live count — see
    format_raw_backup_status for the Compact/Full/Incomplete/Missing wording,
    shared with the RawBackupPanel picker so the two never disagree.

    `state` is loaded ONCE for the whole table by the caller (one JSON read,
    not one per day) — see populate_trip_overview. Beyond that, status needs
    no destination access for a TRACKED day unless the destination is
    currently reachable at all (in which case a cheap presence check catches
    a day deleted from the drive after the fact — see backup_status_verified)
    — a day with no recorded run still needs one legacy destination count,
    same cost the old per-day check always paid, but now only for days not
    yet tracked.
    """
    from PyQt6.QtGui import QColor
    from gui.overview_table import action_cell
    from gui.raw_backup_dialog import raw_backup_location, format_raw_backup_status
    from engine.raw_backup import backup_status_verified, count_copied
    dest = raw_backup_location()
    if not dest:
        item = action_cell("💿", "Copy this day's pictures to a RAW backup — "
                                 "no location chosen yet. Opens so you can pick one.")
        item.setForeground(QColor(theme.INK_FAINT))
        return item
    if total_pictures == 0:
        item = action_cell("💿", "Nothing to copy — this day has no files.")
        item.setForeground(QColor(theme.INK_FAINT))
        return item
    status = backup_status_verified(day_or_name(day_dir), total_pictures, state, dest, trip_name)
    rec = state.get(day_or_name(day_dir))
    if status == "not_copied" and count_copied(day_dir, dest, trip_name) > 0:
        status = "legacy"
    label, tooltip, color_key = format_raw_backup_status(status, rec, total_pictures)
    item = action_cell(f"💿 {label}", tooltip)
    if color_key == "done":
        item.setForeground(QColor(theme.DONE_FG))
    elif color_key == "warn":
        item.setForeground(QColor(theme.WARN))
    return item


def _format_on_card_item(status):
    """The On card (📇) cell for one day, from engine.card_catalogue.day_overview:
    how many pictures still wait on a card, ✅ when all were copied (or left on
    the card purple), empty for a day read the usual way."""
    from gui.overview_table import action_cell
    if not status:
        return QTableWidgetItem("")
    if status["waiting"]:
        cards = ", ".join(status["cards"])
        item = action_cell(f"📇 {status['waiting']}",
                           f"{status['waiting']} picture(s) of this day are still on "
                           f"{cards}. Double-click to copy the keepers.")
        return item
    if status.get("stayed"):
        from engine.card_catalogue import stayed_shown
        cards = ", ".join(status["cards"])
        return action_cell(
            "✅", f"The keepers of this day were copied. {status['stayed']} blue or "
                  f"purple picture(s) stayed on {cards}"
                  + (": give one another colour in the day's pictures and copy the "
                     "keepers again to bring it in, as long as the card is not "
                     "formatted." if stayed_shown() else
                     ", out of sight (Settings ▸ Cards)."))
    return action_cell("✅", "The keepers of this day were copied from the card.")


def _format_geotag_item(day_name, gpslogs_root):
    """Build the Geotag (🛰️) cell for one day.

    The glyph is not just decoration: it says whether this day's tracklog was
    actually FOUND in the GPS logs folder, so the column doesn't promise an
    action it can't complete. Found → 🛰️, ready to run with the log pre-loaded.
    Not found → the faint words "no log", which still open the dialog, because
    browsing to a log by hand (a phone GPX, a log filed under another name) is
    exactly what that dialog is for. Words, not a dimmed 🛰️: an emoji is drawn
    in its own colours and ignores the foreground, so a dimmed one looked the
    same as a bright one (backlog 1.12). Costs one path lookup per day."""
    from PyQt6.QtGui import QColor
    from gui.overview_table import action_cell
    log_path = ""
    if gpslogs_root:
        try:
            from engine.tracklog_geotag import find_day_tracklog
            log_path = find_day_tracklog(day_name, gpslogs_root) or ""
        except Exception:      # discovery is a convenience, never a blocker
            log_path = ""
    if log_path:
        return action_cell("🛰️", f"Geotag from tracklog — fills missing GPS and "
                                 f"altitude for this day from {Path(log_path).name}.")
    item = action_cell("no log",
                       "Geotag from tracklog — no log found for this day in the GPS "
                       "logs folder. Opens anyway so you can browse for a GPX or log "
                       "file yourself."
                       if gpslogs_root else
                       "Geotag from tracklog — no GPS logs folder configured "
                       "(Master ▸ Masters ▸ Repository Settings…). Opens so you can browse for a "
                       "GPX or log file yourself.")
    item.setForeground(QColor(theme.INK_FAINT))   # theme-aware, readable on both
    return item


def refresh_day_health(main_window, day_name):
    """Re-read data_pictures.csv for `day_name` and update its Pictures and
    GPS cells. Called from ImagePreviewDialog.closeEvent so the table
    reflects GPS / species fixes the user just made.

    Logs what it does so we can tell from the green box whether the refresh
    actually hit the row — surgical updates have failed silently before."""
    logger = logging.getLogger("speciesviewer")
    table = getattr(main_window, "trip_table", None)
    if table is None:
        logger.debug(f"refresh_day_health: no trip_table on main_window for {day_name}")
        return
    try:
        from utils.trip_identity import resolve_trip_picture_root
        image_root = Path(resolve_trip_picture_root(
            _config.get("trip", "tripbiotadatabase", fallback=""), kind="trip")
            or Path(_config.get("project", "picturedirectory")).parent)
        trip_root = Path(_config.get("trip", "tripbiotadatabase"))
    except Exception as e:
        logger.debug(f"refresh_day_health: config lookup failed: {e}")
        return
    review_root = trip_root / "metadata" / "review"
    day_path = day_folder(image_root, day_name)
    if not day_path.exists():
        logger.debug(f"refresh_day_health: day folder doesn't exist: {day_path}")
        return
    for row in range(table.rowCount()):
        cell = table.item(row, 0)
        if cell and cell.text() == day_name:
            pictures = _count_pictures(day_path)
            health = _day_health(review_root / day_name)
            new_item = _format_total_files_item(
                pictures, health, on_card_status(trip_root, day_name))
            table.setItem(row, 1, new_item)
            gps_item = _format_gps_item(pictures, health)
            table.setItem(row, GPS_COL, gps_item)
            logger.debug(
                f"refresh_day_health: row {row} for {day_name} → "
                f"{new_item.text()!r}, GPS → {gps_item.text()!r}"
            )
            return
    logger.debug(f"refresh_day_health: no matching row for {day_name}")


def _day_health(review_day_path):
    """Return (warnings_count, no_gps_count, obscured_count) for the day.

    GPS is read from data_files.csv (same source the image preview dialog
    uses, so the trip-overview marker stays consistent with the dialog's
    "clean day" determination) and aggregated by UniquePictureName — a
    UPN has GPS if ANY of its file rows (ORF / XMP / JPG) has it.

    Warnings come from data_pictures.csv (errormessage is a UPN-only column).
    Obscured = pictures whose TargetPath is in an OBSCURE_FAMILY (location
    hidden on the website); surfaced as a 🔒 marker, not a warning.

    Returns None if data_files.csv doesn't exist yet (Read Directory hasn't
    been run for this day)."""
    files_csv = review_day_path / "data_files.csv"
    pictures_csv = review_day_path / "data_pictures.csv"
    if not files_csv.exists():
        return None

    upn_has_gps = {}
    try:
        with open(files_csv, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                ext = (row.get("WindowsExtension") or "").lower()
                if ext not in PHOTO_EXTENSIONS:
                    continue  # PNG screenshots, XMP sidecars, etc.
                upn = row.get("UniquePictureName", "")
                if not upn:
                    continue
                has_gps = bool((row.get("Composite:GPSPosition") or "").strip()) \
                       or bool((row.get("EXIF:GPSLatitude") or "").strip())
                upn_has_gps[upn] = upn_has_gps.get(upn, False) or has_gps
    except Exception:
        return None
    no_gps = sum(1 for has in upn_has_gps.values() if not has)
    if no_gps:
        logger = logging.getLogger("speciesviewer")
        sample = [upn for upn, has in upn_has_gps.items() if not has][:5]
        logger.debug(
            f"_day_health: {review_day_path.name} has {no_gps} UPN(s) "
            f"without GPS in data_files.csv. Sample: {sample}"
        )

    warnings = 0
    obscured = 0
    if pictures_csv.exists():
        try:
            with open(pictures_csv, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f, delimiter=";")
                for row in reader:
                    if (row.get("errormessage") or "").strip():
                        warnings += 1
                    tp = (row.get("TargetPath") or "").lower()
                    if any(fam in tp for fam in OBSCURE_FAMILIES):
                        obscured += 1
        except Exception:
            pass
    return warnings, no_gps, obscured


def count_files(path, files=None):
    """(total file count, JPG count) for a day folder — a raw filesystem glob,
    not CSV-derived, so it reflects files added since the last Read Directory
    (e.g. a JPG just exported from DxO PhotoLab). Shared by populate and
    refresh_trip_row so a Read & Summarize re-run actually updates the JPEG
    Files cell instead of leaving it at whatever it read the first time.

    `files` lets a caller that already listed the folder pass it in — see
    _count_pictures."""
    from utils.mac_files import is_mac_shadow
    all_files = [f for f in (files if files is not None else path.glob("*"))
                 if not is_mac_shadow(f)]      # a Mac's '._' file is not a picture
    jpg_files = [f for f in all_files if f.suffix.lower() == ".jpg"]
    return len(all_files), len(jpg_files)


def _show_trip_not_ready(self, image_root, review_root, trip_root):
    """The active trip cannot be shown because one of its folders isn't there.

    This used to log "Invalid directory paths." — once per refresh, so a freshly
    imported trip filled the log with a red-flag message that named no path, no
    cause and no fix. It is usually not even an error: a trip imported from
    another machine has no pictures until they are copied across.

    So: say WHICH folder is missing and WHY, in the tab where the day table
    would be, with a button to the setting when the setting is the problem. One
    INFO line in the log, not a warning per refresh.
    """
    from utils.config import get_currentpictures_root

    pictures_missing = not image_root.exists()
    repo_missing = not review_root.exists()
    cp_root = get_currentpictures_root()

    # A trip on a drive that is not attached is not gone: say which drive, and
    # offer nothing to change or remove (2026-12-22, T7 unplugged on the Mac).
    from utils.drives import missing_drive
    drive = missing_drive(trip_root) if repo_missing else ""
    if drive:
        headline = f"This trip is on the drive {drive}, which is not attached."
        detail = (f"Expected the trip's own data in {review_root}.\n\n"
                  f"Nothing is lost. Attach the drive and the trip shows again.")
        fix_setting = False
    elif repo_missing:
        headline = "This trip's folders are not on this machine."
        detail = (f"Expected the trip's own data in {review_root}.\n\n"
                  f"Either the Trip Database path points somewhere else, the trip "
                  f"has not been created/imported here yet, or it was deleted and "
                  f"only its registration is left.")
        fix_setting = True
    elif not cp_root:
        headline = "The CurrentPictures root is not set on this machine."
        detail = ("Each trip stores its picture folder relative to that root, so "
                  "without it the pictures cannot be located at all.")
        fix_setting = True
    else:
        headline = "This trip's pictures are not on this machine yet."
        detail = (f"Expected them in {image_root}.\n\n"
                  f"Copy the day folders there, then run Read & Summarize. "
                  f"(If they live somewhere else, correct the CurrentPictures "
                  f"root or the trip's picture folder.)")
        fix_setting = False

    self.logger.info(f"Active trip not ready — {headline} ({trip_root.name})")

    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(24, 24, 24, 24)

    title = QLabel(headline)
    title.setStyleSheet(f"font-weight: bold; color: {theme.WARN};")
    title.setWordWrap(True)
    layout.addWidget(title)

    body = QLabel(detail)
    body.setWordWrap(True)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(body)

    row = QHBoxLayout()
    if fix_setting:
        btn = QPushButton("Open Repositories…")
        def _open_settings():
            from settings.reposettings import RepoSettingsDialog
            RepoSettingsDialog(self).exec()
            populate_trip_overview(self)      # re-check with whatever was saved
        btn.clicked.connect(_open_settings)
        row.addWidget(btn)
    if repo_missing and not drive:
        # The other reading of "not on this machine": the trip is GONE and what
        # is left is its registration — a husk folder still listed in the Trips
        # panel (that panel is a directory listing), plus remembered paths in the
        # GUI cache. Offer the way out here, where the dead end is discovered,
        # instead of leaving Explorer as the only option.
        rm_btn = QPushButton("Remove this trip from this machine…")
        def _remove_trip():
            from gui.trip_retire import retire_trip_dialog
            retire_trip_dialog(self, str(trip_root))
            populate_trip_overview(self)      # repaint whatever state we ended in
        rm_btn.clicked.connect(_remove_trip)
        rm_btn.setToolTip("Deletes only this machine's copy and its registration. "
                          "The master, the album and the published website are "
                          "not touched.")
        row.addWidget(rm_btn)
    row.addStretch()
    layout.addLayout(row)
    layout.addStretch()

    self.yellow_tabs.addTab(panel, "Active Trip")
    # Do NOT force this tab: the left column decides which scope shows.
    self.sync_yellow_to_mode()


def show_nothing_open(self, tab_title, headline, detail):
    """An empty Trip/Album tab that SAYS nothing is open. Without a tab of its own
    the scope's pill had nothing to show, so the previous scope's panel stayed on
    screen — on a fresh laptop, "Album: Tucson_2023" under the Trip pill. Shared by
    the trip and album overviews."""
    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(24, 24, 24, 24)
    title = QLabel(headline)
    title.setStyleSheet("font-weight: bold;")
    title.setWordWrap(True)
    layout.addWidget(title)
    body = QLabel(detail)
    body.setWordWrap(True)
    layout.addWidget(body)
    layout.addStretch()
    self.yellow_tabs.addTab(panel, tab_title)
    # Do NOT force this tab: the left column decides which scope shows.
    self.sync_yellow_to_mode()


def _nice_date(day: str) -> str:
    """'2016-03-17' -> '17 March 2016' (as it is when it does not parse)."""
    from datetime import datetime
    try:
        d = datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return day
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _other_days_note(dates: dict, hidden: int, outside_read=()):
    """A gentle line above the table: the trip shows its own dates; a day read
    earlier outside them is shown too, and says why; the pictures folder may
    hold more days, untouched."""
    from PyQt6.QtWidgets import QLabel
    f, t = dates.get("fromdate", ""), dates.get("todate", "")
    text = f"This trip shows its own days, {_nice_date(f)} to {_nice_date(t)}."
    if outside_read:
        days = ", ".join(_nice_date(d) for d in outside_read)
        one = len(outside_read) == 1
        text += (f" It also shows {days}: {'it lies' if one else 'they lie'} "
                 f"outside those dates, but {'it was' if one else 'they were'} "
                 f"already read for this trip.")
    if hidden:
        more = "1 more day" if hidden == 1 else f"{hidden} more days"
        text += (f" Your pictures folder holds {more} as well; they stay just "
                 f"as they are.")
    text += " To change which days belong to the trip, change its dates with " \
            "Trips ▸ Select or Update Trip…."
    note = QLabel(text)
    note.setWordWrap(True)
    note.setStyleSheet(f"color: {theme.INK_MUTED}; font-style: italic;")
    return note


def populate_trip_overview(self):
    self.update_trip_label()
    # Keep the left Trips panel's active-trip ▶ marker in sync after any trip
    # switch (panel click, create/select-trip dialog, add-to-master, …).
    panel = getattr(self, "trip_panel", None)
    if panel is not None:
        try:
            panel._refresh_highlights()
        except Exception:
            pass
    self.remove_existing_overview_tab()
    # No active trip (e.g. just after retiring one, or a fresh machine) is a
    # legitimate empty state, not an error — say so in the tab, quietly, instead of
    # logging the "Invalid directory paths." warning meant for a broken trip.
    if not _config.get("trip", "tripbiotadatabase", fallback="").strip():
        show_nothing_open(self, "Active Trip", "No trip is open.",
                          "Pick a trip in the Trips list on the left, or start a "
                          "new one with Trips ▸ Create Trip.")
        return
    # Get image and statemachine directories. WP8: the trip's picture root comes
    # from its explicit picture_root when present, else the active-day parent.
    from utils.trip_identity import resolve_trip_picture_root
    image_root = Path(resolve_trip_picture_root(
        _config.get("trip", "tripbiotadatabase", fallback=""), kind="trip")
        or Path(_config.get("project", "picturedirectory")).parent)
    trip_root = Path(_config.get("trip", "tripbiotadatabase"))
    review_root = trip_root / "metadata" / "review"

    if not image_root.exists() or not review_root.exists():
        _show_trip_not_ready(self, image_root, review_root, trip_root)
        return

    trip_name = image_root.name

    # Get all image day folders. Skip dot-folders (e.g. .preview_cache) — they are
    # tool caches, not trip days, and the EXIF scan already prunes them too.
    # In day order; a row's key is its DAY (day_or_name), which every click
    # hands on to the pipeline — never the folder's own name.
    image_days = sorted([d for d in image_root.iterdir()
                         if d.is_dir() and not d.name.startswith(".")], key=day_or_name)
    self._trip_overview_day_snapshot = tuple(d.name for d in image_days)
    # Only the days within the trip's dates: a pictures folder may hold a
    # whole year. The rows are also what the steps run on, so the other days
    # are left alone, not just hidden. A day already read always stays.
    from engine.trip_range import days_in_range, trip_days
    from utils.trip_config import read_trip_ini
    _dates = read_trip_ini(str(trip_root)) or {}
    image_days, hidden_days = days_in_range(
        image_days, _dates.get("fromdate", ""), _dates.get("todate", ""),
        trip_days(trip_root))

    # Pipeline state columns come from the shared STATE_COLUMNS registry.
    # "Read & Summarize" is one column tracking both sv2 (Read Directory) and
    # sv3 (Write Summary) — see STATE_COLUMNS at the top of this module.
    self.state_labels = STATE_LABELS
    self.state_keys = [c["gate"] for c in STATE_COLUMNS]

    expected_messages = {
        "sv1makerepository": "MakeRepository succeeded.",
        "sv2readdirexif": "Successfully run.",
        "sv3writepictures": "Successfully run.",
        "sv4writeblog": "Successfully run.",
        "sv5buildwebsite": "Successfully run.",
        "sv6freeze": "Successfully run.",
        "sv7writecommit": "Successfully run."
    }

    # Translations status is read once per trip from the per-trip cache.
    verified_crcs = _verified_crc_set(trip_root)
    translations_col = STATE_COL_START + len(self.state_labels)
    # In-Blog checkbox column: append it AFTER Translations so the state-column
    # indices and the double-click handlers that map column -> step stay
    # untouched. Unticking a day (e.g. the 'iphone' folder) keeps it out of the
    # blog — sv4WriteBlog then drops it from the index, like an empty day.
    inblog_col = INBLOG_COL
    # The "Write Blog" state cell to grey out immediately when a day is excluded.
    blog_state_col = STATE_COL_START + next(
        (j for j, c in enumerate(STATE_COLUMNS) if c["gate"] == "WriteBlog"), 1)
    excluded = read_excluded_days(trip_root)
    # Resolved once for the whole table, not per row — the Geotag cell only needs
    # to know where to look for each day's log.
    from utils.config import get_gpslogs_root
    gpslogs_root = get_gpslogs_root()
    # RAW-backup status likewise: one JSON read for the whole table, not one
    # destination scan per day — see _format_raw_backup_item.
    from engine.raw_backup import load_backup_state
    raw_backup_state = load_backup_state(trip_root)
    # On card: the card catalogue, read once (no disk, no ExifTool).
    try:
        from engine.card_catalogue import day_overview
        on_card = day_overview(trip_root)
    except Exception as e:
        logging.getLogger("speciesviewer").debug(
            f"No card catalogue for the trip overview: {e}")
        on_card = {}

    # +1 for Translations, +1 for the trailing In-Blog column. Translations and
    # In-Blog are LAST on purpose so the state-column indices (and the
    # double-click handlers that map column -> step) are untouched. There is no
    # separate Progress column — a day's "done and locked" state is the 🔒 glyph
    # on the 3 step columns themselves (state_cell_symbol), not a 4th column.
    header_labels = (
        ["Day", "Pictures", "JPEG\nFiles", "GPS", "Geo-\ntag", "Sync\nSidecars",
         "On\ncard", "In\nBlog"]
        + self.state_labels
        + ["Trans-\nlations", "Metadata\nbackup", "RAW\nbackup"]
    )
    assert STATE_COL_START + len(self.state_labels) + 3 == len(header_labels), (
        f"trip_table column count {STATE_COL_START + len(self.state_labels) + 3} != "
        f"{len(header_labels)} header labels — column layout drifted.")
    # Shared with Unfiled/Days/Album — see gui/overview_table.py. The four
    # non-default arguments are what keeps this table behaving exactly as it did:
    #   select="cells"    the context menu runs every pipeline cell you selected
    #   edit_cells=False  cells here are plain QTableWidgetItems (editable by
    #                     default); a double-click must run a step, not type
    #   row_header=True   the row numbers stay visible (a label, not a button)
    #   min_section/row_height None — 10 columns have to fit a laptop
    self.trip_table = make_overview_table(
        header_labels, rows=len(image_days),
        # Pictures, JPEG Files and GPS auto-size to their content (short glyph
        # markers like "N ✅" or "📍 3" that don't fit a stretched column).
        fit_columns=(1, 2, GPS_COL, GEOTAG_COL, BACKUP_COL, RAW_BACKUP_COL,
                    translations_col, inblog_col, ON_CARD_COL),
        min_section=None, row_height=None,
        select="cells", edit_cells=False, row_header=True)
    # A trip that never chose before copying does not need the On card column.
    self.trip_table.setColumnHidden(ON_CARD_COL, not on_card)

    def _paint_blog_state_excluded(row, day_name):
        """Grey the day's Write-Blog cell to show it is excluded (or leave the
        live state when re-included; a refresh restores the real symbol)."""
        if day_name in excluded:
            cell = QTableWidgetItem("🚫")
            cell.setToolTip("Excluded from the blog ('In Blog' unticked) — "
                            "no blog page is written or published for this day.")
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.trip_table.setItem(row, blog_state_col, cell)

    def _on_trip_inblog_toggled(row, checked, day_name):
        if checked:
            excluded.discard(day_name)
        else:
            excluded.add(day_name)
        write_excluded_days(trip_root, excluded)
        _paint_blog_state_excluded(row, day_name)

    for i, day in enumerate(image_days):
        day_key = day_or_name(day)
        # ONE folder listing and ONE data_files.csv/data_pictures.csv read per
        # day, shared by the Pictures, JPEG Files and GPS cells below — these
        # used to glob the same folder 3x and parse the same two CSVs up to
        # 2x each, which was real cost multiplied by every day in the trip.
        # os.scandir(), not day.glob("*") — pathlib's glob compiles and runs a
        # pattern match per entry even for a bare "*" and re-stats every
        # result; scandir's DirEntry reuses the attributes Windows' directory
        # enumeration already returned. Same entries (files AND subfolders,
        # like glob("*")) as plain Path objects, just listed the fast way.
        with os.scandir(day) as _it:
            day_entries = list(_it)
        day_files = [Path(e.path) for e in day_entries]
        total, jpgs = count_files(day, files=day_files)
        pictures = _count_pictures(day, files=day_files)
        # RAW-backup status needs a FILES-only count — engine.raw_backup scans
        # with is_file(), so a day with a stray subfolder (e.g. a .trash left
        # inside the day itself, from a card-cull done before this became a
        # full trip) must not count it as "one more file" or the status
        # falsely reads 'Incomplete' forever. DirEntry.is_file() reuses the
        # scandir() attributes (no extra stat), so this stays free — unlike
        # Path.is_file() on an already-converted day_files entry.
        raw_backup_total = sum(1 for e in day_entries if e.is_file())
        health = _day_health(review_root / day_key)

        self.trip_table.setItem(i, 0, QTableWidgetItem(day_key))
        self.trip_table.setItem(i, 1, _format_total_files_item(
            pictures, health, on_card.get(day_key)))

        jpgs_item = QTableWidgetItem(str(jpgs))
        jpgs_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.trip_table.setItem(i, 2, jpgs_item)

        self.trip_table.setItem(i, GPS_COL, _format_gps_item(pictures, health))
        self.trip_table.setItem(i, GEOTAG_COL, _format_geotag_item(day_key, gpslogs_root))

        # Sync Sidecars column — not persisted, starts as ⚪
        sync_item = QTableWidgetItem("⚪")
        sync_item.setToolTip("Not yet run.")
        sync_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trip_table.setItem(i, SYNC_COL, sync_item)
        self.trip_table.setItem(i, ON_CARD_COL, _format_on_card_item(on_card.get(day_key)))
        self.trip_table.setItem(i, BACKUP_COL, _format_backup_item(day))
        self.trip_table.setItem(i, RAW_BACKUP_COL,
                                _format_raw_backup_item(day, image_root.name, raw_backup_total,
                                                        raw_backup_state))

        # Match statemachine folder
        review_day = review_root / day_key
        # Create a StateMachine instance for this day
        sm = StateMachine(str(trip_root), str(review_day), readState=True)

        # Loop through each state column (Read & Summarize is one column
        # tracking sv2+sv3 — see STATE_COLUMNS / state_cell_item). A day locked
        # after WriteCommit shows 🔒 on these cells directly (state_cell_symbol)
        # — that IS the "done and published" signal; there is no separate
        # Progress column.
        for j, col in enumerate(STATE_COLUMNS):
            self.trip_table.setItem(i, STATE_COL_START + j,
                                    state_cell_item(sm, col, jpgs, day_path=day))

        # Translations column: texts on this day still needing validation
        self.trip_table.setItem(i, translations_col,
                                _format_translations_item(review_root / day_key, verified_crcs))

        # In-Blog column (last): a checkbox to keep a day out of the blog. A cell
        # WIDGET (not a checkable item) so the tick sits centered and no stray
        # cell-editor box appears on select. Mirrors the album overview.
        inblog_cb = QCheckBox()
        inblog_cb.setChecked(day_key not in excluded)
        inblog_cb.setToolTip(
            "Include this day in the blog.\nUntick to keep a day out (e.g. the "
            "'iphone' folder) — the blog step then skips it and it drops from the "
            "index.")
        inblog_cb.toggled.connect(
            lambda checked, r=i, dn=day_key: _on_trip_inblog_toggled(r, checked, dn))
        inblog_holder = QWidget()
        _inblog_lay = QHBoxLayout(inblog_holder)
        _inblog_lay.setContentsMargins(0, 0, 0, 0)
        _inblog_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _inblog_lay.addWidget(inblog_cb)
        self.trip_table.setCellWidget(i, inblog_col, inblog_holder)

        # If already excluded, reflect it in the Write-Blog cell now.
        _paint_blog_state_excluded(i, day_key)

    # Layout
    overview_widget = QWidget()
    layout = QVBoxLayout()
    header_row = QHBoxLayout()
    header_label = QLabel(f"Trip Overview: {trip_name}")
    header_label.setStyleSheet("font-weight: bold; font-size: 16px;")
    header_row.addWidget(header_label)
    header_row.addStretch()
    trip_map_btn = QPushButton("🗺 Map whole trip")
    trip_map_btn.setToolTip("Plot every day of this trip on one map (all species), "
                            "with the travel path")
    trip_map_btn.clicked.connect(self.open_trip_map)
    header_row.addWidget(trip_map_btn)

    # Edit Blogs — the new multi-day tabbed editor (gui/trip_blog_editor.py,
    # ported from Album's), for bulk review across the whole trip. Trip's
    # existing single-day editor (CreateBlogDialog, reached via the "2 Write
    # Blog" column) is untouched and stays the fine-grained per-day tool.
    def _open_trip_blog_editor():
        from gui.trip_blog_editor import TripBlogEditorDialog
        dlg = TripBlogEditorDialog(self, image_days, trip_root, excluded_days=excluded)
        # Non-modal so a day's Species viewer can sit open beside it while you
        # write the blog for that day (matches Album's editor). The editor
        # already refreshes the overview in its own closeEvent.
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self._trip_blog_editor_dlg = dlg     # keep a ref (PyQt GC)
        dlg.show()
    edit_blogs_btn = QPushButton("Edit Blogs")
    edit_blogs_btn.setToolTip("Open the tabbed blog editor to edit titles, text and "
                              "settings for every day.")
    edit_blogs_btn.clicked.connect(_open_trip_blog_editor)
    header_row.addWidget(edit_blogs_btn)

    # Write All Blogs — bulk-runs the "2 Write Blog" step across every eligible
    # day, same as double-clicking that column's header (handle_column_run_all
    # already gates jpgs==0 days the same way the cell double-click does — no
    # new runner logic needed). Trip's per-day "2 Write Blog" column stays for
    # fine-grained control; this is additive. Matches Album's "Write All Blogs".
    write_blog_col = STATE_COL_START + next(
        (j for j, c in enumerate(STATE_COLUMNS) if c["menu"] == "Write Blog"), 1)
    write_all_blogs_btn = QPushButton("Write All Blogs")
    write_all_blogs_btn.setToolTip(
        "Write every eligible day's blog entry — the same bulk action as "
        "double-clicking the '2 Write Blog' column header.")
    write_all_blogs_btn.clicked.connect(lambda: self.handle_column_run_all(write_blog_col))
    header_row.addWidget(write_all_blogs_btn)

    # Publish Trip — bulk-runs the "3 Publish Day" step (Freeze + Commit) across
    # every eligible day, same as double-clicking that column's header, matching
    # Album's "Publish Album" bulk button (virttrip_overview.py).
    publish_col = STATE_COL_START + next(
        (j for j, c in enumerate(STATE_COLUMNS) if c["menu"] == "Publish Day"), 2)
    publish_trip_btn = QPushButton("Publish Trip")
    publish_trip_btn.setToolTip(
        "Publish every eligible day (Freeze + Commit) — the same bulk action as "
        "double-clicking the '3 Publish Day' column header.")
    publish_trip_btn.clicked.connect(lambda: self.handle_column_run_all(publish_col))
    header_row.addWidget(publish_trip_btn)

    # Reset Trip — also in the Trips menu, beside the pipeline; a button here
    # for visibility. Warn-outlined (not filled) so it doesn't blend
    # in with the routine action buttons beside it — it clears the day
    # directories and active data (pictures/master untouched, review-first).
    def _open_reset_trip_dialog():
        from gui.trip_process import EmptyTripDataDialog
        spec = self._find_trip_menu_spec("Reset Trip")
        if spec:
            EmptyTripDataDialog(self, spec).exec()
    reset_trip_btn = QPushButton("Reset Trip")
    reset_trip_btn.setToolTip(
        "Clear this trip's day directories and reset the active data to empty "
        "templates so the pipeline can be re-run. Pictures and the master are "
        "untouched.")
    reset_trip_btn.setStyleSheet(
        f"QPushButton {{ border: 1.5px solid {theme.WARN}; color: {theme.WARN}; }}")
    reset_trip_btn.clicked.connect(_open_reset_trip_dialog)
    header_row.addWidget(reset_trip_btn)

    layout.addLayout(header_row)
    # Days read earlier that lie outside the dates stay in the table; the
    # note must say why (the 25th of "range-test", read last week).
    from utils.day_folders import day_of as _day_of
    _f, _t = _dates.get("fromdate", ""), _dates.get("todate", "")
    outside_read = [_day_of(d) for d in image_days
                    if _f and _t and _day_of(d) and not (_f <= _day_of(d) <= _t)]
    if hidden_days or outside_read:
        layout.addWidget(_other_days_note(_dates, len(hidden_days), outside_read))
    if outside_read:
        # The question that offers to widen the dates (once per session).
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._check_trip_dates)
    layout.addWidget(self.trip_table)
    overview_widget.setLayout(layout)

    self.yellow_tabs.addTab(overview_widget, "Active Trip")
    # Do NOT force this tab: the left column decides which scope shows.
    self.sync_yellow_to_mode()

    self.trip_table.cellDoubleClicked.connect(self.handle_trip_table_double_click)
    # The row number is a label only: clicking or double-clicking it does
    # nothing (it used to re-run the day's steps — hidden and easy to hit).
    self.trip_table.verticalHeader().setSectionsClickable(False)
    self.trip_table.horizontalHeader().sectionDoubleClicked.connect(self.handle_column_run_all)
    self.trip_table.customContextMenuRequested.connect(self.handle_trip_table_context_menu)
    # Keep Trip menu in sync with the selected row
    self.trip_table.currentCellChanged.connect(self.handle_trip_table_current_changed)
