import sys

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenuBar, QMenu

# macOS: Qt moves a menu item into the application menu when its text looks like
# "About", "Quit" or settings ("setup", "config", "options", …): Help ▸ About and
# Help ▸ Setup Checklist… vanished from the Help menu on the Mac (2026-12-02).
# Every item stays where the menu spec puts it, the same on every platform.
# (No effect on Windows.)
_KEEP_IN_PLACE = QAction.MenuRole.NoRole

# The one exception: on the Mac our own Quit IS the app menu's "Quit
# SpeciesViewer ⌘Q" (2026-12-04). Otherwise macOS shows its own Quit there too,
# with the same ⌘Q, and that one closes the windows one by one in Qt's order —
# past File ▸ Quit's careful shutdown (grids flushed first, no question asked).
_ON_MAC = sys.platform == "darwin"


def role_for(spec_obj):
    """The menu role of one item: the app's Quit on the Mac, else stay put."""
    if _ON_MAC and getattr(spec_obj, "quit_item", False):
        return QAction.MenuRole.QuitRole
    return _KEEP_IN_PLACE

class AppMenuBar(QMenuBar):
    def __init__(self, parent, callbacks, menu_spec):
        super().__init__(parent)

        for menu_name, actions in menu_spec.items():
            menu = self.addMenu(menu_name)
            for action_name, callback_key in actions.items():
                callback = callbacks.get(callback_key)
                if callback:
                    act = QAction(action_name, self)
                    act.setMenuRole(_KEEP_IN_PLACE)
                    act.triggered.connect(callback)
                    menu.addAction(act)

def _esc(text):
    """Qt reads '&' in menu text as a keyboard-mnemonic marker and hides it.
    The app uses no mnemonics, so double every '&' to show it literally
    (e.g. "Read & Summarize")."""
    return text.replace("&", "&&")


def _populate_menu(menu, actions, parent, separator_marker):
    """Fill a QMenu from an ordered {label: MenuSpec | dict | None} mapping.

    A dict value becomes a nested submenu (recursively), so the menu spec can
    express groupings like File ▸ Settings and File ▸ Admin. A label starting
    with the separator marker (value None) inserts a divider."""
    menu.setToolTipsVisible(True)   # Qt hides action tooltips in menus otherwise
    dynamic = []   # (action, spec) pairs to re-grey each time this menu opens
    for label, spec_obj in actions.items():
        if label.startswith(separator_marker):
            menu.addSeparator()
        elif isinstance(spec_obj, dict):
            submenu = QMenu(_esc(label), parent)
            # A submenu too: macOS took File ▸ Settings (a submenu) for the
            # app's Preferences and it vanished from the File menu (2026-12-03).
            submenu.menuAction().setMenuRole(_KEEP_IN_PLACE)
            _populate_menu(submenu, spec_obj, parent, separator_marker)
            menu.addMenu(submenu)
        elif spec_obj is None:
            continue                      # non-separator placeholder — skip
        else:
            action = QAction(_esc(spec_obj.get_title(label)), parent)
            action.setMenuRole(role_for(spec_obj))
            action.triggered.connect(spec_obj.callback)
            action.setEnabled(spec_obj.is_enabled())
            tooltip = spec_obj.get_tooltip()
            if tooltip:
                action.setToolTip(tooltip)
            if spec_obj.shortcut:
                action.setShortcut(spec_obj.shortcut)
            menu.addAction(action)
            dynamic.append((action, spec_obj))
    # Re-evaluate each item's enabled() every time this menu opens, so a gate
    # that depends on the current selection (active trip / album / day, or
    # whether a master is configured) greys LIVE. Without this the menu is only
    # rebuilt after a pipeline step or a day change, so switching trip or album
    # would leave the grey state stale until the next rebuild.
    if dynamic:
        def _refresh(pairs=dynamic):
            for act, spec in pairs:
                try:
                    act.setEnabled(spec.is_enabled())
                except Exception:
                    pass
        menu.aboutToShow.connect(_refresh)


def create_menubar(parent, spec):
    """The main menu bar, filled from spec.

    macOS shows the menu of the window in front, and a window without one gets
    an empty menu ("Python" only): with the Biota Browser or a viewer in front,
    SpeciesViewer's menu was gone (2026-12-03). A menu bar WITHOUT a parent is
    Qt's app-wide menu on macOS, shown for every window that has none of its
    own — so on the Mac it is made without one and not given to the window.
    The caller keeps a reference (nothing else does). Elsewhere: unchanged."""
    menubar = QMenuBar(None if sys.platform == "darwin" else parent)
    fill_menubar(menubar, parent, spec)
    return menubar


def is_app_wide(menubar) -> bool:
    """True for the Mac's app-wide menu bar (not to be set on a window)."""
    return menubar.parent() is None


def fill_menubar(menubar, parent, spec):
    """Empty the menu bar and fill it again from spec. The same menu bar is
    kept: on the Mac a menu bar swapped for a new one was not always shown
    until the window was left and entered again."""
    for act in list(menubar.actions()):
        old = act.menu()
        menubar.removeAction(act)
        if old is not None:
            old.deleteLater()
    separator_marker = MenuSpec.separator()
    for menu_name, actions in spec.items():
        menu = QMenu(_esc(menu_name), parent)
        menu.menuAction().setMenuRole(_KEEP_IN_PLACE)
        _populate_menu(menu, actions, parent, separator_marker)
        menubar.addMenu(menu)
    if _ON_MAC and is_app_wide(menubar):
        from gui import mac_window_menu      # Mac apps have a Window menu
        mac_window_menu.add_to(menubar, parent)

class MenuSpec:
    REQUIRED_BATCH_KEYS = {"statusname", "module_called", "before_msg", "after_msg"}

    def __init__(
        self,
        callback,
        title=None,
        showsubdirectory=True,
        shortcut=None,
        enabled=None,
        icon=None,
        tooltip=None,
        batch_parms=None,
        quit_item=False
    ):
        """
        Encapsulates metadata and behavior for a single menu action.

        Parameters:
        - callback: Function to execute when triggered.
        - title: Optional display label.
        - shortcut: Optional keyboard shortcut (e.g. "Ctrl+Q").
        - enabled: Optional function to determine if action is active.
        - icon: Optional icon path (QIcon or string).
        - tooltip: Optional hover message.
        - quit_item: True for the app's Quit; on the Mac it becomes the
          application menu's "Quit SpeciesViewer".
        - batch_parms: Optional dictionary:
            {
                'statusname': str,
                'module_called': callable,
                'before_msg': str,
                'after_msg': str
            }
        """
        self.callback = callback
        self.title = title
        self.showsubdirectory = showsubdirectory,
        self.shortcut = shortcut
        self.enabled = enabled or (lambda: True)
        self.icon = icon
        self.tooltip = tooltip
        self.batch_parms = batch_parms or {}
        self.quit_item = quit_item

        if self.batch_parms:
            missing = self.REQUIRED_BATCH_KEYS - self.batch_parms.keys()
            if missing:
                raise ValueError(f"Missing batch_parms keys: {', '.join(missing)}")

    def is_enabled(self):
        return bool(self.enabled())

    def get_title(self, default):
        return self.title or default

    def get_icon(self):
        return self.icon

    def get_tooltip(self):
        return self.tooltip

    def get_batch_parms(self):
        return self.batch_parms
    
    def get_statusname(self):
        return self.batch_parms.get("statusname", "")
    
    def get_showsubdirectory(self):
        return self.showsubdirectory
          
    @staticmethod
    def separator():
        return "__SEPARATOR__"