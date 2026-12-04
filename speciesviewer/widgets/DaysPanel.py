"""Left-panel list of "Days" (ad-hoc single-date folders sent to the Master),
shown under the Trips list. Clicking a day makes it the active day that the
Days menu actions operate on. See working_days_plan.md.
"""
import os

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu
from PyQt6.QtGui import QFont, QCursor, QColor
from PyQt6.QtCore import Qt

from utils import days_registry
from utils.gui_config import get_all_gui_usage, record_gui_usage
from utils.sort_modes import sort_items, DEFAULT_MODE
from utils.open_path import open_path
from gui import theme
from gui.theme import mono_font as _mono_font

_FOLDER_ROLE = Qt.ItemDataRole.UserRole + 1
_FONT = theme.FONT_MONO


def _same(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def _norm_reg(p):
    """Registry-comparable form of a folder path (case- and separator-insensitive)."""
    return os.path.normcase(os.path.normpath(str(p or "")))


class DaysPanel(QWidget):
    def __init__(self, parent, sort_mode=DEFAULT_MODE):
        super().__init__()
        self.main_window = parent
        self._sort_mode = sort_mode
        if not hasattr(parent, "active_day_folder"):
            # Restore the day that was active last session — a trip and an album
            # both come back selected, and the Days lane forgetting was the odd
            # one out. Only restore a day still in the registry, so a removed or
            # unplugged folder does not come back as a dead selection.
            from utils import days_registry
            remembered = days_registry.get_active_day()
            known = {_norm_reg(d.get("folder", "")) for d in days_registry.load_days()}
            parent.active_day_folder = (
                remembered if remembered and _norm_reg(remembered) in known else "")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(6)
        self.setStyleSheet(f"{_FONT} background-color: {theme.PANEL_BG};")

        header = QLabel("Days:")
        header.setStyleSheet(_FONT)
        layout.addWidget(header)

        self.list = QListWidget()
        self.list.setStyleSheet(_FONT)
        layout.addWidget(self.list)
        self.list.itemClicked.connect(self._on_click)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)

        self.rebuild()

    def rebuild(self, sort_mode=None):
        """Re-sort and repaint the list. sort_mode=None keeps the panel's
        current mode."""
        if sort_mode is not None:
            self._sort_mode = sort_mode
        self.list.clear()
        active = getattr(self.main_window, "active_day_folder", "")
        days = days_registry.load_days()
        usage = get_all_gui_usage()
        by_folder = {d["folder"]: d for d in days}
        ordered_folders = sort_items(list(by_folder.keys()), self._sort_mode, usage)
        for folder in ordered_folders:
            d = by_folder[folder]
            folder = d["folder"]
            date = d.get("date", "")
            done = d.get("status") == days_registry.STATUS_DONE
            label = date + ("   ✓ done" if done else "")
            if active and _same(active, folder):
                label = "▶ " + label
            item = QListWidgetItem(label)
            item.setData(_FOLDER_ROLE, folder)
            item.setToolTip(folder)
            if not os.path.isdir(folder):
                item.setForeground(Qt.GlobalColor.gray)
                item.setToolTip(folder + "  (folder not found)")
            elif active and _same(active, folder):
                item.setFont(_mono_font(10, bold=True))
                item.setForeground(QColor(theme.ACTIVE_FG))
            elif done:
                item.setForeground(Qt.GlobalColor.darkGray)
            self.list.addItem(item)
        if self.list.count() == 0:
            placeholder = QListWidgetItem("(no days yet)")
            placeholder.setForeground(Qt.GlobalColor.gray)
            self.list.addItem(placeholder)

    def _on_click(self, item):
        folder = item.data(_FOLDER_ROLE)
        if not folder:
            return
        record_gui_usage(folder)
        self.main_window.active_day_folder = folder
        from utils import days_registry
        days_registry.set_active_day(folder)
        self.rebuild()
        # The yellow Days table shows the same collection, so a selection made
        # here has to land there too — otherwise the row you act on and the row
        # you picked can drift apart.
        mirror = getattr(self.main_window, "mirror_day_selection", None)
        if callable(mirror):
            mirror(folder)
        try:
            self.main_window.status_bar.showMessage(f"Active day: {os.path.basename(folder)}")
        except Exception:
            pass

    def _context_menu(self, pos):
        item = self.list.itemAt(pos)
        if not item:
            return
        folder = item.data(_FOLDER_ROLE)
        if not folder:
            return
        menu = QMenu()
        open_action = menu.addAction("Open Folder")
        remove_action = menu.addAction("Remove from List")
        action = menu.exec(QCursor.pos())
        if action == open_action:
            if os.path.isdir(folder):
                open_path(folder)
        elif action == remove_action:
            days_registry.remove_day(folder)
            if _same(getattr(self.main_window, "active_day_folder", ""), folder):
                self.main_window.active_day_folder = ""
            self.rebuild()
