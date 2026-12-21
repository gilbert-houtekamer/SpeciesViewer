"""Retire may replace the shipped default picture or banner in an album; a
picture someone chose is never taken for the placeholder."""
from pathlib import Path

from utils.album_picture import is_shipped_placeholder

DIST = Path(__file__).resolve().parent.parent / "speciesviewer" / "dist" / "includes web"


def test_shipped_picture_and_banner_are_placeholders(tmp_path):
    for name in ("tripimage.jpg", "tripbanner.jpg"):
        copy = tmp_path / ("renamed-" + name)
        copy.write_bytes((DIST / name).read_bytes())
        assert is_shipped_placeholder(copy)


def test_chosen_picture_is_not_a_placeholder(tmp_path):
    seed = (DIST / "tripimage.jpg").read_bytes()
    own = tmp_path / "tripimage.jpg"
    own.write_bytes(seed[:-1] + bytes([seed[-1] ^ 1]))   # same size, other bytes
    assert not is_shipped_placeholder(own)
    assert not is_shipped_placeholder(tmp_path / "missing.jpg")
