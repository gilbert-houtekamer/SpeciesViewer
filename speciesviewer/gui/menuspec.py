import configparser
import logging

logger = logging.getLogger("speciesviewer")

from PyQt6.QtWidgets import QMessageBox
from gui.menu import MenuSpec  # assuming class is defined elsewhere
from gui.sdcard_read import ReadSDCardDialog
from gui.trip_process import (ReadDirDialog, ReadSummarizeDialog, TripCreationDialog,
        PublishDayDialog,
        WritePicturesDialog, CreateBlogDialog, FreezeDialog, WriteCommitDialog,
        CountSpeciesDialog, RedoTripBlogsDialog, MergeTripDialog,
        MasterPipelineDialog, ConvertAvibaseDialog,
        SyncSidecarsDialog, EmptyTripDataDialog, SpeciesCollectionDialog,
        BlogAdminDialog, PhotoMechanicDialog,
        SmallMasterDialog, InstallSmallMasterDialog,
        )
from gui.virttrip_process import (VirtualTripCreationDialog,
                                   VirttripWriteBlogDialog, VirttripRedoBlogDialog,
                                   VirttripBuildWebsiteDialog,
                                   retire_trip_to_virttrip,
                                   ExportVirtualTripDialog, ImportVirtualTripDialog,
                                   require_full_master)
from utils.config import _config, debug_enabled
from utils.runtime_files import svconfig_path
from utils.trip_config import read_trip_ini
import gui.days_process as days_process
import gui.unfiled_view as unfiled_view
import os
import sys
from settings.settings_window import SettingsWindow
from dialogs.setting import AboutDialog
from utils.batch_config import generate_svconfig_ini
from engine.statemachine import StateMachine

import batch.sv1MakeReposity
import batch.sv2ReadDirExif
import batch.sv3WritePictures
import batch.sv4WriteBlog
# Build Website (sv5) is no longer a separate menu STEP, but its work (species
# pages + the all-species index → frozen/allspecies.csv, which sv7 reads) is
# folded into Publish Day. So the module stays wired in.
import batch.sv5BuildWebsite
import batch.sv6Freeze
import batch.sv7WriteCommit
import batch.svr2CountSpecies
import batch.svr4UpdateTrips
import batch.svr5MergeSpeciesCollections
import batch.svr6ExportTrip
import batch.svr7ArchiveVerdict
import batch.svr9RedoBlog
import batch.svu2avibase
import batch.svu5SyncSidecars
import batch.svu8PhotoMechanic
import batch.svu6EmptyTripData
import batch.svu9SmallMaster
import batch.svu7Wikipedia
import batch.svv1MakeVirtualRepository
import batch.svv3WriteBlog
import batch.svv4BuildWebsite
import batch.svv7ExportVirtualTrip
from utils.ini_io import read_ini
from gui.master_switch import masters_menu
from gui.wait_picture import on_top
from gui.theme import mono_font as _mono_font


def build_menu_spec(main_window):
    # Load config and statemachine
    generate_svconfig_ini()
    module_config = configparser.ConfigParser()
    read_ini(module_config, svconfig_path())

    # fallback "": with no master configured generate_svconfig_ini writes no
    # file — the same empty paths as "no active trip", which the gating handles.
    sm = StateMachine(
        module_config.get("repository", "BiotaDatabase", fallback=""),
        module_config.get("project", "PictureDirectory", fallback=""),
        readState=True
    )

    def make_enabled_checker(statusname):
        # A pipeline step needs an ACTIVE trip as well as its statemachine's OK:
        # with no trip selected the (empty) statemachine reports "OK to run the
        # first step", which would leave the whole trip pipeline clickable in the
        # no-trip state. has_active_trip is defined below and resolved at call time.
        return lambda: has_active_trip() and sm.stateOKtorun(statusname)

    def make_tooltip(statusname):
        try:
            return sm.explainAbort(statusname, raiseSV=False)
        except:
            return None

    # ── Menu-gating predicates (Phase 1). They read the LIVE config / window
    # state and are re-evaluated every time a menu opens (see gui/menu.py
    # aboutToShow), so an item greys as soon as the relevant selection changes.
    # "configured" mirrors the existing self-guards: a non-empty, quote-stripped
    # path. Items with no precondition (Settings, Create Trip,
    # Testbed, Sync Sidecars, …) are deliberately left ungated.
    def _cfg(section, key):
        return _config.get(section, key, fallback="").replace('"', "").replace("'", "").strip()

    def has_master():
        return bool(_cfg("master", "masterbiotadatabase"))

    def has_full_master():
        # BigBoy (full master), not a SmallMaster install (readonly_locked=yes) —
        # the non-dialog twin of virttrip_process.require_full_master.
        return has_master() and _config.get(
            "master", "readonly_locked", fallback="no").strip().lower() != "yes"

    def has_active_trip():
        return bool(_cfg("trip", "tripbiotadatabase"))

    def has_active_album():
        return bool(_cfg("virttrip", "virttripbiotadatabase"))

    def has_active_day():
        return bool(getattr(main_window, "active_day_folder", ""))

    def has_trip_and_master():
        return has_active_trip() and has_master()

    # ── Phase 2: lifecycle-milestone gates for the To Master chain. Cheap reads:
    # merge-done comes from the marker MasterPipelineDialog already writes
    # (<master>/admin/master_commits.csv, keyed by the trip's picture root);
    # retire-done from the retired_to_album flag stamped into trip.ini; the
    # "days published" state from a short-memoised scan of the trip's day folders.
    def _active_picture_root():
        pic = _cfg("project", "picturedirectory")
        return os.path.dirname(pic.rstrip("/\\")) if pic else ""

    def _norm(p):
        return os.path.normpath(p).lower() if p else ""

    def has_merged():
        # The record Merge writes (engine.master_commits): relative to this
        # machine's CurrentPictures folder, so it still matches on another drive.
        master = _cfg("master", "masterbiotadatabase")
        target = _active_picture_root()
        if not master or not target:
            return False
        from engine.master_commits import committed_at
        from utils.config import get_currentpictures_root
        return committed_at(master, target, get_currentpictures_root()) is not None

    def has_retired():
        trip_db = _cfg("trip", "tripbiotadatabase")
        if not trip_db:
            return False
        try:
            return bool((read_trip_ini(trip_db) or {}).get("retired_to_album", ""))
        except Exception:
            return False

    def _scan_trip_publish(trip_db):
        # (any_day_published, all_jpg_days_published). A day is "publishable" when
        # its picture folder holds >0 JPGs; "published" when its WriteCommit
        # statemachine step is done. all_jpg_days_published is vacuously True with
        # no JPG day, so Merge also requires any_day_published (real work done).
        if not trip_db:
            return False, False
        try:
            from utils.trip_identity import resolve_trip_picture_root
            image_root = resolve_trip_picture_root(trip_db, kind="trip")
            if not image_root:
                return False, False
            image_root = os.fspath(image_root)
            review_root = os.path.join(trip_db, "metadata", "review")
            names = os.listdir(image_root)
        except Exception:
            return False, False
        # Only real trip days count — folders named YYYY-MM-DD, the same convention
        # the retire flow and date-range derivation use. Auxiliary folders like
        # "iphone" carry JPGs but are never part of the day pipeline, so counting
        # them as unpublished JPG-days would keep Merge greyed forever.
        from utils.day_folders import day_of
        any_pub, all_jpg_pub = False, True
        for name in names:
            day_dir = os.path.join(image_root, name)
            day = day_of(day_dir)          # the folder's day, as the trip repo knows it
            if not day or not os.path.isdir(day_dir):
                continue
            try:
                has_jpg = any(f.lower().endswith(".jpg") for f in os.listdir(day_dir))
            except OSError:
                has_jpg = False
            try:
                sm_day = StateMachine(trip_db, os.path.join(review_root, day), readState=True)
                published = bool(sm_day.Taskstate.get("WriteCommit", [False])[0])
            except Exception:
                published = False
            if published:
                any_pub = True
            if has_jpg and not published:
                all_jpg_pub = False
        return any_pub, all_jpg_pub

    def _pub_state():
        # Memoise the day scan for a few seconds so opening a menu doesn't re-walk
        # the day folders every time; a Publish Day run rebuilds the whole menu.
        import time
        trip_db = _cfg("trip", "tripbiotadatabase")
        now = time.monotonic()
        c = getattr(main_window, "_publish_state_cache", None)
        if c and c[0] == trip_db and (now - c[1]) < 3.0:
            return c[2], c[3]
        st = _scan_trip_publish(trip_db)
        main_window._publish_state_cache = (trip_db, now, st[0], st[1])
        return st

    def any_day_published():
        return _pub_state()[0]

    def merge_ready():
        if not has_trip_and_master():
            return False
        any_pub, all_jpg_pub = _pub_state()
        return any_pub and all_jpg_pub

    def retire_ready():
        return has_full_master() and has_active_trip() and has_merged()

    def delete_trip_ready():
        return has_merged() and has_retired()

    def has_deleted_local():
        # Milestone stamped by Delete Local Files after it removed files.
        trip_db = _cfg("trip", "tripbiotadatabase")
        if not trip_db:
            return False
        try:
            return bool((read_trip_ini(trip_db) or {}).get("local_files_deleted", ""))
        except Exception:
            return False

    def species_names_published():
        # Every name in the trip's species list is also in the master's: nothing
        # left to push. Read fresh each time — a day can add a species later.
        trip_db = _cfg("trip", "tripbiotadatabase")
        master = _cfg("master", "masterbiotadatabase")
        if not (trip_db and master):
            return False

        def names(root):
            import csv as _csv
            path = os.path.join(root, "metadata", "active", "speciescollection.csv")
            with open(path, "r", encoding="utf-8", newline="") as f:
                return {(r.get("ScientificName") or "").strip().lower()
                        for r in _csv.DictReader(f, delimiter=";")} - {""}
        try:
            trip_names = names(trip_db)
            return bool(trip_names) and trip_names <= names(master)
        except (OSError, UnicodeDecodeError):
            return False

    # ── Read SD-cards: the front-stage ingest (M0). Copies pictures from a
    # folder (e.g. a mounted card) into the project pictures dir. Runs the copy
    # directly on a worker thread — no statemachine, no svconfig plumbing —
    # because it precedes any day/trip structure.
    read_sdcard = MenuSpec(
        callback=None,
        title="Read Card or Folder…",
        showsubdirectory=False,
        # Copies INTO the open trip's pictures folder; with no trip there is no
        # right place (it fell back to a stale folder — Sandbox test, 14 Oct).
        # Without a trip: Days ▸ Copy day from card, or the Unfiled lane.
        enabled=has_active_trip,
    )
    def _open_read_sdcard():
        # Non-modal: the copy/scan run on their own QThread (see
        # ReadSDCardDialog), so there's no reason to freeze the rest of SV
        # while a card reads. _try_start_background_op stops a second one
        # (any of the three read modes) starting at the same time.
        if not main_window._try_start_background_op("Read Card or Folder"):
            return
        dlg = ReadSDCardDialog(main_window, read_sdcard)
        main_window._read_sdcard_dlg = dlg  # keep alive while non-modal
        dlg.finished.connect(lambda *_: (main_window._end_background_op(),
                                         setattr(main_window, "_read_sdcard_dlg", None)))
        dlg.show()
    read_sdcard.callback = _open_read_sdcard

    # ── The other ingest lane: a card whose trip is not decided yet. Copies into
    # <CurrentPictures>/<year>/<year> unfiled/YYYY-MM-DD and claims nothing — no
    # trip, no Days entry — so a stack of cards can be emptied without answering
    # "which trip?" once per card. The inbox screen files each day afterwards.
    read_sdcard_unfiled = MenuSpec(
        callback=lambda: unfiled_view.read_card_into_unfiled(main_window),
        title="Read Card into Unfiled…",
        tooltip="Empty a card now, decide which trip it belongs to later",
        showsubdirectory=False,
    )
    # No longer a window: this switches the mode strip to Unfiled, where the
    # inbox now lives as a panel. Kept in the menu because it is still how you
    # ask for it by name when the strip is not where you are looking.
    unfiled_inbox = MenuSpec(
        callback=lambda: unfiled_view.open_unfiled_inbox(main_window),
        title="Unfiled Pictures…",
        tooltip="Show the unfiled inbox — days that belong to no trip yet",
        showsubdirectory=False,
    )

    # Two entries, not one screen with three jobs: Create starts empty and can only
    # write into a folder it makes itself; Select or Update loads the trip you pick
    # and can only write back into that one. The single "Create or Select" screen
    # inherited the active trip's settings as defaults, which is how greecedb's
    # identity was overwritten. See docs/plans/trip_dialog_and_ingest_lanes.md.
    trip_create = MenuSpec(
        callback=None,
        title="Create Trip…",
        batch_parms={
            'statusname': "MakeRepository",
            'module_called': batch.sv1MakeReposity.main,
            'before_msg': "Setting up your new trip…",
            'after_msg': "✅ Trip creation complete. Please review the log messages."
        }
    )
    trip_create.callback = lambda: TripCreationDialog(
        main_window, trip_create, mode="create").exec()

    trip_select = MenuSpec(
        callback=None,
        title="Select or Update Trip…",
        tooltip="Switch to another trip, or change this one's dates, texts and "
                "pictures folder",
        showsubdirectory=False,
    )
    # Shares trip_create's batch_parms: only Create Trip runs the repository build,
    # and this entry does not show that button.
    trip_select.batch_parms = trip_create.batch_parms
    trip_select.callback = lambda: TripCreationDialog(
        main_window, trip_select, mode="update").exec()

    sync_sidecars = MenuSpec(
        callback=None,
        title="Sync Lightroom & PhotoLab Metadata",
        enabled=has_active_trip,
        batch_parms={
            'statusname': "SyncSidecars",
            'module_called': batch.svu5SyncSidecars.main,
            'before_msg': "Comparing your ratings, colours and crops with PhotoLab's…",
            'after_msg': "✅ Sidecar sync complete.",
            'wait_picture': "mannikin"   # as its window
        }
    )
    sync_sidecars.callback = lambda: SyncSidecarsDialog(main_window, sync_sidecars).exec()

    read_dir = MenuSpec(
        callback=None,
        title="Read Directory",
        enabled=make_enabled_checker("ReadDirExif"),
        tooltip=make_tooltip("ReadDirExif"),                
        batch_parms={
            'statusname': "ReadDirExif",
            'module_called': batch.sv2ReadDirExif.main,
            'wait_picture': "golden_macaws",  # the same chatting macaws as Publish Day
            'before_msg': "Reading the day's pictures and their species…",
            'after_msg': "✅ Pictures read."
        }
    )
    read_dir.callback = lambda: ReadDirDialog(main_window, read_dir).exec()

    write_summary = MenuSpec(
        callback=None,
        title="Write Summary",
        enabled=make_enabled_checker("WritePictures"),
        tooltip=make_tooltip("WritePictures"),             
        batch_parms={
            'statusname': "WritePictures",
            'module_called': batch.sv3WritePictures.main,
            'wait_picture': "golden_macaws",  # the same chatting macaws as Publish Day
            'before_msg': "Summing up the day: species, times and places…",
            'after_msg': "✅ Summary written."
        }
    )
    write_summary.callback = lambda: WritePicturesDialog(main_window, write_summary).exec()

    # ── Read & Summarize: the default trip ingest (sv2 + sv3 in one step) ──
    # The EXIF cache makes re-reading cheap, so fresh data is the sensible
    # default. _read_summarize is the module the trip-overview column-run and
    # context-menu reuse (same chaining as the master pipeline's _master_ingest);
    # the single-day double-click / menu click opens ReadSummarizeDialog, which
    # runs the two steps via ChainedBatchRunner so both statemachine keys are
    # set in order. statusname here is informational — eligibility uses the
    # STATE_COLUMNS gate (ReadDirExif) and state is set per run_keys.
    def _read_summarize(args, _config):
        batch.sv2ReadDirExif.main(args, _config)
        batch.sv3WritePictures.main(args, _config)

    read_summarize = MenuSpec(
        callback=None,
        title="1. Read & Summarize",
        shortcut="Ctrl+D",
        enabled=make_enabled_checker("ReadDirExif"),
        tooltip=make_tooltip("ReadDirExif"),
        batch_parms={
            'statusname': "WritePictures",
            'module_called': _read_summarize,
            'wait_picture': "golden_macaws",  # the same chatting macaws as Publish Day
            'before_msg': "Reading your pictures and summing up the day…",
            'after_msg': "✅ Read & Summarize complete.",
        }
    )
    read_summarize.callback = lambda: ReadSummarizeDialog(main_window, read_summarize).exec()

    write_blog = MenuSpec(
        callback=None,
        title="2. Write Blog",
        enabled=make_enabled_checker("WriteBlog"),
        tooltip=make_tooltip("WriteBlog"),        
        batch_parms={
            'statusname': "WriteBlog",
            'module_called': batch.sv4WriteBlog.main,
            'wait_picture': "golden_macaws",  # the same chatting macaws as Publish Day
            'before_msg': "Preparing the day's blog…",
            'after_msg': "✅ Blog successfully created."
        }
    )
    write_blog.callback = lambda: CreateBlogDialog(main_window, write_blog).exec()

    # Build Website (sv5) retired — Freeze (sv6) already builds the website, so a
    # separate step was redundant. Publish Day (Freeze + Commit) is the publish
    # action now. The freeze_data / commit_website specs below stay for the
    # Advanced ▸ Legacy submenu.
    freeze_data = MenuSpec(
        callback=None,
        title="Freeze Data",
        enabled=make_enabled_checker("Freeze"),
        tooltip=make_tooltip("Freeze"),        
        batch_parms={
            'statusname': "Freeze",
            'module_called': batch.sv6Freeze.main,
            'before_msg': "Getting the day ready for the website…",
            'after_msg': "✅ The day is ready for the website.",
            'wait_picture': "golden_macaws"   # as its window
        }
    )
    freeze_data.callback = lambda: FreezeDialog(main_window, freeze_data).exec()    

    commit_website = MenuSpec(
        callback=None,
        title="Write Website Commit",
        enabled=make_enabled_checker("WriteCommit"),
        tooltip=make_tooltip("WriteCommit"),
        batch_parms={
            'statusname': "WriteCommit",
            'module_called': batch.sv7WriteCommit.main,
            'before_msg': "Putting the day on the website…",
            'after_msg': "✅ Please review updated Website.",
            'wait_picture': "golden_macaws"   # as its window
        }
    )
    commit_website.callback = lambda: WriteCommitDialog(main_window, commit_website).exec()

    # ── Publish Day: Freeze (sv6) + Write Website Commit (sv7) in one step ──
    # Mirrors Read & Summarize: the trip-overview column-run / context-menu reuse
    # this chained module; the menu click opens PublishDayDialog, which runs both
    # via ChainedBatchRunner so the two statemachine keys (Freeze, then
    # WriteCommit) are set in order. statusname is informational — eligibility
    # uses the STATE_COLUMNS gate (Freeze) and state is set per run_keys.
    def _publish_day(args, _config):
        # Publish Day = Freeze (sv6) + Write Commit (sv7). Freeze now builds the
        # complete website (incl. the all-species index → frozen/allspecies.csv
        # that sv7 reads), so the retired "Build Website" step is not needed here.
        species_msg = batch.sv6Freeze.main(args, _config)
        batch.sv7WriteCommit.main(args, _config)
        # Replaces the plain "✅ Day published." so the species count is the
        # last line of the day's publish, not one line among hundreds.
        return f"✅ Day published — {species_msg}." if species_msg else None

    publish_day = MenuSpec(
        callback=None,
        title="3. Publish Day",
        enabled=make_enabled_checker("Freeze"),
        tooltip=make_tooltip("Freeze"),
        batch_parms={
            'statusname': "WriteCommit",
            'module_called': _publish_day,
            'wait_picture': "golden_macaws",  # the same chatting macaws as Publish Day
            'before_msg': "Publishing the day on your website…",
            'after_msg': "✅ Day published.",
        }
    )
    publish_day.callback = lambda: PublishDayDialog(main_window, publish_day).exec()

    def _update_master_name_copies(master_db, changed):
        """After Edit Species List: the edited species' Dutch/English names onto
        the master's picture rows and species.csv (engine.species_name_copies) —
        asked first, with the count. Before 2026-11-30 they never followed."""
        from db.master_db import MasterDB
        from engine import species_name_copies as snc
        db = MasterDB(master_db)
        try:
            db.ensure_fresh()
            p = snc.plan(db, master_db, only=changed)
            if not p["pictures"] and not p["species"]:
                return
            lines = [f"• {sci}: “{old or '—'}” → “{new}” ({n} pictures)"
                     for sci, col, old, new, n in p["changes"][:8]]
            more = len(p["changes"]) - len(lines)
            if QMessageBox.question(
                    main_window, "Edit Species List",
                    f"The names you changed are also on {snc.summary(p)} in your "
                    f"master — that is what the website shows. Change them there too?"
                    f"\n\n" + "\n".join(lines) + (f"\n… and {more} more" if more > 0 else "")
                    + "\n\nThe pages show the new names after the next website rebuild.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
                return
            n_pic, n_sp = snc.apply(db, p)
            logger.info(f"Species names: changed on {n_pic:,} picture(s) and {n_sp:,} "
                        f"species in the master. The website shows them after a rebuild "
                        f"(Master ▸ Rebuild Websites…).")
        except Exception as e:
            logger.warning(f"Could not update the species names in the master: {e}",
                           exc_info=True)
            QMessageBox.warning(main_window, "Edit Species List",
                                f"The species list is saved, but the names on the master's "
                                f"pictures could not be changed:\n\n{e}")
        finally:
            db.close()

    # ONE species list. It used to be two entries on two files — "Edit Trip
    # Species List" and the master's "Edit Species List" — and which one you
    # happened to open decided who saw the correction. Now the shared master
    # list is always the one edited, and an active trip's working copy is
    # brought along so its pipeline steps see the new names too.
    def _edit_species_list():
        master_db = _config.get("master", "masterbiotadatabase", fallback="")
        trip_db = _config.get("trip", "tripbiotadatabase", fallback="")
        # No master configured (a standalone repo) → the trip's own list IS the
        # shared list, so edit that.
        base = master_db or trip_db
        if not base:
            return
        csv_path = os.path.join(base, "metadata", "active", "speciescollection.csv")
        if not os.path.exists(csv_path):
            QMessageBox.warning(main_window, "Edit Species List",
                                f"Species list not found:\n{csv_path}")
            return
        dlg = SpeciesCollectionDialog(main_window, csv_path)
        dlg.exec()
        if not getattr(dlg, "_saved_changes", False):
            return

        # Mirror the edited rows into the active trip's copy. Appending is
        # enough: a later row wins on read, so this updates the names without
        # rewriting the trip's file or disturbing anything else in it.
        changed = getattr(dlg, "changed_names", set())
        if trip_db and master_db and changed:
            trip_csv = os.path.join(trip_db, "metadata", "active", "speciescollection.csv")
            if os.path.exists(trip_csv):
                try:
                    from engine.speciesclassification import appendRowsToSpeciesCollection
                    rows = [r for r in dlg.all_rows
                            if (r.get("ScientificName") or "").strip() in changed]
                    appendRowsToSpeciesCollection(trip_csv, rows)
                except Exception as e:
                    logger.warning(f"Could not mirror species names into the trip: {e}")

        # The names are also COPIED onto the master's pictures and species rows,
        # which is what the pages read — bring the edited ones along.
        if master_db and changed:
            _update_master_name_copies(master_db, changed)

        # A name change → offer to re-summarize all days so it reaches the
        # pipeline (see MainWindow.rerun_summary_all_days).
        if trip_db:
            main_window.rerun_summary_all_days("Species names were changed.")

    edit_trip_species = MenuSpec(
        callback=_edit_species_list,
        title="Edit Species List",
        enabled=has_active_trip,
        showsubdirectory=False,
    )

    count_species = MenuSpec(
        callback=None,
        title="Species per Day…",
        enabled=has_active_trip,
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svr2CountSpecies.main,
            'before_msg': "Counting the species of each day…",
            'after_msg': "✅ Species report will be shown."
        }
    )
    def _show_count_species():
        # show(), not exec(): the report window is independent, so the Trip
        # overview stays clickable and you can chase a day's species errors
        # with the report still open beside it. main_window keeps the only
        # reference — the dialog has no Qt parent to keep it alive.
        dlg = CountSpeciesDialog(main_window, count_species)
        main_window._count_species_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    count_species.callback = _show_count_species

    def _show_album_count_species():
        # The album's own Count Species: the same independent window as the
        # trip's, reading the master over the album's dates.
        import batch.svv7CountSpecies
        from gui.trip_process import AlbumCountSpeciesDialog
        from gui.virttrip_process import _virttrip_spec
        spec = _virttrip_spec(batch.svv7CountSpecies.main,
                              "Counting the album's species ...",
                              "✅ Species report will be shown.")
        dlg = AlbumCountSpeciesDialog(main_window, spec)
        main_window._album_count_species_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _show_trip_trash():
        # The pictures deleted on this trip's days: look, restore, discard.
        # Independent window like Count Species; main_window keeps the reference.
        from pathlib import Path
        from gui.trip_trash_dialog import TripTrashDialog
        from utils.trip_identity import resolve_trip_picture_root
        trip_db = _cfg("trip", "tripbiotadatabase")
        pictures_root = resolve_trip_picture_root(trip_db, kind="trip")
        if not pictures_root:
            QMessageBox.information(main_window, "Trash",
                                    "This trip's picture folder could not be found.")
            return
        name = ((read_trip_ini(trip_db) or {}).get("trip_name") or Path(trip_db).name)
        dlg = TripTrashDialog(main_window, trip_db, pictures_root, name)
        main_window._trip_trash_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    trip_trash = MenuSpec(
        callback=_show_trip_trash,
        title="Trash (deleted pictures)…",
        enabled=has_active_trip,
        showsubdirectory=False,
        tooltip="Pictures deleted on this trip's days: restore some, or empty the trash",
    )

    manage_blogs = MenuSpec(
        callback=lambda: BlogAdminDialog(main_window).exec(),
        title="Delete a Blog…",
        showsubdirectory=False,
    )

    redo_trip_blogs = MenuSpec(
        callback=None,
        title="4. Make the Blogs Clickable",
        enabled=any_day_published,
        tooltip="Add species links & navigation",
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svr9RedoBlog.main,
            'before_msg': "Making the species names in your blogs clickable…",
            'after_msg': "✅ Blogs are now clickable (species links + navigation).",
            'wait_picture': "golden_macaws"   # as its window
        }
    )
    redo_trip_blogs.callback = lambda: RedoTripBlogsDialog(main_window, redo_trip_blogs).exec()

    empty_trip_data = MenuSpec(
        callback=None,
        title="Reset Trip…",
        enabled=has_active_trip,
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svu6EmptyTripData.main,
            'before_msg': "Resetting the trip…",
            'after_msg': "✅ Trip reset — ready to customize again."
        }
    )
    empty_trip_data.callback = lambda: EmptyTripDataDialog(main_window, empty_trip_data).exec()


    # Master updates
    merge_trip_species = MenuSpec(
        callback=None,
        title="Publish Species Names",
        enabled=has_trip_and_master,
        tooltip="Merge the trip's species into the master",
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svr5MergeSpeciesCollections.main,
            'before_msg': "Comparing the trip's species with the master's…",
            'after_msg': "✅ Review merge results, and decide to copy to master."
        }
    )
    merge_trip_species.callback = lambda: MergeTripDialog(main_window, merge_trip_species).exec()

    # Publication of the ACTIVE trip, both directions in one dialog (the album
    # has the identical door under Albums — same class, see gui/publish_dialog).
    # The old preview-and-remove table over EVERY published entry now lives under
    # Master ▸ Manage Site Publication, for listings whose repository is gone.
    def _manage_trip_publication():
        from gui.publish_dialog import TripPublishDialog
        TripPublishDialog(main_window).exec()

    manage_trips = MenuSpec(
        callback=_manage_trip_publication,
        title="5. Manage Trip Publication…",
        tooltip="List this trip on the site's trip index, or remove it from there",
        enabled=has_active_trip,
        showsubdirectory=False,
    )

    def _manage_site_publication():
        from gui.site_publication_dialog import SitePublicationDialog
        SitePublicationDialog(main_window).exec()

    manage_site_publication = MenuSpec(
        callback=_manage_site_publication,
        title="Manage Trip & Album Publication…",
        tooltip="Everything listed on the site's trip index — remove a listing "
                "whose trip or album you can no longer open",
        enabled=has_master,
        showsubdirectory=False,
    )

    # ── Master pipeline: ingest a trip's pictures into master itself ──
    # Three sequential steps wrapped in MasterPipelineDialog. Each
    # step's MenuSpec sets master_mode=True so generate_svconfig_ini
    # writes BiotaDatabase = master path (and MasterBiotaDatabase
    # blank) — the same "no trip" config the scripts have always
    # accepted from the CLI.
    def _master_ingest(args, _config):
        batch.sv2ReadDirExif.main(args, _config)
        batch.sv3WritePictures.main(args, _config)

    def _master_build(args, _config):
        # Build Website (all-species index → allspecies.csv) then Freeze.
        batch.sv5BuildWebsite.main(args, _config)
        batch.sv6Freeze.main(args, _config)

    master_ingest_spec = MenuSpec(
        callback=None,
        title="Read & Summarize (master)",
        showsubdirectory=False,
        batch_parms={
            'statusname':     "",
            'module_called':  _master_ingest,
            'before_msg':     "Reading the trip's pictures and their species…",
            'after_msg':      "✅ Step 2 of 4 done: pictures read and species identified.",
            'master_mode':    True,
            'wait_picture':   "chameleon",  # a long wait: something to look at
        },
    )
    master_build_spec = MenuSpec(
        callback=None,
        title="Build & Freeze (master)",
        showsubdirectory=False,
        batch_parms={
            'statusname':     "",
            'module_called':  _master_build,
            'before_msg':     "Building the species pages and copying your pictures into the master…",
            'after_msg':      "✅ Step 3 of 4 done: species pages built, pictures copied into the master.",
            'master_mode':    True,
            'wait_picture':   "chameleon",
        },
    )
    master_commit_spec = MenuSpec(
        callback=None,
        title="Commit to Master",
        showsubdirectory=False,
        batch_parms={
            'statusname':     "",
            'module_called':  batch.sv7WriteCommit.main,
            'before_msg':     "Adding the pictures to the master's lists…",
            'after_msg':      "✅ Done: the trip's pictures are in the master.",
            'master_mode':    True,
            'wait_picture':   "chameleon",
        },
    )
    # Step 1 runs the REGULAR Count Species — deliberately without
    # master_mode, so it reads the trip's day summaries and the trip's frozen
    # baseline. With master_mode it would scan the master's own review tree and
    # report on the whole collection. It goes first because the master is still
    # pre-trip at that moment, which is what makes the lifer verdict true.
    def _count_and_archive(args, _config):
        batch.svr2CountSpecies.main(args, _config)
        batch.svr7ArchiveVerdict.main(args, _config)

    master_verdict_spec = MenuSpec(
        callback=None,
        title="Count Species (final verdict)",
        showsubdirectory=False,
        batch_parms={
            'statusname':     "",
            'module_called':  _count_and_archive,
            'before_msg':     "Counting the trip's species…",
            'after_msg':      "✅ Step 1 of 4 done: the trip's species counted and stored in the master.",
        },
    )
    master_pipeline_steps = [
        ("1. Count Species (final verdict)",   master_verdict_spec, "verdict"),
        ("2. Read & Summarize",                master_ingest_spec,  "ingest"),
        ("3. Build Master Website & Freeze",   master_build_spec,   "freeze"),
        ("4. Commit to Master",                master_commit_spec,  "commit"),
    ]
    add_trip_pictures = MenuSpec(
        callback=None,
        title="Merge Pictures into Master…",
        enabled=merge_ready,
        tooltip="Copy the trip's pictures into the master",
        showsubdirectory=False,
    )
    add_trip_pictures.callback = lambda: MasterPipelineDialog(
        main_window, master_pipeline_steps).exec()

    # Add pictures from ANY folder to the master (trip-independent), via an
    # ephemeral micro-trip. First slice: scan + report only.
    def _add_pictures_to_master():
        from gui.add_to_master import AddToMasterDialog
        # Non-modal session controller — the user edits in the Trip tab while it
        # stays open. Keep a reference so it isn't garbage-collected.
        dlg = getattr(main_window, "_add_to_master_dialog", None)
        if dlg is None:
            dlg = AddToMasterDialog(main_window)
            main_window._add_to_master_dialog = dlg
        # Master mode: editable folder (e.g. leftovers from a moved trip).
        dlg.open_session()
    add_pictures_to_master_item = MenuSpec(
        callback=_add_pictures_to_master,
        title="Add Pictures to Master…",
        enabled=has_master,
        showsubdirectory=False,
    )

    def _open_lifecycle_board():
        # The lifecycle board is a VIEW over the same MenuSpecs + gating predicates
        # the menu uses (built here at click time, so specs defined further down
        # resolve fine). Both the menu and this board stay — companions.
        from gui.trip_lifecycle_board import TripLifecycleBoard

        def _raise_yellow_tab(match):
            # Bring a yellow-panel tab forward (best-effort). The pipeline steps and
            # Customize Album point here rather than firing a gated batch action —
            # the yellow panel is where the user picks what to run per day.
            try:
                tabs = getattr(main_window, "yellow_tabs", None)
                if tabs is not None:
                    for i in range(tabs.count()):
                        if match in tabs.tabText(i):
                            tabs.setCurrentIndex(i)
                            break
            except Exception as e:
                logger.info(f"lifecycle board: raise '{match}' tab: {e}")

        model = [
            {"title": "Trip", "sub": "the editable working repo",
             "gate": ("no edits possible", lambda: all(_pub_state())),
             "groups": [
                 # The pipeline steps are re-runnable any time and are driven per-day
                 # from the Active Trip yellow panel — so these cards NAVIGATE there
                 # (always enabled given a trip) rather than firing a gated batch step.
                 # The progress bar still shows how many days each step has reached.
                 {"label": "Pipeline — open the Active Trip panel to run per day", "blocks": [
                     {"title": "Read & Summarize", "desc": "Read photos, recognise species",
                      "on_click": lambda: _raise_yellow_tab("Active Trip"),
                      "enabled": has_active_trip, "close_after": True, "prog": "read"},
                     {"title": "Write Blog", "desc": "Generate the day blogs",
                      "on_click": lambda: _raise_yellow_tab("Active Trip"),
                      "enabled": has_active_trip, "close_after": True, "prog": "blog"},
                     {"title": "Publish Day", "desc": "Freeze & publish each day",
                      "on_click": lambda: _raise_yellow_tab("Active Trip"),
                      "enabled": has_active_trip, "close_after": True, "prog": "publish"},
                 ]},
                 {"label": "Publication (one state, trip → album)", "blocks": [
                     {"title": "Publish trip", "desc": "Advertise / un-advertise on the site",
                      "spec": manage_trips},
                 ]},
             ]},
            {"title": "To Master", "sub": "into the shared collection",
             "gate": ("no more changes", has_merged),
             "groups": [{"label": "Merge", "blocks": [
                 {"title": "Publish Species Names", "desc": "Push new species names to the master site",
                  "spec": merge_trip_species, "done": species_names_published},
                 {"title": "Merge Pictures into Master", "desc": "Copy the trip's pictures into the master",
                  "spec": add_trip_pictures, "done": has_merged},
             ]}]},
            {"title": "Album", "sub": "live master date-range view",
             "gate": ("changes now happen in the album", has_retired),
             "groups": [{"label": "Create & edit", "blocks": [
                 {"title": "Retire Trip to Album", "desc": "Create the album from the master",
                  "spec": retire_trip_item, "done": has_retired},
                 {"title": "Customize Album", "desc": "Show the album in the yellow panel",
                  "on_click": lambda: _raise_yellow_tab("Album"), "enabled": has_retired,
                  "close_after": True},
             ]}]},
            {"title": "Clean up", "sub": "reclaim local space",
             "gate": None,
             "groups": [{"label": "Delete", "blocks": [
                 {"title": "Delete Local Files", "desc": "Remove local originals already in the master",
                  "spec": delete_trip_item, "warn": True, "done": has_deleted_local},
                 {"title": "Delete Trip", "desc": "Permanently delete the trip repository",
                  "spec": delete_trip_repo_item, "warn": True},
             ]}]},
        ]
        TripLifecycleBoard(main_window, model).exec()

    trip_master_dashboard = MenuSpec(
        callback=_open_lifecycle_board,
        title="Trip to Master Dashboard…",
        enabled=has_active_trip,
        showsubdirectory=False,
    )

    # Edit the master speciescollection.csv directly — same dialog the
    # Write Summary trip flow exposes, just pointed at the master path.
    # Same one list as the Trip menu's entry — see _edit_species_list.
    edit_master_species = MenuSpec(
        callback=_edit_species_list,
        title="Edit Species List",
        enabled=has_master,
        showsubdirectory=False,
    )

    # The names that lead to a species (local, old scientific, older Dutch) —
    # see, add, remove (backlog 1.1). The master's table; no trip needed.
    def _species_names():
        from gui.species_names_dialog import open_species_names
        open_species_names(main_window)

    species_names_item = MenuSpec(
        callback=_species_names,
        title="Other Species Names…",
        enabled=has_master,
        showsubdirectory=False,
        tooltip="Local and older names that lead to a species: see, add or remove them",
    )

    def _manage_caches():
        from gui.cache_manager import ManageCachesDialog
        ManageCachesDialog(main_window).exec()

    def _rebuild_all_websites():
        from gui.rebuild_all_dialog import RebuildAllWebsitesDialog
        RebuildAllWebsitesDialog(main_window).exec()

    def _open_master_trash():
        from settings.trash_restore import RestoreTrashDialog
        root = _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
        if root:
            RestoreTrashDialog(main_window, root).exec()

    def _open_species_split():
        from gui.species_split_window import SpeciesSplitWindow
        root = _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
        if root:
            SpeciesSplitWindow(main_window, root).exec()

    def _open_master_cleanup():
        from gui.master_cleanup import MasterCleanupWindow
        root = _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
        if root:
            MasterCleanupWindow(main_window, root).exec()

    manage_caches = MenuSpec(
        callback=_manage_caches,
        title="Manage Caches…",
        showsubdirectory=False,
    )

    def _open_reference_manual():
        from gui.help_f1 import open_help_here
        open_help_here(main_window)     # the window you are in: its part

    def _open_getting_started():
        from utils.manual_path import getstarted_html
        from utils.open_path import open_in_browser
        page = getstarted_html()
        if page is None:
            QMessageBox.information(
                main_window, "Getting Started",
                "The Getting Started guide is not included in this copy of SpeciesViewer.")
            return
        open_in_browser(page)

    # utilities
        # Master updates
    convert_avibase = MenuSpec(
        callback=None,
        title="Bird Checklist (Excel)…",
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svu2avibase.main,
            'before_msg': "Making your Excel checklist…",
            'after_msg': "✅ XLSX checklist created.",
            # no wait_picture: the run is too quick to see one — the secretary
            # bird lives in ConvertAvibaseDialog itself (2026-10-20)
        }
    )
    convert_avibase.callback = lambda: ConvertAvibaseDialog(main_window, convert_avibase).exec()

    photo_mechanic = MenuSpec(
        callback=None,
        title="PhotoMechanic Keywords…",
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svu8PhotoMechanic.main,
            'before_msg': "Making the species keywords for Photo Mechanic…",
            'after_msg': "✅ PhotoMechanic snap files created."
        }
    )
    photo_mechanic.callback = lambda: PhotoMechanicDialog(main_window, photo_mechanic).exec()

    small_master = MenuSpec(
        callback=None,
        title="Create Small Master…",
        enabled=has_master,
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svu9SmallMaster.main,
            'before_msg': "Making your SmallMaster: copying the JPGs and their data…",
            'after_msg': "✅ SmallMaster copy complete.",
            'wait_picture': "tody_flycatcher",   # as its window (2026-12-02)
        }
    )
    small_master.callback = lambda: SmallMasterDialog(main_window, small_master).exec()

    wikipedia_item = MenuSpec(
        callback=None,
        title="Get Wikipedia Texts…",
        enabled=has_master,
        tooltip="Look up every species on Wikipedia once, for the species pages",
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svu7Wikipedia.main,
            'before_msg': "Looking up your species on Wikipedia…",
            'after_msg': "✅ Wikipedia texts fetched.",
            'wait_picture': "galapagos_flycatcher"   # as its window,
        }
    )

    def _open_wikipedia():
        from gui.wikipedia_dialog import WikipediaDialog
        WikipediaDialog(main_window, wikipedia_item).exec()
    wikipedia_item.callback = _open_wikipedia

    install_small_master = MenuSpec(
        callback=lambda: InstallSmallMasterDialog(main_window).exec(),
        title="Install Small Master…",
    )

    export_trip = MenuSpec(
        callback=None,
        title="Export Trip…",
        enabled=has_active_trip,
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svr6ExportTrip.main,
            'before_msg': "Packing the trip: its settings, species list and translations…",
            'after_msg': "✅ Trip export complete.",
        }
    )
    # Export Trip is a three-step window, the mirror of Import Trip: the ZIP
    # (export_trip's batch job), the metadata to the SV INDEX card, and the
    # pictures to spare cards — the last two the trip panel's backup columns.
    def _export_trip():
        from gui.trip_export_window import open_trip_export
        open_trip_export(main_window, 0, export_spec=export_trip)
    export_trip.callback = _export_trip

    def _import_trip(step=0):
        """Import Trip: the trip, then its metadata from the SV INDEX card, then
        its pictures from the cards and dumps — one window, three steps."""
        from gui.trip_import_window import TripImportWindow
        TripImportWindow(main_window, step=step).exec()

    import_trip = MenuSpec(
        callback=_import_trip,
        title="Import Trip…",
    )

    def _empty_card():
        """The other end of Read SD-cards: a card whose pictures have all been
        judged can have its keepers saved to a second card and then be re-used.
        Needs the trip because the verdicts live beside the trip's pictures."""
        from pathlib import Path
        from gui.card_empty_dialog import EmptyCardDialog
        from utils.trip_identity import resolve_trip_picture_root
        trip_root = _config.get("trip", "tripbiotadatabase", fallback="").strip()
        if not trip_root:
            QMessageBox.warning(main_window, "Empty a card",
                                "Open the trip the card was read into first.")
            return
        pic = resolve_trip_picture_root(trip_root, kind="trip")
        # The PICTURE folder's name ("2026 North Greece"), not the repo id
        # ("greecedb"). This ends up written on a physical card that gets read
        # months later, and it should match the prefix on every file inside it.
        EmptyCardDialog(main_window, Path(pic).name or Path(trip_root).name,
                        pic).exec()

    empty_card = MenuSpec(
        callback=_empty_card,
        title="Empty a Card…",
        tooltip="Check that a card's pictures are all dealt with, save the "
                "keepers to a second card, and mark it safe to format",
        enabled=has_active_trip,
        showsubdirectory=False,
    )

    export_virttrip = MenuSpec(
        callback=None,
        title="Export Album…",
        enabled=has_active_album,
        showsubdirectory=False,
        batch_parms={
            'statusname': "",
            'module_called': batch.svv7ExportVirtualTrip.main,
            'before_msg': "Packing the album: its settings, blog drafts and days…",
            'after_msg': "✅ Album export complete.",
            'virttrip_mode': True,
        }
    )
    export_virttrip.callback = lambda: ExportVirtualTripDialog(main_window, export_virttrip).exec()

    import_virttrip = MenuSpec(
        callback=lambda: ImportVirtualTripDialog(main_window).exec(),
        title="Import Album…",
        enabled=has_master,
    )


    virttrip_create = MenuSpec(
        callback=None,
        title="Create Album…",
        enabled=has_full_master,
        batch_parms={
            'statusname': "",
            'module_called': batch.svv1MakeVirtualRepository.main,
            'before_msg': "Setting up your new album…",
            'after_msg': "✅ Album created. Fill in the album details and select a date range."
        }
    )
    virttrip_create.callback = lambda: (
        require_full_master(main_window)
        and VirtualTripCreationDialog(main_window, virttrip_create).exec())
    # Two entries, as for trips: Create starts empty and only makes a new album;
    # Select or Update loads the active album and only writes back into it.
    virttrip_select = MenuSpec(
        callback=lambda: (
            require_full_master(main_window)
            and VirtualTripCreationDialog(main_window, virttrip_create, mode="update").exec()),
        title="Select or Update Album…",
        enabled=has_full_master,
    )

    # Read-only companion to Create: the date range is the thing you cannot
    # remember, and the master already knows it. Report only — see
    # gui/trip_finder_view.py.
    def _find_trips():
        if not require_full_master(main_window):
            return
        import gui.trip_finder_view as tf
        tf.show(main_window, _config)

    def _delete_trip_completely():
        from gui.force_delete_dialog import DeleteTripDialog
        DeleteTripDialog(main_window).exec()

    def _delete_album():
        from gui.force_delete_dialog import DeleteAlbumDialog
        DeleteAlbumDialog(main_window).exec()

    def _manage_album_publication():
        from gui.publish_dialog import AlbumPublishDialog
        AlbumPublishDialog(main_window).exec()

    find_trips = MenuSpec(
        callback=_find_trips,
        title="Find Trips in the Master…",
        enabled=has_full_master,
        tooltip="Report: date ranges that look like trips, to use when creating one",
        showsubdirectory=False,
    )

    rating_editor = MenuSpec(
        callback=lambda: main_window.open_rating_editor(),
        title="Trip Species Viewer",
        enabled=has_active_trip,
        showsubdirectory=False,
    )

    # ── Trip retirement: from the ACTIVE trip, create the successor virtual trip
    # (same name/range/text), build it (svv1), extract its master days (svv2),
    # and migrate the day blogs — one action. The svr7 delete stays separate.
    retire_trip_item = MenuSpec(
        callback=lambda: require_full_master(main_window)
                         and retire_trip_to_virttrip(main_window),
        title="Retire Trip to Album…",
        enabled=retire_ready,
        showsubdirectory=False,
    )

    # ── Retirement step 2: delete the trip's local files that are already in the
    # master. Ground-truth driven (engine/trip_delete_scan): walk the ACTUAL
    # files on disk under the trip picture root and classify each against the
    # master. A file is deletable only when a byte-identical copy is confirmed in
    # the master (its UPN is in the master AND its exact name is in the master
    # file list) — the master is the backup. 'keep' (not in master) and 'held'
    # (UPN in master but this exact local render is not) files are never touched.
    # Shows the full report; the explicit "Delete N files" button is the confirm.
    def _delete_trip_in_master():
        from PyQt6.QtWidgets import (QApplication, QMessageBox, QDialog, QVBoxLayout,
                                     QPlainTextEdit, QDialogButtonBox, QCheckBox)
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QFont
        import engine.trip_delete_scan as tds
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        trip_db = _config.get("trip", "tripbiotadatabase", fallback="").replace('"', "").replace("'", "")
        picdir = _config.get("project", "picturedirectory", fallback="").replace('"', "").replace("'", "")
        picture_root = os.path.dirname(picdir.rstrip("/\\")) if picdir else ""
        if not master or not trip_db or not picture_root:
            QMessageBox.warning(main_window, "Delete Trip Files",
                                "Select an active trip and a master first.")
            return
        from gui.wait_picture import run_waiting

        def _scan():
            rep = tds.scan_trip(picture_root, master, trip_db)
            det = tds.write_detail_csv(
                rep, os.path.join(trip_db, "metadata", "trip_delete_dryrun.csv")) \
                if rep.get("ok") else None
            return rep, det
        report, detail = run_waiting(
            main_window, "Comparing the trip's files with the master…", _scan)
        if not report.get("ok"):
            QMessageBox.warning(main_window, "Delete Trip Files", report.get("error", "Failed."))
            return
        t = report["totals"]
        text = tds.format_report(report)
        if detail:
            text += f"\n\nPer-file detail written to:\n{detail}"

        dlg = QDialog(main_window)
        dlg.setWindowTitle("Delete Trip Files Backed Up in Master")
        dlg.resize(760, 520)
        lay = QVBoxLayout(dlg)
        view = QPlainTextEdit(text, readOnly=True)
        view.setFont(_mono_font(10))
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        lay.addWidget(view)
        # Backlog 1.7: landscapes stay beside the day's pictures (a photobook)
        # unless the user un-ticks this. On by default — the master keeps its
        # copy either way, so keeping them risks nothing.
        n_land = t.get("landscape_pictures", 0)
        keep_land = QCheckBox(f"Keep landscapes on this computer ({n_land})")
        keep_land.setChecked(True)
        keep_land.setToolTip("Landscape pictures stay in the day folders, e.g. for a "
                             "photobook. The master keeps its copy either way.")
        keep_land.setEnabled(bool(n_land))
        lay.addWidget(keep_land)
        bb = QDialogButtonBox()
        bb.addButton(QDialogButtonBox.StandardButton.Cancel)
        del_btn = bb.addButton("Delete", QDialogButtonBox.ButtonRole.AcceptRole)
        del_btn.setStyleSheet("color: white; background-color: #b00020; padding: 4px 10px;")

        def _count():
            nf_, _np = tds.deletable_count(report, keep_land.isChecked())
            del_btn.setText(f"Delete {nf_} files")
            del_btn.setVisible(bool(nf_))
            return nf_
        keep_land.toggled.connect(lambda _on: _count())
        _count()
        bb.rejected.connect(dlg.reject)
        bb.accepted.connect(dlg.accept)
        lay.addWidget(bb)

        def _stamp_done():
            # The milestone the lifecycle board shows as Done.
            try:
                from utils.trip_config import set_trip_flag
                import datetime as _dt
                set_trip_flag(trip_db, "local_files_deleted",
                              _dt.datetime.now().strftime("%Y-%m-%d %H:%M"))
            except Exception as e:
                main_window.logger.warning(f"Could not record that local files were deleted: {e}")
        accepted = dlg.exec() == QDialog.DialogCode.Accepted
        if not _count():
            # Nothing (left) to delete — e.g. a trip cleaned up before the
            # milestone existed: that is done too.
            _stamp_done()
            return
        if not accepted:
            return

        keep = keep_land.isChecked()
        nf, npx, errs = run_waiting(
            main_window, "Deleting the local files that are in the master…",
            lambda: tds.execute_scan_delete(report, keep))
        for e in errs[:20]:
            main_window.logger.warning(f"delete: {e}")
        if nf:
            _stamp_done()
        extra = f"\n{len(errs)} files could not be deleted (see log)." if errs else ""
        kept_id = t.get('keep_with_species', 0)
        id_note = (f" ({kept_id} have a species — rescue via Add Pictures to Master "
                   f"before retiring the whole trip)") if kept_id else ""
        QMessageBox.information(main_window, "Delete Trip Files",
                               f"Deleted {npx} pictures ({nf} files).\n"
                               f"Kept {t['keep_pictures']} pictures not in the master{id_note} and "
                               f"{t['held_pictures']} held local renders"
                               + (f" and {n_land} landscapes" if n_land and keep_land.isChecked() else "")
                               + f".{extra}")

    delete_trip_item = MenuSpec(
        callback=_delete_trip_in_master,
        title="Delete Local Files Backed Up in Master…",
        enabled=has_merged,
        showsubdirectory=False,
    )

    # ── Delete Trip: permanently remove the trip REPOSITORY (its metadata copy),
    # reusing the vetted retire flow (engine.trip_retire_scan pre-flight + explicit
    # confirm). Operates on the ACTIVE trip. Blocker B3 refuses to retire the active
    # trip (the GUI must not be left pointing at a deleted repo); retire_trip_dialog
    # now DE-SELECTS the active trip up-front (clears the trip config + repaints the
    # overview + rebuilds the menu → the no-trip state), which satisfies B3 and lets
    # the delete proceed in place.
    def _delete_trip_repo():
        from gui.trip_retire import retire_trip_dialog
        trip_db = _config.get("trip", "tripbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not trip_db:
            QMessageBox.warning(main_window, "Delete Trip", "Select an active trip first.")
            return
        retire_trip_dialog(main_window, trip_db)

    delete_trip_repo_item = MenuSpec(
        callback=_delete_trip_repo,
        title="Delete Retired Trip…",
        enabled=delete_trip_ready,
        tooltip="Permanently delete the trip repository (its metadata copy). "
                "CurrentPictures, the master and the album are untouched.",
        showsubdirectory=False,
    )

    # ── Trip Status Console: cross-machine (virt)trip lifecycle overview ──
    # Scans this machine's trips, scores each against the master (which pictures
    # are already integrated / which would be lost), writes the per-machine shard
    # CSV, renders the local private HTML console, and optionally uploads the
    # shard to 'includes web/status/' so the other machine can be merged in later.
    def _trip_status_console():
        import webbrowser
        from pathlib import Path
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        import engine.trip_registry as tr
        import engine.trip_registry_html as trh
        import engine.trip_thumbs as tt
        from utils.config import MACHINE_NAME, get_trips_root, get_virttrips_root

        master = _config.get("master", "masterbiotadatabase", fallback="")
        if not master:
            QMessageBox.warning(main_window, "Trip Status Console",
                                "No master database is configured.")
            return
        yesno = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        want_thumbs = QMessageBox.question(
            main_window, "Trip Status Console",
            "Generate picture thumbnails for the drill-down?\n"
            "(slower — extracts RAW previews)", yesno,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
        want_upload = QMessageBox.question(
            main_window, "Trip Status Console",
            "Upload this machine's status shard to the web?", yesno,
            QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        upload_msg = ""
        try:
            rows = tr.build_registry(MACHINE_NAME, get_trips_root(),
                                     get_virttrips_root(), master)
            out_dir = os.path.join(master, "admin", "status")
            written = tr.write_registry_csv(
                rows, os.path.join(out_dir, f"trip_registry_{MACHINE_NAME}.csv"))
            console_dir = os.path.join(out_dir, "console")
            thumb_map = tt.generate_thumbs(rows, console_dir) if want_thumbs else None
            index = trh.render_console(rows, console_dir, MACHINE_NAME, thumb_map)
            if want_upload:
                web_root = _config.get("master", "masterbiotawebroot", fallback="/nature/")
                pwd = _config.get("websettings", "sftppwd", fallback="")
                remote = tr.upload_status_shard(written, web_root, pwd)
                upload_msg = ("\nShard uploaded to the web." if remote
                              else "\nShard upload FAILED (see log).")
        finally:
            QApplication.restoreOverrideCursor()
        from utils.open_path import open_in_browser
        open_in_browser(index)
        QMessageBox.information(main_window, "Trip Status Console",
                                f"Console opened in your browser:\n{index}{upload_msg}")

    trip_status_console = MenuSpec(
        callback=_trip_status_console,
        title="Trip Status Console…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # Pull every machine's shard from the web and show the integrated overview
    # (one row per trip, a column per machine). No local scan — fast.
    def _merged_status_console():
        import webbrowser
        from pathlib import Path
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        import engine.trip_registry as tr

        master = _config.get("master", "masterbiotadatabase", fallback="")
        if not master:
            QMessageBox.warning(main_window, "Merged Status",
                                "No master database is configured.")
            return
        web_root = _config.get("master", "masterbiotawebroot", fallback="/nature/")
        pwd = _config.get("websettings", "sftppwd", fallback="")
        console_dir = os.path.join(master, "admin", "status", "console")
        from gui.wait_picture import run_waiting
        merged, machines = run_waiting(
            main_window, "Fetching the trips of your other computers from the website…",
            lambda: tr.build_merged_console(master, web_root, pwd, console_dir))
        if not merged:
            QMessageBox.warning(main_window, "Merged Status",
                                "No shards found on the web (see log).")
            return
        from utils.open_path import open_in_browser
        open_in_browser(merged)
        QMessageBox.information(main_window, "Merged Status",
                               f"Merged overview for: {', '.join(machines)}\n{merged}")

    merged_status_console = MenuSpec(
        callback=_merged_status_console,
        title="Merged Status (all machines)…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # Species-counter audit (QA, report only): species.csv counts vs the actual
    # pictures — lists ghosts (with recovered last-known file names), count
    # drift and orphaned best-picks. Never modifies anything.
    def _audit_species_counters():
        import os
        from PyQt6.QtWidgets import (QApplication, QMessageBox, QDialog, QVBoxLayout,
                                     QPlainTextEdit, QPushButton)
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QFont
        import engine.species_counter_audit as sca
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(main_window, "Audit Species Counters", "No master is configured.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rep = sca.audit(master)
            text = sca.format_report(rep)
            out = os.path.join(master, "admin", "status", "species_counter_audit.txt")
            try:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "w", encoding="utf-8") as fh:
                    fh.write(text)
            except Exception:
                out = None
        finally:
            QApplication.restoreOverrideCursor()
        if not rep.get("ok"):
            QMessageBox.warning(main_window, "Audit Species Counters", rep.get("error", "Failed."))
            return
        if out:
            text += f"\n\nReport written to:\n{out}"
        dlg = QDialog(main_window)
        dlg.setWindowTitle("Audit Species Counters (dry-run, no changes)")
        dlg.resize(840, 580)
        lay = QVBoxLayout(dlg)
        view = QPlainTextEdit(text, readOnly=True)
        view.setFont(_mono_font(9))
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        lay.addWidget(view)
        btn = QPushButton("Close")
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn)
        dlg.exec()

    audit_species_item = MenuSpec(
        callback=_audit_species_counters,
        title="Audit Species Counters (dry-run)…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # The apply step the audit was written to be followed by: recount the
    # master's species counters from its pictures (deletes and trims never
    # lowered them). Shows what would change, asks, backs up, writes.
    def _recount_species_counters():
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        import engine.master_recount as mr
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(on_top(main_window), "Recount Species Counters", "No master is configured.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            p = mr.plan(master)
        finally:
            QApplication.restoreOverrideCursor()
        if not p["changes"]:
            QMessageBox.information(on_top(main_window), "Recount Species Counters",
                                    "The species counters already match the pictures.")
            return
        worst = sorted((c for c in p["changes"] if c[0] == "Level.SPECIES"
                        and c[2] == "iPictureCollectionCount"),
                       key=lambda c: -abs(int(c[3] or 0) - int(c[4] or 0)))[:5]
        examples = "\n".join(f"   {n}: {o} → {v}" for _l, n, _c, o, v in worst)
        if QMessageBox.question(
                on_top(main_window), "Recount Species Counters",
                f"{p['species']} species have counters that do not match their pictures "
                f"({len(p['changes'])} values; {p['picks']} best pictures that no longer exist).\n\n"
                f"Pictures, for example:\n{examples}\n\n"
                f"The whole collection would count {p['biota_pictures']} pictures.\n\n"
                f"Recount now? species.csv is backed up first.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        r = mr.apply(master)
        QMessageBox.information(on_top(main_window), "Recount Species Counters — done",
                                f"Recounted {r['species']} species.\nBackup: {r['backup']}")

    recount_species_item = MenuSpec(
        callback=_recount_species_counters,
        title="Recount Species Counters…",
        enabled=has_master,
        showsubdirectory=False,
    )

    def _species_no_display():
        import gui.master_no_display as nd
        nd.show(main_window, _config)

    no_display_item = MenuSpec(
        callback=_species_no_display,
        title="Species Without a Website Picture…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # APPLY step of Refresh Master Database: remove dead rows + repoint stale
    # paths + reclassify in the master admin. Re-runs the plan fresh, confirms,
    # backs up both CSVs, then writes. This is the only destructive Admin action.
    def _heal_admin():
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        import engine.admin_rebuild as admin_rebuild
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Apply","No master is configured.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            plan = admin_rebuild.plan_rebuild(master)
        finally:
            QApplication.restoreOverrideCursor()
        if not plan.get("ok"):
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Apply",plan.get("error", "Failed."))
            return
        if plan["remove"] == 0 and plan["repoint"] == 0 and plan["species_change"] == 0:
            QMessageBox.information(on_top(main_window), "Refresh Master Database — Apply", "Nothing to refresh.")
            return
        msg = (f"Apply to the master admin (data_files.csv / data_pictures.csv)?\n\n"
               f"  • REMOVE {plan['remove']} dead file rows\n"
               f"  • REPOINT {plan['repoint']} stale paths → real biota location\n"
               f"  • RECLASSIFY {plan['species_change']} pictures to their folder species\n"
               f"  • DROP phantom pictures whose files are all gone\n\n"
               f"(The {plan['add']} adds are NOT applied — mostly DxO renders + junk.)\n\n"
               f"Both CSVs are backed up first to admin/status/backup/.\n"
               f"This rewrites the master admin. Continue?")
        if QMessageBox.question(on_top(main_window), "Refresh Master Database — Apply (destructive)", msg,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        logger.info("Refreshing the master database — saving a safety backup first, then tidying up…")
        from gui.wait_picture import run_waiting
        try:
            r = run_waiting(main_window, "Tidying the master's lists. A backup is made first…",
                            lambda: admin_rebuild.execute_heal(master), "dwarf_mongoose")
        except Exception as e:
            r = {"ok": False, "error": f"{type(e).__name__}: {e} (CSV open in Excel / Dropbox lock?)"}
        if not r.get("ok"):
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Apply",r.get("error", "Failed."))
            return
        logger.info(
            f"Master database refreshed and safely backed up. Cleared "
            f"{r['removed_files']} stale entries, fixed {r['repointed']} moved pictures, "
            f"and tidied {r['pictures_dropped']} empty ones.")
        recount = _recount_after_apply(master, r)
        if r["removed_files"]:
            # A row that went may have been a picture's chosen JPG: without this the
            # next check warned about what Apply itself had left (2026-12-30).
            from db.master_health import repair_lost_jpgs
            try:
                fixed = run_waiting(main_window, "Choosing another JPG where one is gone…",
                                    lambda: repair_lost_jpgs(master), "dwarf_mongoose")
                if fixed["pictures"]:
                    recount += (f"\n\n{len(fixed['pictures'])} picture(s) had lost the JPG "
                                "they showed and now use the best one they still have.")
            except Exception as e:
                logger.warning(f"Choosing another JPG after Apply failed: {e}", exc_info=True)
                recount += ("\n\n⚠ Some pictures may still name a JPG that is gone: use "
                            "Repair… in Check the Master.")
        QMessageBox.information(
            on_top(main_window), "Refresh Master Database — Apply — done",
            f"Removed {r['removed_files']} dead file rows.\n"
            f"Repointed {r['repointed']} paths.\n"
            f"Reclassified {r.get('species_changed', 0)} pictures to their folder species.\n"
            + (f"⚠ NOT reclassified (species unknown): "
               f"{', '.join(sorted({s for _u, s in r['species_unresolved']}))}\n"
               if r.get("species_unresolved") else "") +
            f"Dropped {r['pictures_dropped']} phantom pictures "
            f"(cleaned {r['files_cleaned']} Files lists).\n\n"
            f"Backups in: {r['backup_dir']}\n\n" + recount)

    def _repair_lost_jpgs(master):
        """Check the Master ▸ Lists vs. Read-Copy ▸ Repair…: show which pictures lost
        the JPG they used and what they get instead, ask, then do it."""
        from PyQt6.QtWidgets import QMessageBox
        from db import master_health
        from db.master_db import MasterDB
        from gui.wait_picture import run_waiting
        title = "Repair lost JPGs"

        def look():
            db = MasterDB(master)
            try:
                db.ensure_fresh()
                return master_health.lost_jpgs(db, master)
            finally:
                db.close()
        try:
            found = run_waiting(main_window, "Looking for JPGs that are gone…", look,
                                "dwarf_mongoose")
            gone = [x for x in found if not x["on_disk"]]
            lines = [f"• {x['jpg']} ({x['species']})\n   → "
                     + (x["instead"] or "no other JPG: the picture shows from its RAW")
                     for x in gone[:12]]
            if len(gone) > 12:
                lines.append(f"… and {len(gone) - 12} more")
            text = (("These JPGs are no longer in the master, but a picture still uses "
                     "them. Each picture gets the best JPG it still has:\n\n"
                     + "\n".join(lines)) if gone else
                    "Species pages that still show a JPG that is gone are made up again.")
            text += "\n\nOnly the master's lists change. No picture is deleted."
            if QMessageBox.question(on_top(main_window), title, text + "\n\nRepair now?") \
                    != QMessageBox.StandardButton.Yes:
                return
            r = run_waiting(main_window, "Choosing another JPG where one is gone…",
                            lambda: master_health.repair_lost_jpgs(master), "dwarf_mongoose")
        except Exception as e:
            logger.warning(f"Repair lost JPGs failed: {e}", exc_info=True)
            QMessageBox.warning(on_top(main_window), title, str(e))
            return
        logger.info(f"Repaired {len(r['pictures'])} picture(s) whose JPG was gone, and "
                    f"{r['pages']} species page(s).")
        if r["kept"]:
            QMessageBox.information(
                on_top(main_window), title,
                "These JPGs are still in the master's folders, only missing from its "
                "lists, so nothing was changed for them. Right-click the picture in the "
                "master's Species Viewer and add its new files:\n\n"
                + "\n".join(x["jpg"] for x in r["kept"][:12]))

    def _recount_after_apply(master, r) -> str:
        """Dropping or re-filing pictures changes the species counts, so the recount
        follows in the same go instead of showing up as the next warning in Check the
        Master. It only recomputes counters from the pictures (species.csv backed up
        first); returns one sentence for the done message."""
        if not (r.get("pictures_dropped") or r.get("species_changed")
                or r.get("files_cleaned")):
            return "The species counts did not need a change."
        import engine.master_recount as mr
        try:
            p = mr.plan(master)
            if not p["changes"]:
                return "The species counts already matched."
            worst = sorted((c for c in p["changes"] if c[0] == "Level.SPECIES"
                            and c[2] == "iPictureCollectionCount"),
                           key=lambda c: -abs(int(c[3] or 0) - int(c[4] or 0)))[:3]
            mr.apply(master)
        except Exception as e:
            logger.warning(f"Recount after Apply failed: {e}", exc_info=True)
            return (f"⚠ The species counts could not be updated ({e}). "
                    f"Use Species Counters ▸ Recount… in Check the Master.")
        ex = ", ".join(f"{n} {o} → {v}" for _l, n, _c, o, v in worst)
        logger.info(f"Recounted {p['species']} species after Apply ({ex}).")
        return (f"Recounted {p['species']} species to match"
                + (f" ({ex})." if ex else "."))

    heal_admin_item = MenuSpec(
        callback=_heal_admin,
        title="Refresh Master Database — Apply…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # REVIEW step of Refresh Master Database. Non-destructive. Always shows the
    # fast summary of what a refresh would change (compares the admin against the
    # actual tree: remove / repoint / add / species). Then optionally writes the
    # full SUGGESTED data_files.csv / data_pictures.csv (for a row-by-row Excel
    # diff) plus a per-picture display_status.csv (black-image suspects) into a
    # timestamped folder under admin/status/. The master is never touched; folders
    # are kept so runs can be compared over time.
    def _refresh_review():
        import os
        from datetime import datetime
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt, QUrl
        from PyQt6.QtGui import QDesktopServices
        import engine.admin_rebuild as admin_rebuild
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Review", "No master is configured.")
            return
        out = os.path.join(master, "admin", "status",
                           "review_" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        # Fast pass: plan only (one tree scan, small diff reports).
        logger.info("Reviewing the master database — comparing it with the pictures on disk…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            plan = admin_rebuild.plan_rebuild(master, out_dir=out)
        except Exception as e:
            plan = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            QApplication.restoreOverrideCursor()
        if not plan.get("ok"):
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Review", plan.get("error", "Failed."))
            return
        logger.info(
            f"Review done — nothing has been changed. A refresh would clear "
            f"{plan['remove']} entries for pictures no longer on disk and fix "
            f"{plan['repoint']} that have moved.")
        bd = plan.get("add_breakdown", {})
        add_detail = (" (" + ", ".join(f"{v} {k}" for k, v in sorted(bd.items())) + ")") if bd else ""
        summary = (f"A refresh would change the master database:\n\n"
                   f"  • REMOVE {plan['remove']} dead file rows (file nowhere)\n"
                   f"  • REPOINT {plan['repoint']} stale paths (file moved)\n"
                   f"  • RECLASSIFY {plan['species_change']} pictures (folder ≠ admin)\n"
                   f"  • ADD {plan['add']} files not in the admin{add_detail} — not applied\n\n"
                   f"Nothing has changed. Diff reports written to:\n{os.path.join(out, 'rebuild_*.csv')}\n\n"
                   f"Also write the full SUGGESTED data_files.csv / data_pictures.csv for an\n"
                   f"Excel comparison, plus the black-image scan? (slower, a few minutes)")
        if QMessageBox.question(on_top(main_window), "Refresh Master Database — Review", summary,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        # Heavy pass: suggested CSVs + display-status scan.
        from gui.wait_picture import run_waiting

        def _heavy():
            heal = admin_rebuild.execute_heal(master, out_dir=out, report_dir=out)
            disp = (admin_rebuild.scan_display_status(
                        master, out_csv=os.path.join(out, "display_status.csv"))
                    if heal.get("ok") else {})
            return heal, disp
        try:
            heal, disp = run_waiting(
                main_window, "Writing the suggested lists and checking every picture. "
                             "The master itself is not changed…", _heavy, "dwarf_mongoose")
        except Exception as e:
            heal = {"ok": False, "error": f"{type(e).__name__}: {e} (CSV open in Excel / Dropbox lock?)"}
            disp = {}
        if not heal.get("ok"):
            QMessageBox.warning(on_top(main_window), "Refresh Master Database — Review", heal.get("error", "Failed."))
            return
        bs = disp.get("by_status", {}) if disp.get("ok") else {}
        logger.info(f"Saved a suggested copy you can open in Excel to compare: {out}")
        if disp.get("ok"):
            logger.info(f"Picture check: {bs.get('black', 0)} still show no image "
                        f"(these disappear once you Apply).")
        active = os.path.join(master, "metadata", "active")
        msg = (f"Wrote the SUGGESTED CSVs (master untouched):\n{out}\n\n"
               f"  data_files.csv   : {heal['kept_files']} rows "
               f"(−{heal['removed_files']} dead, {heal['repointed']} repointed)\n"
               f"  data_pictures.csv: −{heal['pictures_dropped']} phantom pictures\n\n"
               f"Black-image scan (display_status.csv):\n"
               f"  black {bs.get('black', 0)} · shows-via-RAW {bs.get('no_bestjpg', 0)} · "
               f"has-JPG {bs.get('jpg_ok', 0)}\n\n"
               f"Compare in Excel against the live CSVs in:\n{active}\n\n"
               f"Open the folder now?")
        if QMessageBox.question(on_top(main_window), "Refresh Master Database — Review", msg,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out))

    refresh_review_item = MenuSpec(
        callback=_refresh_review,
        title="Refresh Master Database — Review…",
        enabled=has_master,
        showsubdirectory=False,
    )

    # Move orphan sidecars (XMP/DOP whose image was deleted) to a recoverable
    # trash; their now-dangling admin rows are swept by the next Apply run.
    def _clean_orphan_sidecars():
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        import engine.admin_rebuild as admin_rebuild
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(on_top(main_window), "Clean Orphan Sidecars", "No master is configured.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            info = admin_rebuild.find_orphan_sidecars(master)
        finally:
            QApplication.restoreOverrideCursor()
        n = info.get("orphan_files", 0)
        if n == 0:
            QMessageBox.information(on_top(main_window), "Clean Orphan Sidecars", "No orphan sidecars found.")
            return
        by = info.get("by_ext", {})
        detail = ", ".join(f"{v} .{k}" for k, v in sorted(by.items()))
        if QMessageBox.question(
                on_top(main_window), "Clean Orphan Sidecars",
                f"Move {n} orphan sidecar(s) ({detail}) to a recoverable trash "
                f"folder?\n\nThese have no image left in their picture group.\n"
                f"Run Refresh Master Database — Apply afterward to clear their admin rows.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            r = admin_rebuild.clean_orphan_sidecars(master)
        except Exception as e:
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            QApplication.restoreOverrideCursor()
        if not r.get("ok"):
            QMessageBox.warning(on_top(main_window), "Clean Orphan Sidecars", r.get("error", "Failed."))
            return
        QMessageBox.information(
            on_top(main_window), "Clean Orphan Sidecars — done",
            f"Moved {r['moved']} orphan sidecar(s) to:\n{r['trash']}\n\n"
            f"Their rows are still in the master's list. The next window clears "
            f"them — it shows what it would remove and asks first.")
        # Step two in the same go: without it the rows of the files just moved show
        # up as "files that are gone" in Check the Master (seen 2026-11-21).
        heal_admin_item.callback()

    clean_orphans_item = MenuSpec(
        callback=_clean_orphan_sidecars,
        title="Clean Orphan Sidecars (move to trash)…",
        enabled=has_master,
        showsubdirectory=False,
    )

    def _add_place_names():
        from gui.master_geocode import open_master_geocode
        open_master_geocode(main_window)

    # By design, not a repair (backlog 1.9): a position needs a place name, and
    # without internet (a trip) that waits until later. Also opened straight
    # after a master geotag. Review-first (nothing is written until the table
    # is confirmed) and it only touches pictures that have NO place name at all.
    add_place_names_item = MenuSpec(
        callback=_add_place_names,
        title="Add Missing Location Names…",
        enabled=has_master,
        tooltip="Look up the place for master pictures that have GPS but no "
                "location, city or country — they show as bare coordinates on "
                "the species map",
        showsubdirectory=False,
    )

    # Fill each picture's coordinate from its camera files. The master pipeline does
    # not always copy the camera's fix up from the file EXIF to the picture row, so the
    # picture can read empty while the RAW/JPG holds a coordinate — and everything that
    # reads the PICTURE row (the species distribution map, the album No-GPS counts) then
    # goes blind to it. Additive only (never changes/removes an existing coordinate).
    def _consolidate_gps():
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from PyQt6.QtCore import Qt
        from db.master_db import MasterDB
        master = _config.get("master", "masterbiotadatabase", fallback="").replace('"', "").replace("'", "")
        if not master:
            QMessageBox.warning(on_top(main_window), "Fill Picture GPS from Files", "No master is configured.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            db = MasterDB(master)
            db.ensure_fresh()
            report = db.consolidate_picture_gps(apply=False)
        finally:
            QApplication.restoreOverrideCursor()
        n = report["candidates"]
        if n == 0:
            QMessageBox.information(on_top(main_window), "Fill Picture GPS from Files",
                "Every picture already carries its own coordinate — nothing to fill.")
            return
        msg = (f"{n} master picture(s) have a camera coordinate in their files but an "
               f"empty coordinate on the picture itself.\n\n"
               f"The species distribution map and the album No-GPS counts read the "
               f"picture's coordinate, so those pictures are invisible to them until "
               f"this is filled.\n\n"
               f"Copy the camera coordinate up into the picture rows now?\n"
               f"(Additive only — it never changes or removes an existing coordinate.)")
        if QMessageBox.question(on_top(main_window), "Fill Picture GPS from Files", msg,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        logger.info(f"Filling {n} picture coordinate(s) from their camera files…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        r = None
        try:
            r = db.consolidate_picture_gps(apply=True)
        except Exception as e:
            QMessageBox.warning(on_top(main_window), "Fill Picture GPS from Files", f"{type(e).__name__}: {e}")
        finally:
            QApplication.restoreOverrideCursor()
        if r:
            logger.info(f"Filled {r['applied']} picture coordinate(s) from the camera files.")
            QMessageBox.information(on_top(main_window), "Fill Picture GPS from Files",
                f"Filled {r['applied']} picture coordinate(s). They now appear on the "
                f"species distribution map and count as having GPS.")

    consolidate_gps_item = MenuSpec(
        callback=_consolidate_gps,
        title="Fill Picture GPS from Files…",
        enabled=has_master,
        showsubdirectory=False,
    )

    def _tracklog_geotag():
        from gui.tracklog_geotag_dialog import open_tracklog_geotag
        open_tracklog_geotag(main_window)

    # By design, not a repair (backlog 1.9): GPS/altitude from an EXTERNAL
    # tracklog file (GPX / OM-1 log) — the only way to cover a day the
    # camera's own GPS was never enabled, and the only source for altitude
    # (the camera never records it). Review-first; afterwards the location
    # names are looked up (tracklog_geotag_dialog._then_location_names).
    tracklog_geotag_item = MenuSpec(
        callback=_tracklog_geotag,
        title="Geotag from Tracklog (GPX/GPS log)…",
        enabled=has_master,
        tooltip="Fill missing GPS (a day the camera's GPS wasn't enabled) and/or "
                "altitude (which the camera never records) by matching pictures "
                "to a GPX/GPS tracklog by time",
        showsubdirectory=False,
    )

    # By design vs. repair (docs/plans/maintenance_regroup_plan.md, backlog 1.9):
    # tools needed by design sit in the normal menus; every REPAIR lives only in
    # Check the Master…, which reports first and opens these same tools as its
    # fixes. Apply is the only destructive one. The consoles live under
    # File ▸ Developer Tools, shown only when "Enable debug functionality" is on
    # (Global Settings; read at build time, so toggling needs a restart).
    def _check_master():
        from gui.check_master import CheckMasterWindow
        master = _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
        if not master:
            QMessageBox.warning(main_window, "Check the Master", "No master is configured.")
            return
        CheckMasterWindow(main_window, master, {
            "refresh_review": refresh_review_item.callback,
            "refresh_apply": heal_admin_item.callback,
            "recount": recount_species_item.callback,
            "audit": audit_species_item.callback,
            "fill_gps": consolidate_gps_item.callback,
            "orphans": clean_orphans_item.callback,
            "lost_jpgs": lambda: _repair_lost_jpgs(master),
            "placed_gps": lambda: __import__(
                "gui.place_sync", fromlist=["open_place_sync"]).open_place_sync(on_top(main_window)),
        }).exec()

    check_master_item = MenuSpec(
        callback=_check_master,
        title="Check the Master…",
        enabled=has_master,
        tooltip="The repairs, in one window: every check as a report first, "
                "then a fix for what it found",
        showsubdirectory=False,
    )
    developer_tools_menu = {
        "Trip Status Console…": trip_status_console,
        "Merged Status (all machines)…": merged_status_console,
        f"{MenuSpec.separator()}_dev_1": None,
        # The individual pipeline steps from before Read & Summarize and Publish
        # Day merged them; kept for a read-only CSV refresh and the freeze-only
        # edge case. Not day-to-day work, so not in the Trips menu.
        "Legacy Steps": {
            "Read Directory": read_dir,
            "Write Summary": write_summary,
            f"{MenuSpec.separator()}_adv1": None,
            "Freeze Data": freeze_data,
            "Write Website Commit": commit_website,
        },
    }

    return {
        "File": {
            "Settings": {
                # One window, a tab per subject — the seven items here looked
                # alike and he often opened the wrong one (2026-10-21).
                "Settings…": MenuSpec(
                    callback=lambda: SettingsWindow(main_window).exec(),
                    shortcut="Ctrl+G",
                    tooltip="Global, Look & Feel, Species, Database, Decode quality, "
                            "Location, Lightroom & PhotoLab, AI models — one tab each",
                ),
                f"{MenuSpec.separator()}_settings_caches": None,
                "Manage Caches…": manage_caches,
                "AI Models…": MenuSpec(
                    callback=lambda: __import__(
                        "gui.ai_models_dialog", fromlist=["show"]).show(main_window),
                    tooltip="The AI models tab of Settings: download the optional "
                            "models for culling advice and species suggestions",
                ),
            },
            **({"Developer Tools": developer_tools_menu} if debug_enabled() else {}),
            # On the Mac Quit moves to the SpeciesViewer menu (gui/menu.py
            # role_for), so no divider is left at the bottom of File there.
            **({} if sys.platform == "darwin"
               else {f"{MenuSpec.separator()}_file": None}),
            "Quit": MenuSpec(
                callback=getattr(main_window, "quit_app", main_window.close),
                shortcut="Ctrl+Q",            # ⌘Q on the Mac (Qt maps it)
                quit_item=True,
            ),
        },
        # Every way of BROWSING a collection, in one place — the same two views
        # (taxonomy tree, flat all-species index) over each of the three scopes.
        # They used to be buried one per owning menu (Trips / Albums / Master),
        # which hid them behind the pipeline actions they sit beside.
        "Browser": {
            "Trip Browser…": MenuSpec(
                callback=lambda: main_window.open_trip_biota_browser(),
                title="Trip Browser",
                enabled=lambda: bool(_cfg("trip", "tripbiotadatabase")
                                     or _cfg("repository", "biotadatabase")),
                tooltip="Browse this trip by taxonomy (Kingdom → Species), read-only; "
                        "drill to a species to see its pictures",
                showsubdirectory=False),
            "Trip All Species…": MenuSpec(
                callback=lambda: main_window.open_trip_biota_browser(start_mode="allspecies"),
                title="All Species in the Trip",
                enabled=lambda: bool(_cfg("trip", "tripbiotadatabase")
                                     or _cfg("repository", "biotadatabase")),
                tooltip="Flat, searchable index of every species in this trip; "
                        "click one to see its pictures",
                showsubdirectory=False),
            # The map is a viewer like the others (backlog 1.21): every picture
            # of the trip, the travel path, and the pictures without GPS to place.
            "Trip Map…": MenuSpec(
                callback=lambda: main_window.open_trip_map(),
                title="Trip Map",
                enabled=lambda: bool(_cfg("trip", "tripbiotadatabase")),
                tooltip="Every picture of this trip on a map, with the travel path; "
                        "place the pictures without GPS",
                showsubdirectory=False),
            f"{MenuSpec.separator()}_browse_album": None,
            "Album Browser…": MenuSpec(
                callback=lambda: main_window.open_album_biota_browser(),
                title="Album Browser",
                enabled=has_active_album,
                tooltip="Browse this album by taxonomy (Kingdom → Species), read-only; "
                        "a live date-range window on the master",
                showsubdirectory=False),
            "Album All Species…": MenuSpec(
                callback=lambda: main_window.open_album_biota_browser(start_mode="allspecies"),
                title="All Species in the Album",
                enabled=has_active_album,
                tooltip="Flat, searchable index of every species in this album; "
                        "click one to see its pictures",
                showsubdirectory=False),
            "Album Map…": MenuSpec(
                callback=lambda: main_window.open_virttrip_map(),
                title="Album Map",
                enabled=has_active_album,
                tooltip="Every picture of this album on a map, with the travel path; "
                        "place the pictures without GPS",
                showsubdirectory=False),
            f"{MenuSpec.separator()}_browse_master": None,
            "Master Browser…": MenuSpec(
                callback=lambda: main_window.open_biota_browser(),
                title="Master Browser",
                enabled=has_master,
                tooltip="Browse the master by taxonomy (Kingdom → Species); "
                        "drill to a species to see its pictures",
                showsubdirectory=False),
            "Master All Species…": MenuSpec(
                callback=lambda: main_window.open_biota_browser(start_mode="allspecies"),
                title="All Species in the Master",
                enabled=has_master,
                tooltip="Flat, searchable index of every master species; "
                        "click one to see its pictures",
                showsubdirectory=False),
            "Species Map…": MenuSpec(
                callback=lambda: main_window.open_species_map(),
                title="Species Map",
                enabled=has_master,
                tooltip="Distribution map — pick 1–4 species and see their GPS points",
                showsubdirectory=False),
        },
        "Days": {
            "Register existing day…": MenuSpec(
                callback=lambda: days_process.register_existing_day(main_window),
                title="Register Existing Day…", showsubdirectory=False),
            "Copy day from card…": MenuSpec(
                callback=lambda: days_process.copy_day_from_card(main_window),
                title="Copy Day from Card…", showsubdirectory=False),
            f"{MenuSpec.separator()}_days0": None,
            "Review & rate pictures…": MenuSpec(
                callback=lambda: days_process.review_day(main_window),
                title="Review & Rate Pictures…", enabled=has_active_day, showsubdirectory=False),
            "Add to Master": MenuSpec(
                callback=lambda: days_process.add_day_to_master(main_window),
                title="Add to Master…", enabled=has_active_day, showsubdirectory=False),
            "Trash (deleted pictures)…": MenuSpec(
                callback=lambda: days_process.show_day_trash(main_window),
                title="Trash (deleted pictures)…", enabled=has_active_day,
                showsubdirectory=False,
                tooltip="Pictures deleted in this day: restore some, or empty its trash"),
            f"{MenuSpec.separator()}_days1": None,
            "Remove from list": MenuSpec(
                callback=lambda: days_process.remove_day_from_list(main_window),
                title="Remove from List", enabled=has_active_day, showsubdirectory=False),
        },
        "Trips": {
            "Select or Update Trip…": trip_select,
            "Create Trip": trip_create,
            # Carrying a trip between machines is the other way to get one here:
            # prepare it on the big machine, import it on the laptop, export it
            # back when you come home.
            "Export Trip…": export_trip,
            "Import Trip…": import_trip,
            f"{MenuSpec.separator()}_setup0": None,
            "Read SD-card or Folder…": read_sdcard,
            "Empty a Card": empty_card,
            f"{MenuSpec.separator()}_setup": None,
            "Sync Sidecars": sync_sidecars,
            f"{MenuSpec.separator()}_pipeline": None,
            # The trip's whole publishing cycle. 1–3 run per day; 4–5 act on the
            # WHOLE trip and are re-run each publishing pass (make the blogs
            # clickable, (re)list the trip on the site) — this is how a trip is
            # worked on the laptop. Publish Day merges Freeze + Write Commit and
            # builds the website (Build Website retired; the individual Freeze /
            # Write Website Commit steps live under Advanced ▸ Legacy below).
            "Read & Summarize": read_summarize,
            "Write Blog": write_blog,
            "Publish Day": publish_day,
            "Make the Blogs Clickable": redo_trip_blogs,      # 4.
            "Manage Trip Publication…": manage_trips,          # 5.
            # Unlocks the published days to change and publish them again — a
            # normal step of the cycle, as the panel's button shows (1.13).
            "Reset Trip": empty_trip_data,
            "Manage Blogs": manage_blogs,                      # shows "Delete a Blog…"
            f"{MenuSpec.separator()}_2": None,
            # Review & edit this trip
            "Rating Editor": rating_editor,                    # shows "Trip Species Viewer"
            # Browsing this trip by taxonomy lives in the Browser menu.
            "Edit Species List": edit_trip_species,            # same list as under Master
            "Other Species Names…": species_names_item,
            "Publish Species Names": merge_trip_species,       # also under To Master
            "Count Species": count_species,
            "Trash (deleted pictures)…": trip_trash,
            f"{MenuSpec.separator()}_advanced": None,
            # For a trip that never became a real one; the normal end of a
            # trip is To Master ▸ Retire (docs/plans/force_delete_plan.md).
            # Trips ▸ Advanced is gone (backlog 1.9): Recreate Trip removed,
            # the Legacy steps moved to File ▸ Developer Tools.
            "Delete Trip Completely…": MenuSpec(
                callback=_delete_trip_completely,
                title="Delete Trip Completely…",
            ),
        },
        # The whole "into the master" phase (architecture lifecycle steps 4 & 7):
        # the real master merge, then winding the trip down once it lives in the
        # master + an album.
        "To Master": {
            "Trip to Master Dashboard…": trip_master_dashboard,
            f"{MenuSpec.separator()}_tm_dash": None,
            "Publish Species Names": merge_trip_species,
            "Merge Pictures into Master": add_trip_pictures,
            f"{MenuSpec.separator()}_tm_retire": None,
            "Retire Trip to Album": retire_trip_item,
            "Delete Local Files Backed Up in Master…": delete_trip_item,
            f"{MenuSpec.separator()}_tm_del": None,
            "Delete Trip…": delete_trip_repo_item,
        },
        # The master as a collection: edit the shared name list, add pictures
        # directly, view it, and keep it healthy. The trip→master merge lives in
        # the To Master menu; Publish Species Names is shared with it.
        "Master": {
            # Which master is open, and switching to another (restart).
            "Masters": masters_menu(main_window),
            f"{MenuSpec.separator()}_master_switch": None,
            "Edit Species List": edit_master_species,
            "Other Species Names…": species_names_item,
            f"{MenuSpec.separator()}_master_0": None,
            "Add Pictures to Master…": add_pictures_to_master_item,
            f"{MenuSpec.separator()}_master_1": None,
            "Species Viewer…": MenuSpec(
                callback=lambda: main_window.open_master_species_viewer(),
                title="Species Viewer",
                enabled=has_master,
                showsubdirectory=False),
            # Browsing the master by taxonomy / as a flat species index, and the
            # Species Map, live in the Browser menu.
            "Species Without a Website Picture…": no_display_item,
            # One species becomes two or more (a split), decided by place — the
            # procedure of docs/plans/species_split_procedure.md, step by step.
            "Split a Species…": MenuSpec(
                callback=lambda: _open_species_split(),
                title="Split a Species…",
                enabled=has_master,
                tooltip="Move the pictures of a species that was split to the new "
                        "species, by country — files, names and keywords — as one "
                        "action you can undo",
                showsubdirectory=False),
            # A species move (card menu ▸ Move to another species) is reversible
            # here, newest first. Grey when there is nothing to undo.
            "Undo Last Species Move…": MenuSpec(
                callback=lambda: __import__(
                    "gui.master_move_undo", fromlist=["undo_last_move"]
                ).undo_last_move(main_window),
                title="Undo Last Species Move…",
                enabled=lambda: __import__(
                    "gui.master_move_undo", fromlist=["has_move_to_undo"]
                ).has_move_to_undo(),
                tooltip="Put the picture you last moved to another species back "
                        "where it was",
                showsubdirectory=False),
            f"{MenuSpec.separator()}_master_places": None,
            # By design, not repairs (backlog 1.9): outside GPS, place names,
            # and the site's list of all trips and albums.
            "Geotag from Tracklog (GPX/GPS log)…": tracklog_geotag_item,
            "Add Missing Place Names…": add_place_names_item,   # "…Location Names…"
            "Manage Site Publication…": manage_site_publication,  # "Trip & Album"
            f"{MenuSpec.separator()}_master_maint": None,
            # The AI… suggestion for every species at once: mark Purple, delete
            # Purple (to the master trash), undo the marking.
            "Clean Up the Master…": MenuSpec(
                callback=lambda: _open_master_cleanup(),
                title="Clean Up the Master…",
                enabled=has_master,
                tooltip="Mark the near-identical pictures Purple in every species, "
                        "then move them to the master trash",
                showsubdirectory=False),
            # A master delete only moves files to <master>/.trash (restorable);
            # this is the step that makes it final. Grey when there is nothing.
            # Restore or empty, in one window — the mirror of Trips ▸ Trash
            # (backlog 1.3; the two buttons used to sit in Settings ▸ Database).
            "Empty Master Trash…": MenuSpec(
                callback=lambda: _open_master_trash(),
                title="Master Trash…",
                enabled=lambda: __import__(
                    "gui.master_trash", fromlist=["master_trash_has_content"]
                ).master_trash_has_content(),
                tooltip="The master pictures you deleted: put some back, or "
                        "delete them for good",
                showsubdirectory=False),
            # Backlog 4.4: the Wikipedia block on every species page — fetched
            # once into the master, read by every website build.
            "Get Wikipedia Texts…": wikipedia_item,
            # One window for every site: the master and/or all albums.
            "Rebuild Websites…": MenuSpec(
                callback=lambda: _rebuild_all_websites(),
                title="Rebuild Websites…",
                enabled=has_master,
                tooltip="Re-render and re-upload the master site and/or every "
                        "album, so a fix to a page template or the rendering "
                        "code reaches them all",
                showsubdirectory=False),
            f"{MenuSpec.separator()}_master_repair": None,
            # Every repair, report first (backlog 1.9).
            "Check the Master…": check_master_item,
        },
        "Albums": {
            "Find Trips in the Master…": find_trips,
            "Select or Update Album…": virttrip_select,
            "Create Album": virttrip_create,
            # Browsing this album by taxonomy lives in the Browser menu.
            f"{MenuSpec.separator()}_vt2": None,
            "Write Album Blogs": MenuSpec(
                callback=lambda: VirttripWriteBlogDialog(main_window).exec(),
                title="Write Album Blogs",
                enabled=has_active_album,
            ),
            "Make the Blogs Clickable": MenuSpec(
                callback=lambda: VirttripRedoBlogDialog(main_window).exec(),
                title="Make the Blogs Clickable",
                enabled=has_active_album,
                tooltip="Add species links & navigation",
            ),
            "Build Album Website": MenuSpec(
                callback=lambda: VirttripBuildWebsiteDialog(main_window).exec(),
                title="Build Album Website",
                enabled=has_active_album,
            ),
            "Manage Album Publication…": MenuSpec(
                callback=lambda: _manage_album_publication(),
                title="Manage Album Publication…",
                enabled=has_active_album,
                tooltip="List this album on the site's trip index, or remove it from there",
            ),
            f"{MenuSpec.separator()}_vt3": None,
            "Count Species": MenuSpec(
                callback=lambda: _show_album_count_species(),
                title="Species per Day…",
                enabled=has_active_album,
                tooltip="One row per species, one column per day; flags species "
                        "with no JPG",
                showsubdirectory=False,
            ),
            "Album Species Viewer": MenuSpec(
                callback=lambda: main_window.open_virttrip_rating_editor(),
                title="Album Species Viewer",
                enabled=has_active_album,
                showsubdirectory=False,
            ),
            f"{MenuSpec.separator()}_vt5": None,
            "Export Album": export_virttrip,
            "Import Album": import_virttrip,
            f"{MenuSpec.separator()}_vt6": None,
            "Delete Album…": MenuSpec(
                callback=lambda: _delete_album(),
                title="Delete Album…",
                # Lists every album, so it does not need one to be open.
                tooltip="Delete an album — its folder, trip-list row and pages "
                        "(the master and your pictures are untouched)",
            ),
        },
        "Utilities": {
             # Emptying a card is not a trip action — the trip is exactly what is
             # not decided yet. These two live here, away from the trip pipeline:
             # read cards in, cull, then file each day under a trip.
             "Read card into unfiled…": read_sdcard_unfiled,
             "Unfiled pictures…": unfiled_inbox,
             f"{MenuSpec.separator()}_util_unfiled": None,
        #     "BirdingBreaks": None, # PROCESS BIRDING BREAK FILES
             "AviBase": convert_avibase,
             "PhotoMechanic": photo_mechanic,
             "Small Master Database": small_master,
             "Install Small Master": install_small_master,
        },
        "Help": {
            # The whole manual as one page in the browser; shipped with the
            # program, so it works offline.
            "Reference Manual": MenuSpec(
                callback=lambda *_: _open_reference_manual(),
                shortcut="F1",
                tooltip="The SpeciesViewer manual, in your web browser — works offline",
            ),
            "Getting Started": MenuSpec(
                callback=lambda *_: _open_getting_started(),
                tooltip="Why SpeciesViewer works the way it does, and a walk through the demo set, in your web browser — works offline",
            ),
            # The website's front page — the local server or the real site,
            # whichever this master publishes to.
            "Open the Website": MenuSpec(
                callback=lambda *_: __import__(
                    "gui.open_website", fromlist=["open_website"]
                ).open_website(main_window),
                tooltip="Your website's list of trips and albums, in your web browser",
            ),
            f"{MenuSpec.separator()}_help0": None,
            "Setup Checklist…": MenuSpec(
                callback=lambda *_: __import__(
                    "gui.setup_checklist", fromlist=["show_checklist"]
                ).show_checklist(main_window),
                tooltip="What is set up, what is missing, and what is optional",
            ),
            "Connection status…": MenuSpec(
                title="Connection Status…",
                callback=lambda: __import__(
                    "gui.connection_status", fromlist=["ConnectionStatusDialog"]
                ).ConnectionStatusDialog(main_window).exec(),
            ),
            "About": MenuSpec(
                callback=lambda: AboutDialog(main_window).exec(),
            ),
        }
    }        
    