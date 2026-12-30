"""A picture beside the text of a long "Please wait…" window.

Only for the waits that really take a while (the master merge, Retire Trip):
a drawing to look at instead of a bare sentence. Pictures live in assets/ as
wait_<name>.jpg; a missing picture just means the plain window.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QVBoxLayout

_ASSETS = Path(__file__).resolve().parent.parent / "assets"
SIDE = 180          # the picture's edge on screen, in pixels
# The turning wheel of every wait window. It used to be QMovie("spinner.gif"),
# a path relative to the folder SV was STARTED from — the file lives in
# assets/, so no wait window ever turned (2026-10-21).
SPINNER = str(_ASSETS / "spinner.gif")


def spinner_movie():
    """The turning wheel at half its native size (a quarter of the area): at
    full size it outweighed the text it was waiting beside (2026-10-21)."""
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QMovie
    # A light wheel on the dark theme's background (assets/spinner_dark.gif,
    # made from spinner.gif) — the white square looked out of place there.
    from gui.theme import is_dark
    dark = _ASSETS / "spinner_dark.gif"
    movie = QMovie(str(dark) if is_dark() and dark.is_file() else SPINNER)
    movie.setScaledSize(QSize(52, 52))
    return movie


def picture_label(picture: str, side: int, dpr: float = 1.0) -> QLabel | None:
    """A QLabel showing assets/wait_<picture>.jpg at `side` pixels, or None
    when the file is missing — for a window that is not a wait box but is
    open while a long job runs (Read SD-card or Folder)."""
    pix = QPixmap(str(_ASSETS / f"wait_{picture}.jpg"))
    if pix.isNull():
        return None
    pix = pix.scaled(int(side * dpr), int(side * dpr),
                     Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    pix.setDevicePixelRatio(dpr)
    label = QLabel()
    label.setPixmap(pix)
    label.setFixedSize(side, side)
    return label


def picture_column(dialog, picture: str, side: int = 220):
    """The shared dialog layout (Create Excel, Rebuild all, Read SD-card …):
    `picture` on the left, centred, and a column beside it. Lays out `dialog`
    and returns that column for the dialog's own content. Without the picture
    file the column is simply the whole dialog."""
    from PyQt6.QtWidgets import QHBoxLayout
    pic = picture_label(picture, side, dialog.devicePixelRatioF())
    dialog.side_picture = pic            # for change_picture()
    if pic is None:
        return QVBoxLayout(dialog)
    row = QHBoxLayout(dialog)
    row.setContentsMargins(20, 20, 20, 20)
    row.setSpacing(24)
    row.addWidget(pic, alignment=Qt.AlignmentFlag.AlignVCenter)
    column = QVBoxLayout()
    column.setSpacing(6)     # a nested layout inherits its parent's 24 px otherwise
    row.addLayout(column, 1)
    # Checked once the dialog is built (its content goes into `column` after
    # this returns): when dialog + picture do not fit the screen, the picture
    # goes — the content never gets squeezed for it (2026-10-21).
    from PyQt6.QtCore import QTimer
    QTimer.singleShot(0, lambda: _drop_picture_if_too_wide(dialog, pic))
    return column


def change_picture(dialog, picture: str) -> None:
    """Another drawing in the place of the one picture_column() put there
    (Settings: each tab may have its own)."""
    shown = getattr(dialog, "side_picture", None)
    if shown is None:
        return
    new = picture_label(picture, shown.width(), dialog.devicePixelRatioF())
    if new is not None:
        shown.setPixmap(new.pixmap())
        new.deleteLater()


def picture_heading(picture: str, text: QLabel, side: int = 120):
    """A row for the top of a wide window with a table: the drawing beside the
    explaining `text`, so the table keeps the full width. Just the text when the
    file is missing."""
    row = QHBoxLayout()
    row.setSpacing(16)
    pic = picture_label(picture, side, _screen_dpr())
    if pic is not None:
        row.addWidget(pic, alignment=Qt.AlignmentFlag.AlignTop)
    text.setAlignment(Qt.AlignmentFlag.AlignVCenter)      # inside its full width
    row.addWidget(text, 1)
    return row


def _drop_picture_if_too_wide(dialog, pic) -> None:
    try:
        screen = dialog.screen() or QApplication.primaryScreen()
        room = screen.availableGeometry().width()
        if dialog.minimumSizeHint().width() <= room - 40:
            return
        pic.hide()
        dialog.layout().activate()      # measure WITHOUT the picture
        if dialog.width() > room - 40:
            dialog.resize(max(dialog.minimumSizeHint().width(), room - 40), dialog.height())
    except RuntimeError:     # the dialog was closed before the check ran
        pass


def on_top(parent):
    """The window a new one must belong to: the one that is waiting for an answer
    now, else `parent`. A wait box of the main window, shown over Check the Master,
    closed onto a main window that was locked — Windows then brought the next PROGRAM
    forward and SpeciesViewer seemed to minimise (2026-12-30)."""
    return QApplication.activeModalWidget() or parent


def run_waiting(parent, message: str, work, picture: str | None = "macaws"):
    """Run work() OFF the GUI thread while a small wait box (picture + message)
    stays on screen and responsive; return work()'s result, or re-raise its error.

    For the short-but-noticeable waits that used to run on the GUI thread — a
    folder delete, a website listing — where Windows showed "(Not Responding)"
    because nothing repainted. work() must not touch Qt: do the engine part in
    it and any GUI follow-up after it returns."""
    import threading
    from PyQt6.QtCore import QEventLoop, QTimer
    box = QDialog(on_top(parent))
    box.setWindowTitle("Please wait…")
    box.setModal(True)
    box.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
    column = wait_layout(box, picture, 360, 120)
    text = QLabel(message)
    text.setWordWrap(True)
    # full width, text aligned inside — with an addWidget alignment a
    # word-wrapped label kept its own narrow width (2026-10-18)
    text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    column.addWidget(text)
    result = {}

    def run():
        try:
            result["value"] = work()
        except BaseException as e:          # handed back to the GUI thread below
            result["error"] = e

    worker = threading.Thread(target=run, daemon=True)
    box.show()
    worker.start()
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: None if worker.is_alive() else loop.quit())
    timer.start(100)
    loop.exec()
    timer.stop()
    box.close()
    box.deleteLater()
    if "error" in result:
        raise result["error"]
    return result.get("value")


def wait_layout(dialog: QDialog, picture: str | None,
                width: int, height: int) -> QVBoxLayout:
    """Lay out `dialog` and return the column its text and spinner go into.
    With a picture, the picture sits on the left and the window grows to fit;
    without one (or if the file is missing), the column is the whole window."""
    pix = QPixmap(str(_ASSETS / f"wait_{picture}.jpg")) if picture else QPixmap()
    if pix.isNull():
        dialog.setFixedSize(width, height)
        return QVBoxLayout(dialog)
    dpr = dialog.devicePixelRatioF()
    pix = pix.scaled(int(SIDE * dpr), int(SIDE * dpr),
                     Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    pix.setDevicePixelRatio(dpr)
    image = QLabel()
    image.setPixmap(pix)
    image.setFixedSize(SIDE, SIDE)
    row = QHBoxLayout(dialog)
    row.setContentsMargins(16, 16, 16, 16)
    row.setSpacing(16)
    row.addWidget(image, alignment=Qt.AlignmentFlag.AlignVCenter)
    column = QVBoxLayout()
    row.addLayout(column, 1)
    dialog.setFixedSize(width + SIDE + 16, max(height, SIDE + 32))
    return column


def _screen_dpr() -> float:
    screen = QApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


@lru_cache(maxsize=32)
def _small(path: str, side: int, dpr: float) -> str:
    """The drawing at the size it is shown, as a data: address. Rich text scales
    a picture roughly (jagged feathers); and given a bare 'D:/…' path Qt showed
    the FIRST such picture for every later one (2026-12-30)."""
    import base64
    from PyQt6.QtCore import QBuffer
    from PyQt6.QtGui import QImage
    px = round(side * dpr)
    image = QImage(path).scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(buffer.data())).decode("ascii")


def picture_text(picture: str, text: str, side: int = 120, below: str = "") -> str:
    """Rich text for a QProgressDialog label: the picture beside `text` (the
    progress dialog has no picture slot of its own), with `below` — the count,
    the file — on a line of its own under it. Plain text when the picture is
    missing."""
    path = _ASSETS / f"wait_{picture}.jpg"
    if not path.is_file():
        return f"{text}\n{below}" if below else text
    import html
    words = html.escape(text) + (f"<br><br>{html.escape(below)}" if below else "")
    return (f'<table><tr><td><img src="{_small(str(path), side, _screen_dpr())}" width="{side}" height="{side}"></td>'
            f'<td style="padding-left:12px; vertical-align:middle">{words}</td></tr></table>')


def stop_with(dlg, stop) -> None:
    """Make the button of a QProgressDialog stop a job on another thread.

    `stop()` runs here and now, on the GUI thread. Connected straight to a method of
    a worker living on that other thread it waited in line behind the very job it had
    to stop, and Qt's own cancel hid the window, which the next step then opened
    again (360 RAWs, no way to stop them; 2026-12-30). The window now stays, saying
    it is stopping, until the job closes it."""
    from PyQt6.QtWidgets import QPushButton
    button = dlg.findChild(QPushButton)
    button.setText("Stop")
    dlg.canceled.disconnect()           # Qt's own: reset and hide

    def stopping():
        stop()
        button.setEnabled(False)
        button.setText("Stopping…")
    dlg.canceled.connect(stopping)


def run_menu(menu, pos):
    """menu.exec(pos), and the menu is really off the screen when this returns.

    On a Mac a closing menu fades out; a window that waits for an answer, opened in
    that moment, froze it on the screen (Set rating…, 2026-12-30)."""
    import sys
    chosen = menu.exec(pos)
    if chosen is not None and sys.platform == "darwin":
        from PyQt6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(200, loop.quit)
        loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    return chosen


from contextlib import contextmanager


@contextmanager
def waiting_box(parent, message: str, picture: str | None):
    """A wait box (picture + message) for a SHORT job that must stay on the GUI
    thread — one touching the master's SQLite connection, which refuses other
    threads. Drawn before the job starts, closed when it ends; it does not
    repaint in between, so keep it for waits of a few seconds (Add new files)."""
    from PyQt6.QtWidgets import QApplication
    box = QDialog(on_top(parent))
    box.setWindowTitle("Please wait…")
    box.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
    column = wait_layout(box, picture, 300, 110)
    text = QLabel(message)
    text.setWordWrap(True)
    # full width, text aligned inside — with an addWidget alignment a
    # word-wrapped label kept its own narrow width (2026-10-18)
    text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    column.addWidget(text)
    box.show()
    for _ in range(3):                  # let the window paint before the work
        QApplication.processEvents()
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield box
    finally:
        QApplication.restoreOverrideCursor()
        box.close()
        box.deleteLater()
