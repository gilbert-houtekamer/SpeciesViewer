"""Load a picture file for the screen, standing up.

ONE JOB: a QImage of a JPG / PNG / TIFF, turned the way its Orientation tag says.

Cameras, phones and Sony's Edit store a vertical picture lying on its side with a tag
that says how to turn it. QImage(path) and QPixmap(path) ignore that tag, so those JPGs
lay on their side in every viewer (2026-12-17). Our cached previews of RAWs are turned
already and carry no tag, so they come through as they are.
"""

from PyQt6.QtGui import QImage, QImageReader


def load_upright(path) -> QImage:
    """A null QImage when the file cannot be read, as QImage(path) gives."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()
