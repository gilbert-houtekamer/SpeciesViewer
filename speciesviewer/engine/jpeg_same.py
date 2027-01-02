"""Are two JPG files the same PICTURE, whatever is written about it?

ONE JOB: compare two JPGs without their metadata. A name, colour or place stored
in a JPG changes the file but not the picture, so comparing whole files calls the
two different, and reading the same folder again would bring every marked JPG in
a second time as "name B".

INVARIANT: True only when everything that makes the image is byte for byte equal.
Anything unreadable or unexpected is "not the same".
"""
import hashlib
from pathlib import Path

_JPEG = (".jpg", ".jpeg")
_APP = range(0xE0, 0xF0)      # Exif, XMP, IPTC, colour profile, maker's extras
_COMMENT = 0xFE
_START_OF_SCAN = 0xDA


def image_digest(path) -> str:
    """A digest of the JPG without its APP and comment blocks; "" if it is no
    JPG that can be read to its image data."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return ""
    if data[:2] != b"\xff\xd8":
        return ""
    h, i = hashlib.sha256(), 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return ""
        kind = data[i + 1]
        if kind == 0xFF:                       # a fill byte
            i += 1
            continue
        if kind == _START_OF_SCAN:
            h.update(data[i:])
            return h.hexdigest()
        size = int.from_bytes(data[i + 2:i + 4], "big")
        if size < 2:
            return ""
        if kind not in _APP and kind != _COMMENT:
            h.update(data[i:i + 2 + size])
        i += 2 + size
    return ""


def same_picture(a, b) -> bool:
    if Path(a).suffix.lower() not in _JPEG or Path(b).suffix.lower() not in _JPEG:
        return False
    first = image_digest(a)
    return bool(first) and first == image_digest(b)
