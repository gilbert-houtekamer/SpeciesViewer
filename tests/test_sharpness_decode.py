"""The Sharpness tab decodes on a worker thread with Pillow, not with a
QImageReader on a Python QBuffer — that held Qt's image-plugin lock while
waiting for the GIL and hung SpeciesViewer (2026-12-03). Upright as before."""
import io

from PIL import Image
from PyQt6.QtWidgets import QApplication

from gui.sharpness_view import _upright_qimage


def _jpeg(w, h, orientation=1):
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = orientation
    Image.new("RGB", (w, h), (200, 50, 50)).save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_upright_and_sized():
    QApplication.instance() or QApplication([])
    img = _upright_qimage(_jpeg(60, 40))
    assert (img.width(), img.height()) == (60, 40)
    turned = _upright_qimage(_jpeg(60, 40, orientation=6))     # stored sideways
    assert (turned.width(), turned.height()) == (40, 60)
    assert turned.pixelColor(5, 5).red() > 150
