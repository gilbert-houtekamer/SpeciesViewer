"""One Quit on the Mac (2026-12-04): File ▸ Quit takes the place of the app
menu's own "Quit SpeciesViewer ⌘Q", so ⌘Q always runs SpeciesViewer's careful
shutdown. Elsewhere it stays in File, like every other item."""
from PyQt6.QtGui import QAction

from gui import menu
from gui.menu import MenuSpec, role_for


def test_quit_is_the_app_menus_quit_on_the_mac(monkeypatch):
    monkeypatch.setattr(menu, "_ON_MAC", True)
    assert role_for(MenuSpec(lambda: None, quit_item=True)) == QAction.MenuRole.QuitRole
    assert role_for(MenuSpec(lambda: None)) == QAction.MenuRole.NoRole


def test_everything_stays_put_elsewhere(monkeypatch):
    monkeypatch.setattr(menu, "_ON_MAC", False)
    assert role_for(MenuSpec(lambda: None, quit_item=True)) == QAction.MenuRole.NoRole
