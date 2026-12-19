"""SELECTED_FIELDS is a list of exiftool arguments; a missing comma between two of
its strings makes Python glue them into ONE argument ("-CameraMake-IFD0:Model"),
which exiftool silently matches against nothing. That hid IFD0:Model for a long
time, so a RAW without an XMP model got an empty CameraModel. These tests keep
every entry a single, well-formed exiftool tag argument.
"""
import re

from engine.selected_fields import SELECTED_FIELDS

# "-Tag" or "-Group:Tag". A hyphen is legal only inside an XMP family-1 group
# name ("XMP-tiff", "XMP-xmp"); anywhere else it means a second "-Tag" got glued on.
_ONE_ARG = re.compile(r"^-(?:(?:XMP-[A-Za-z0-9]+|[A-Za-z0-9]+):)?[A-Za-z0-9]+$")


def test_every_entry_starts_with_a_dash():
    bad = [f for f in SELECTED_FIELDS if not f.startswith("-")]
    assert not bad, f"not an exiftool argument: {bad}"


def test_no_two_arguments_glued_together():
    bad = [f for f in SELECTED_FIELDS if not _ONE_ARG.match(f)]
    assert not bad, f"looks like a missing comma (two arguments in one): {bad}"


def test_pattern_catches_the_glued_form():
    # The checker itself must reject what a missing comma produces.
    assert not _ONE_ARG.match("-CameraMake" "-IFD0:Model")
    assert not _ONE_ARG.match("-CameraModel" "-IFD0:Serial")
    assert _ONE_ARG.match("-XMP-tiff:Model")


def test_model_tags_sv2_merges_are_read():
    # sv2ReadDirExif fills CameraModel/CameraMake from these; absent = empty column.
    for tag in ("-IFD0:Make", "-XMP-tiff:Make", "-IFD0:Model", "-XMP-tiff:Model"):
        assert tag in SELECTED_FIELDS, tag
