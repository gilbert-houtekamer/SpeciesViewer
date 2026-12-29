"""F1 in any window — the reference manual, opened at that window's part.

ONE JOB: when F1 is pressed in a window (a dialog, a viewer, a settings page),
open the reference manual in the browser at the section that describes that
window. The main window keeps its own Help ▸ Reference Manual (F1), which opens
the manual at the top.

How the section is found, nearest widget first (the one with the focus, then
its parents, then the window that opened it):

  1. a `help_section` attribute or method on the widget — an anchor, a class
     name from SECTIONS, or a title;
  2. the widget's own class name in SECTIONS;
  3. for a window: its title, matched against the manual's headings
     ("Export Trip" → "Export Trip"; "…", "1. " and "— Ctrl+D" are ignored);
  4. a base class name in SECTIONS.

Nothing found → the manual's first page.

On a Mac the manual tab already open in Safari or Chrome is reused and brought
to the front (AppleScript); otherwise, and elsewhere, a new browser tab.

INVARIANT: read-only towards the user's data. It reads the built manual page
(for its anchors) and starts or steers a browser; the only file it writes is
its own manual copy in app-data (not on Windows). The anchors come from the page
itself, so the shipped program and a source checkout behave the same.
"""

import html
import json
import logging
import re
import subprocess
import sys
import threading

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

logger = logging.getLogger("speciesviewer")

# Window class → manual anchor ("<chapter>--<heading slug>", as the manual build
# makes them). tests/test_help_f1.py checks every anchor exists and every class
# is still there, so a renamed heading or class shows up as a failing test.
SECTIONS = {
    # 1. File
    "SettingsWindow": "01-file--settings-ctrlg",
    "GlobalSettingsDialog": "01-file--global",
    "LookFeelDialog": "01-file--look-feel",
    "DatabaseSettingsDialog": "01-file--database",
    "RawProcessingDialog": "01-file--decode-quality",
    "LocationSettingsDialog": "01-file--location",
    "CardSettingsDialog": "01-file--cards",
    "AuthorRightsDialog": "01-file--author-rights",
    "PhotoLabLocationDialog": "01-file--lightroom-photolab",
    "PhotoLabDenoiseDialog": "01-file--lightroom-photolab",
    "SidecarSettingsDialog": "01-file--lightroom-photolab",
    "ManageCachesDialog": "01-file--manage-caches",
    "AiModelsDialog": "01-file--ai-models",
    "AiCountriesDialog": "01-file--ai-species-lists",
    "GroupsDialog": "01-file--ai-species-lists",
    "AddCountryDialog": "01-file--ai-species-lists",
    "SetupChecklistDialog": "01-file--start-here-the-setup-checklist",
    "WelcomeDialog": "01-file--start-here-the-setup-checklist",
    # 4. Trips
    "ExportTripDialog": "04-trips--export-trip",
    "TripExportWindow": "04-trips--export-trip",
    "ImportTripDialog": "04-trips--import-trip",
    "TripImportWindow": "04-trips--import-trip",
    "KeepersDialog": "04-trips--copy-the-keepers",
    "EmptyCardDialog": "04-trips--empty-a-card",
    "ReadSummarizeDialog": "04-trips--1-read-summarize-ctrld",
    "ReadDirDialog": "04-trips--1-read-summarize-ctrld",
    "WritePicturesDialog": "04-trips--1-read-summarize-ctrld",
    "CreateBlogDialog": "04-trips--2-write-blog",
    "TripBlogEditorDialog": "04-trips--2-write-blog",
    "_LinkDialog": "04-trips--2-write-blog",
    "PublishDayDialog": "04-trips--3-publish-day",
    "TripPublishDialog": "04-trips--5-manage-trip-publication",
    "SpeciesCollectionDialog": "04-trips--edit-species-list",
    "TripTrashDialog": "04-trips--trash-deleted-pictures",
    "BlogAdminDialog": "04-trips--delete-a-blog",
    "DeleteTripDialog": "04-trips--delete-trip-completely",
    # 5. To Master
    "TripLifecycleBoard": "05-to-master--trip-to-master-dashboard",
    "RetireTripDialog": "05-to-master--retire-trip-to-album",
    "MergeTripDialog": "05-to-master--publish-species-names",   # also under Trips
    # 6. Master
    "NewMasterDialog": "06-master--masters",
    "RepoSettingsDialog": "06-master--repository-settings",
    "SpeciesSplitWindow": "06-master--split-a-species",
    "WikipediaDialog": "06-master--get-wikipedia-texts",
    "SpeciesNamesDialog": "06-master--other-species-names",
    "AddToMasterDialog": "06-master--add-pictures-to-master",
    "MicroTripReviewDialog": "06-master--add-pictures-to-master",
    "TracklogGeotagDialog": "06-master--geotag-from-tracklog-gpxgps-log",
    "MasterGeocodeDialog": "06-master--add-missing-location-names",
    "SitePublicationDialog": "06-master--manage-trip-album-publication",
    "MasterCleanupWindow": "06-master--clean-up-the-master",
    "RestoreTrashDialog": "06-master--master-trash",
    "RebuildAllWebsitesDialog": "06-master--rebuild-websites",
    "CheckMasterWindow": "06-master--check-the-master",
    # 7. Albums
    "TripFinderDialog": "07-albums--find-trips-in-the-master",
    "VirttripWriteBlogDialog": "07-albums--write-album-blogs",
    "VirtTripBlogEditorDialog": "07-albums--write-album-blogs",
    "VirttripRedoBlogDialog": "07-albums--make-the-blogs-clickable",
    "VirttripBuildWebsiteDialog": "07-albums--build-album-website",
    "AlbumPublishDialog": "07-albums--manage-album-publication",
    "ExportVirtualTripDialog": "07-albums--export-album",
    "ImportVirtualTripDialog": "07-albums--import-album",
    "DeleteAlbumDialog": "07-albums--delete-album",
    # 8. Utilities
    "_PickTripDialog": "08-utilities--unfiled-pictures",
    "ColumnMappingDialog": "08-utilities--bird-checklist-excel",
    "PasteListDialog": "08-utilities--bird-checklist-excel",
    "SmallMasterDialog": "08-utilities--create-small-master",
    "InstallSmallMasterDialog": "08-utilities--install-small-master",
    # 9. Help
    "ConnectionStatusDialog": "09-help--connection-status",
    "AboutDialog": "09-help--about",
    "CreditsDialog": "09-help--about",
    # 10. The viewers
    "BiotaBrowserDialog": "10-viewers--the-biota-browser",
    "RatingEditorDialog": "10-viewers--the-species-viewers",
    "DeletePreviewDialog": "10-viewers--acting-on-what-you-see",
    "SuggestDialog": "10-viewers--acting-on-what-you-see",
    "CullingSpeciesDialog": "10-viewers--naming-a-picture",
    "LocalNameDialog": "10-viewers--naming-a-picture",
    "QualifierDialog": "10-viewers--naming-a-picture",
    "PartNamesDialog": "10-viewers--ai-name-a-part",
    "SpeciesInfoDialog": "10-viewers--naming-a-picture",
    "ImagePreviewDialog": "10-viewers--the-culling-grid",
    "PictureFilesDialog": "10-viewers--the-files-of-one-picture",
    "_Compare": "10-viewers--the-files-of-one-picture",
    "DayAiDialog": "10-viewers--the-rest-of-the-bar",
    "DayCountryDialog": "10-viewers--the-rest-of-the-bar",
    "QuickViewer": "10-viewers--the-rest-of-the-bar",
    "GpsFromLocationDialog": "10-viewers--fixing-where-and-when-a-picture-was-taken",
    "SetDateDialog": "10-viewers--fixing-where-and-when-a-picture-was-taken",
    "LargeImageView": "10-viewers--the-editor",
    "MapView": "10-viewers--the-map",
    "TripMapView": "10-viewers--the-map",
    "PlaceSearchDialog": "10-viewers--the-map",
}

# Window titles that name no heading but do have a part.
TITLES = {
    "copy your pictures into the trip": "04-trips--read-card-or-folder",
}

# Headings never matched by a window title: the appendices' "File", "Trips" …
# are table rows of the greyed-out appendix, not the windows.
_NO_TITLE_MATCH = ("readme", "appendix", "howto")

_HEADING = re.compile(
    r'<h([1-3]) id="([^"]+)"><a class="anchor"[^>]*>#</a>(.*?)</h\1>', re.S)


def normalise(title: str) -> str:
    """'1. Read &amp; Summarize — <code>Ctrl+D</code>' → 'read & summarize'."""
    t = html.unescape(re.sub(r"<[^>]+>", "", title or ""))
    t = t.replace("&&", "&").replace("&", " & ")
    t = t.split(" — ")[0].split(" ▸")[0]
    t = re.sub(r"^\s*\d+\.\s+", "", t)
    t = t.replace("…", "").replace("...", "")
    return re.sub(r"\s+", " ", t).strip().lower()


def headings_of(page_html: str) -> list[tuple[str, str]]:
    """[(anchor, heading text)] in manual order."""
    return [(a, txt) for _lvl, a, txt in _HEADING.findall(page_html)]


class _Index:
    """The manual's anchors and a title → anchor lookup, read once per page."""

    def __init__(self, heads: list[tuple[str, str]]):
        self.anchors = {a for a, _t in heads}
        self.first = heads[0][0] if heads else ""     # the manual's top
        self.by_title: dict[str, str] = {}
        for anchor, text in heads:
            if anchor.startswith(_NO_TITLE_MATCH):
                continue
            # "Trip Map… / Album Map… / Species Map…" names three windows.
            for part in text.split(" / "):
                self.by_title.setdefault(normalise(part), anchor)

    def title(self, title: str) -> str | None:
        key = normalise(title)
        return TITLES.get(key) or self.by_title.get(key)

    def resolve(self, what: str) -> str | None:
        """An anchor, a SECTIONS class name, or a title → an anchor."""
        if not what:
            return None
        if what in self.anchors:
            return what
        if what in SECTIONS:
            return SECTIONS[what]
        return self.title(what)


_cache: dict = {}


def _index(page) -> _Index:
    key = (str(page), page.stat().st_mtime)
    if _cache.get("key") != key:
        _cache["key"] = key
        _cache["index"] = _Index(headings_of(page.read_text(encoding="utf-8")))
    return _cache["index"]


def _own_section(w: QWidget, index: _Index) -> str | None:
    hint = getattr(w, "help_section", None)
    if callable(hint):
        try:
            hint = hint()
        except Exception as e:                 # a help hint never breaks F1
            logger.debug(f"F1: help_section of {type(w).__name__} failed: {e}")
            hint = None
    if isinstance(hint, str) and index.resolve(hint):
        return index.resolve(hint)
    if type(w).__name__ in SECTIONS:
        return SECTIONS[type(w).__name__]
    if w.isWindow() and not isinstance(w, QMessageBox):
        found = index.title(w.windowTitle())
        if found:
            return found
    for cls in type(w).__mro__[1:]:
        if cls.__module__.startswith("PyQt6"):
            break
        if cls.__name__ in SECTIONS:
            return SECTIONS[cls.__name__]
    return None


def _chain(w: QWidget):
    """The widget, its parents up to its window, then the windows that opened it."""
    seen = set()
    while w is not None and id(w) not in seen:
        seen.add(id(w))
        yield w
        w = w.parentWidget()


def section_for(widget: QWidget, index: _Index) -> str | None:
    for w in _chain(widget):
        if type(w).__name__ == "MainWindow":
            return None                         # the main window: the manual's top
        found = _own_section(w, index)
        if found:
            return found
    return None


def open_help_for(widget: QWidget) -> None:
    from utils.manual_path import manual_html
    from utils.open_path import open_in_browser
    page = manual_html()
    if page is None:
        QMessageBox.information(
            widget.window(), "Reference Manual",
            "The manual is not included in this copy of SpeciesViewer.")
        return
    anchor = section_for(widget, _index(page))
    logger.info(f"F1 help: {type(widget.window()).__name__} "
                f"'{widget.window().windowTitle()}' → {anchor or 'manual top'}")
    if sys.platform == "darwin":
        go = anchor or _index(page).first
        copy = _page_at(page, go) if go else page
        threading.Thread(target=_open_on_mac, args=(copy, go), daemon=True).start()
        return
    url = page.as_uri() + (f"#{anchor}" if anchor else "")
    open_in_browser(_page_at(page, anchor) if anchor and sys.platform != "win32" else url)


# Mac: the manual tab already open in Safari or Chrome goes to the section and
# comes to the front, instead of a new tab each F1 (a Mac screen has no room
# for both side by side). AppleScript; the first time macOS asks once whether
# SpeciesViewer may control the browser. No such tab, a "no", or any error →
# a new tab, as before. Firefox has no tab commands: always a new tab.
_SAFARI = """on run argv
  set target to item 1 of argv
  set base to item 2 of argv
  if application "Safari" is not running then return "no"
  tell application "Safari"
    repeat with w in windows
      repeat with t in tabs of w
        set u to URL of t
        if u is not missing value and u starts with base then
          set URL of t to target
          set current tab of w to t
          set index of w to 1
          activate
          return "yes"
        end if
      end repeat
    end repeat
  end tell
  return "no"
end run"""

_CHROME = """on run argv
  set target to item 1 of argv
  set base to item 2 of argv
  if application "Google Chrome" is not running then return "no"
  tell application "Google Chrome"
    repeat with w in windows
      set i to 0
      repeat with t in tabs of w
        set i to i + 1
        set u to URL of t
        if u is not missing value and u starts with base then
          set URL of t to target
          set active tab index of w to i
          set index of w to 1
          activate
          return "yes"
        end if
      end repeat
    end repeat
  end tell
  return "no"
end run"""


def _reuse_tab(script: str, target: str, base: str, run=subprocess.run) -> bool:
    """True when a browser tab showing `base` was sent to `target` and raised."""
    try:
        r = run(["osascript", "-e", script, target, base],
                capture_output=True, text=True, timeout=60)
    except Exception as e:                      # timeout, no osascript, …
        logger.info(f"F1 help: could not reach the browser: {e}")
        return False
    if r.returncode != 0:                       # e.g. "not allowed to control"
        logger.info(f"F1 help: browser said: {r.stderr.strip()[:200]}")
        return False
    return r.stdout.strip() == "yes"


def _open_on_mac(copy, anchor: str, run=subprocess.run, open_new=None) -> str:
    """Reuse the manual tab in Safari, else Chrome; else open a new one.
    Runs on a thread: the one-time permission question must not freeze the app."""
    base = copy.as_uri()
    target = base + (f"#{anchor}" if anchor else "")
    for name, script in (("Safari", _SAFARI), ("Chrome", _CHROME)):
        if _reuse_tab(script, target, base, run):
            logger.info(f"F1 help: reused the manual tab in {name}")
            return name
    if open_new is None:
        from utils.open_path import open_in_browser as open_new
    open_new(copy)
    return "new tab"


def _page_at(page, anchor: str):
    """The manual, as a copy that goes to `anchor` by itself. macOS `open` (and
    xdg-open) drop the '#section' of a file address, and Safari will not follow
    a page in one folder to a file in another ("outside the sandbox"), so a
    forwarding page does not work either. The manual is one self-contained
    page: a copy in app-data with the section written in needs no second file.
    Rewritten on each F1 (a few MB); a cache file, never next to the manual.
    Any failure → the manual itself: its top is better than nothing."""
    try:
        from utils.cache_paths import app_data_dir
        text = page.read_text(encoding="utf-8")
        go = (f"<script>if(!location.hash)location.replace("
              f"{json.dumps('#' + anchor)});</script>")
        i = text.rfind("</body>")
        text = text[:i] + go + text[i:] if i >= 0 else text + go
        copy = app_data_dir() / "manual_help.html"
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(text, encoding="utf-8")
        return copy
    except OSError as e:
        logger.warning(f"F1 help: could not write the manual copy: {e}")
        return page


def open_help_here(fallback: QWidget | None = None) -> None:
    """Help ▸ Reference Manual: on a Mac the menu bar is shared by every window,
    so its F1 arrives here whatever window you are in — open THAT window's part
    (the main window still gets the manual's top)."""
    app = QApplication.instance()
    w = (app.focusWidget() or app.activeWindow()) if app else None
    open_help_for(w or fallback)


class _F1Filter(QObject):
    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_F1
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and isinstance(obj, QWidget)
                and not event.isAutoRepeat()):
            try:
                open_help_for(obj)
            except Exception as e:
                logger.warning(f"F1 help failed: {e}")
            return True
        return False


_filter = None          # keep a reference: Qt does not, and a dropped filter is gone


def install(app: QApplication) -> None:
    """Once, at start-up: F1 in every window opens its part of the manual."""
    global _filter
    if _filter is None:
        _filter = _F1Filter(app)
        app.installEventFilter(_filter)
