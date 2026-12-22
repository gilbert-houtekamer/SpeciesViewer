from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QMenu
)
from PyQt6.QtGui import QFont, QCursor, QColor
from PyQt6.QtCore import Qt
from pathlib import Path
import os
from utils.trip_config import read_trip_ini
from utils.config import _config, persist_config, get_trips_root
from utils.gui_config import load_gui_cache, get_all_gui_usage, record_gui_usage
from utils.sort_modes import sort_items, DEFAULT_MODE
from utils.open_path import open_path
from gui import theme

from gui.theme import mono_font as _mono_font
_PATH_ROLE      = Qt.ItemDataRole.UserRole + 1  # trip_dir for all items (highlight)
_BASE_TEXT_ROLE = Qt.ItemDataRole.UserRole + 2  # base label text without ▶
from utils.day_folders import day_of, first_day_under


class TripInfoPanel(QWidget):
    def __init__(self, parent, trip_project_map, on_trip_selected, sort_mode=DEFAULT_MODE):
        super().__init__()
        self.main_window = parent
        self.trip_project_map = trip_project_map
        self.on_trip_selected = on_trip_selected
        self._sort_mode = sort_mode

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        font_style = theme.FONT_MONO
        self.setStyleSheet(f"{font_style} background-color: {theme.PANEL_BG};")

        # Master Repository/URL now lives only in the right-hand info rail
        # (widgets/SidebarInfoRail.py, ch.15 layout pass) — this panel used to
        # duplicate it here, which read as redundant once the rail always
        # shows it regardless of which left-mode is active.
        trips_label = QLabel("Trips:")
        trips_label.setStyleSheet(font_style)
        layout.addWidget(trips_label)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setStyleSheet(font_style)
        layout.addWidget(self.tree)

        self.tree.itemClicked.connect(self.handle_trip_click)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_context_menu)

        self._populate_tree()

    def rebuild(self, sort_mode=None):
        """Re-sort and repaint the tree. sort_mode=None keeps the panel's
        current mode (used for the mainwindow-driven sort-button handler;
        pass the new mode explicitly there)."""
        if sort_mode is not None:
            self._sort_mode = sort_mode
        self._populate_tree()

    def _populate_tree(self):
        self.tree.clear()
        # Guard the empty case: get_trips_root() returns "" when no trips root is
        # configured, and Path("") is the current working directory — iterating it
        # would list the code repo folders instead of trips. Only build the tree
        # from a real, non-empty root.
        trips_root_str = get_trips_root()
        trip_root = Path(trips_root_str) if trips_root_str else None
        if trip_root is not None and trip_root.is_dir():
            usage = get_all_gui_usage()
            # Skip hidden / housekeeping folders, as the album panel does: the
            # ".<name>.deleting" staging a delete leaves behind is not a trip.
            trip_dirs = [d for d in trip_root.iterdir()
                         if d.is_dir() and not d.name.startswith(".")]
            for trip_dir in sort_items(trip_dirs, self._sort_mode, usage):
                trip_item = QTreeWidgetItem([trip_dir.name])
                trip_item.setData(0, Qt.ItemDataRole.UserRole, None)  # default

                try:
                    trip_data = read_trip_ini(trip_dir)
                    trip_name = trip_data.get("trip_name", "").strip()
                    title = trip_data.get("title_nl", "(geen titel)")
                    message = trip_data.get("message_nl", "")
                    title_en = trip_data.get("title_en", "(geen titel)")
                    message_en = trip_data.get("message_en", "")

                    tooltip_html = f"""
                        <html><body>
                            <p><b>{title}</b></p><p>{message}</p><p></p>
                            <p><b>{title_en}</b></p><p>{message_en}</p>
                        </body></html>
                    """
                    trip_item.setToolTip(0, tooltip_html)

                    trip_key = f"/trips/{trip_name}"
                    if trip_key in self.trip_project_map:
                        trip_item.setText(0, f"🔗 {trip_dir.name}")
                        trip_item.setFont(0, _mono_font(10, bold=True))
                        trip_item.setForeground(0, QColor(theme.DONE_FG))
                        trip_item.setData(0, Qt.ItemDataRole.UserRole, trip_dir)

                except Exception as e:
                    trip_item.setToolTip(0, f"Error reading trip.ini: {e}")

                trip_item.setData(0, _PATH_ROLE, trip_dir)
                trip_item.setData(0, _BASE_TEXT_ROLE, trip_item.text(0))
                self.tree.addTopLevelItem(trip_item)
                review_path = trip_dir / "metadata" / "review"
                if review_path.is_dir():
                    for day_dir in sorted(review_path.iterdir()):
                        if day_dir.is_dir():
                            day_item = QTreeWidgetItem([f"    {day_dir.name}"])
                            trip_item.addChild(day_item)
        else:
            self.tree.addTopLevelItem(QTreeWidgetItem(["(No trips found)"]))

        self._refresh_highlights()

    def item_count(self) -> int:
        """Real trips only — the "(No trips found)" placeholder row has no folder."""
        return sum(1 for i in range(self.tree.topLevelItemCount())
                   if self.tree.topLevelItem(i).data(0, _PATH_ROLE))

    def _refresh_highlights(self):
        active = _config.get("trip", "tripbiotadatabase", fallback="")
        active_path = Path(active) if active else None
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            path      = item.data(0, _PATH_ROLE)
            base_text = item.data(0, _BASE_TEXT_ROLE)
            if not path or base_text is None:
                continue
            if active_path and path == active_path:
                item.setText(0, f"▶ {base_text}")
                item.setFont(0, _mono_font(10, bold=True))
                item.setForeground(0, QColor(theme.ACTIVE_FG))
            else:
                item.setText(0, base_text)
                if base_text.startswith("🔗"):
                    item.setFont(0, _mono_font(10, bold=True))
                    item.setForeground(0, QColor(theme.DONE_FG))
                else:
                    item.setFont(0, _mono_font(10))
                    item.setForeground(0, self.tree.palette().color(
                        self.tree.foregroundRole()))

    def handle_trip_click(self, item, column):
        # _PATH_ROLE, not UserRole. UserRole is set to the trip folder ONLY for
        # trips that appear in trip_project_map (the 🔗 rows) and left None for
        # every other trip — so reading it here meant clicking most trips did
        # nothing at all, with no message. _PATH_ROLE is set for every trip row
        # (and for no day child), and is what _refresh_highlights already uses
        # to decide which row is the active one; the click and the highlight now
        # agree on what a row means. VirtTripInfoPanel already did it this way.
        trip_dir = item.data(0, _PATH_ROLE)
        if not trip_dir:
            return
        if trip_dir == Path(_config["trip"]["tripbiotadatabase"]):
            # Already the active trip: skip the config churn, but still rebuild
            # and re-sync the panel, so clicking the highlighted trip is a way
            # back when the yellow panel is showing another scope (it used to
            # do nothing at all).
            self._refresh_highlights()
            self.on_trip_selected(self.main_window)
            return
        from engine.trip_owner import foreign_owner, refusal_text
        owner = foreign_owner(trip_dir, "trip",
                              _config.get("master", "masterbiotadatabase", fallback=""))
        if owner:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Open trip", refusal_text(trip_dir, "trip", owner))
            return
        record_gui_usage(trip_dir)
        trip_data = read_trip_ini(trip_dir)
        if trip_data is None:
            # No readable trip.ini: most often the trip's drive is unplugged
            # (was an unhandled AttributeError, 2026-12-22).
            from PyQt6.QtWidgets import QMessageBox
            from utils.drives import missing_drive
            drive = missing_drive(trip_dir)
            QMessageBox.information(self, "Open trip", (
                f"This trip is on the drive {drive}, which is not attached:\n\n{trip_dir}"
                f"\n\nNothing is lost. Attach the drive to open it.") if drive else (
                f"This trip's own settings could not be read:\n\n{trip_dir}"))
            return
        trip_name = trip_data.get("trip_name", "").strip()
        _config["trip"]["tripbiotadatabase"] = str(trip_dir)
        _config["trip"]["tripbiotawebroot"] = "/trips/" + trip_name
        from utils.config import root_is_unset
        if root_is_unset("trip", "tripsrootdirectory"):
            _config["trip"]["tripsrootdirectory"] = str(trip_dir.parent)
        pic = self._resolve_picturedirectory(trip_dir, trip_name)
        if pic:
            _config["project"]["picturedirectory"] = pic
        persist_config()
        self._refresh_highlights()
        self.on_trip_selected(self.main_window)

    def _resolve_picturedirectory(self, trip_dir, trip_name):
        """The day folder to make active when a trip is selected. WP8: prefer the
        per-machine cache entry if it still points at a real folder (remembers the
        last-used day), else derive from the trip's own picture_root (first day
        subdir). Uses .get so a missing/slug-mismatched cache entry no longer
        raises — it just falls back to the self-contained trip.ini value."""
        cached = self.trip_project_map.get("/trips/" + trip_name, "")
        # Only trust the cache if it is an existing DAY folder — a pre-WP8 cache
        # entry could hold the trip root, which must never become picturedirectory.
        if (cached and os.path.isdir(cached)
                and day_of(os.path.normpath(cached))):
            return cached
        from utils.trip_identity import resolve_trip_picture_root
        root = resolve_trip_picture_root(str(trip_dir), kind="trip",
                                         active_picturedirectory="")
        if root and os.path.isdir(root):
            return first_day_under(root) or root
        return ""

    def show_context_menu(self, position):
        item = self.tree.itemAt(position)
        if not item:
            return

        trip_dir = item.data(0, _PATH_ROLE)
        if not trip_dir:
            return  # a day row or the "(No trips found)" placeholder

        menu = QMenu()
        open_action = menu.addAction("Open Trip Folder")
        # A trip whose own day data is gone is a leftover husk, not a trip to
        # retire — same dialog, but the menu says what it will actually do.
        gutted = not (Path(trip_dir) / "metadata" / "review").is_dir()
        from utils.drives import missing_drive
        drive = missing_drive(trip_dir) if gutted else ""
        if drive:            # on an unplugged drive: not gone, nothing to retire now
            retire_action = menu.addAction(f"Retire trip — the drive {drive} is not attached")
            retire_action.setEnabled(False)
        else:
            retire_action = menu.addAction("Remove trip from this machine…" if gutted
                                           else "Retire trip (delete data)…")
        action = menu.exec(QCursor.pos())
        if action == open_action:
            if os.path.isdir(str(trip_dir)):
                open_path(str(trip_dir))
        elif action == retire_action:
            from gui.trip_retire import retire_trip_dialog
            retire_trip_dialog(self.main_window, str(trip_dir))

    def remove_trip(self, trip_dir):
        """Drop a retired trip's row from the tree (called after a delete)."""
        target = os.path.normcase(os.path.normpath(str(trip_dir)))
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            path = item.data(0, _PATH_ROLE)
            if path and os.path.normcase(os.path.normpath(str(path))) == target:
                self.tree.takeTopLevelItem(i)
                return