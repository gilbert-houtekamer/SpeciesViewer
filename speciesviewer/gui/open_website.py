"""Open the website's front page in the browser.

ONE JOB: Help ▸ Open the Website and the "Open the Website" button in Rebuild
Websites open the same page — the master's trip index — wherever the site
lives (this computer's local server, or the real site).

INVARIANT: never opens a page that is known not to be there; says why instead.
"""

from __future__ import annotations

from PyQt6.QtWidgets import QMessageBox


def open_website(parent) -> bool:
    from utils import local_web, site_config
    from utils.open_path import open_in_browser
    url = site_config.front_page_url("en")
    if not url:
        QMessageBox.information(
            parent, "Open the Website",
            site_config.NOT_SET_UP_MSG)
        return False
    if site_config.front_page_missing("en"):
        QMessageBox.information(
            parent, "Open the Website",
            "The website on this computer has not been made yet. "
            "Make it with Master ▸ Rebuild Websites…, then open it again.")
        return False
    local_web.ensure_started()          # harmless when it already runs
    return open_in_browser(url)
