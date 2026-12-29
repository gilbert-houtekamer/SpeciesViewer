"""Open a HEIC/HEIF picture — through macOS on a Mac.

ONE JOB: a HEIC file in, an upright RGB picture (PIL) out.

On a Mac, Apple's own reader (ImageIO, through Qt's macheif image plugin that
comes with PyQt6) is used first: measured 2026-12-03 on iPhone pictures it is
twice as fast as pillow-heif (105 ms against 205 ms for 24 MP), same size,
same orientation, pixels within rounding. It also recognises a camera's .HIF by
its contents. Elsewhere — and on a Mac whenever Apple's reader cannot read the
file — pi-heif.

pi-heif, not pillow-heif (2026-12-29): the same author's edition without the
encoder. pillow-heif's library is linked to libx265 (a GPLv2 encoder
SpeciesViewer does not ship) and does not load without it, so the Windows
releases up to 0.6.4b5 could not open a HEIC at all. The Mac package leaves
the library out (2026-12-04): there macOS is the only reader. Checked on
26 test files (10-bit 4:2:2 camera style, 4:4:4, HDR PQ, P3, all orientations):
the same picture as pillow-heif. Run from source, pi-heif is the fallback.

INVARIANT: never worse than before — the Mac path only adds a first try.
Both paths give an upright picture (HEIF stores its rotation in the container
and both readers apply it).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger("speciesviewer")


def via_macos(path):
    """The upright RGB picture read by Apple's ImageIO, or None."""
    if sys.platform != "darwin":
        return None
    try:
        import numpy as np
        from PIL import Image
        from PyQt6.QtGui import QImage, QImageReader
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)              # the rotation in the file
        img = reader.read()
        if img.isNull():
            return None
        img = img.convertToFormat(QImage.Format.Format_RGB888)
        w, h, bpl = img.width(), img.height(), img.bytesPerLine()
        rows = np.frombuffer(img.constBits().asstring(bpl * h), np.uint8).reshape(h, bpl)
        return Image.fromarray(rows[:, :w * 3].reshape(h, w, 3).copy(), "RGB")
    except Exception as e:
        logger.debug(f"HEIC through macOS failed for {Path(path).name}: {e}")
        return None


def via_pi_heif(path):
    from PIL import Image, ImageOps
    try:
        import pi_heif
    except ImportError as e:       # the Mac package: macOS is the reader there
        raise OSError(f"no HEIC reader for {Path(path).name}: {e}")
    pi_heif.register_heif_opener()
    with Image.open(str(path)) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def open_upright(path):
    """The picture, upright, RGB. Raises when no reader can read it."""
    im = via_macos(path)
    return im if im is not None else via_pi_heif(path)
