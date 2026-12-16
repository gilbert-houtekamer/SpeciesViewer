"""The focus distance, whichever maker wrote it: sidecar, summary and Editor."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from engine.focus_distance import focus_distance, short_distance

_APP = QApplication.instance() or QApplication([])

SAMPLES = Path("D:/code/camerafiles")


def _canon(upper, lower):
    return {"MakerNotes:FocusDistanceUpper": upper, "MakerNotes:FocusDistanceLower": lower}


def test_canon_range_is_averaged_and_infinity_wins():
    assert focus_distance(_canon("1.14 m", "0.99 m")) in ("1.06 m", "1.07 m")
    assert focus_distance(_canon("inf", "81.91 m")) == "inf"
    assert focus_distance(_canon("81.91 m", "inf")) == "inf"
    assert focus_distance({}) == ""


@pytest.mark.parametrize("text,shown", [
    ("4.545 m", "4.54 m"), ("34.695 m", "34.7 m"), ("120.3 m", "120 m"),
    ("inf", "∞"), ("", ""), (None, ""), ("0 m", "")])
def test_short_distance(text, shown):
    assert short_distance(text) == shown


def _summary(files):
    from engine import projectlib
    cls = next(c for c in vars(projectlib).values()
               if isinstance(c, type) and "getDistance" in vars(c))
    obj = cls.__new__(cls)
    obj.files_dict = files
    return obj


@pytest.mark.parametrize("ext", ["CR2", "CR3", "ARW", "cr3"])
def test_summary_reads_canon_and_sony(ext):
    col = "MakerNotes:FocusDistance"
    s = _summary({"a": {"WindowsExtension": ext, col: "1.07 m"}})
    assert s.getDistance(["a"]).startswith("1.07")


def test_other_raws_only_fill_what_was_empty():
    s = _summary({"a.CR3": {"WindowsExtension": "CR3", "X": "raw", "Y": "raw"},
                  "a.JPG": {"WindowsExtension": "JPG", "X": "jpg", "Y": ""}})
    assert s.findRawOrJPGItem(["a.CR3", "a.JPG"], "X") == "jpg"
    assert s.findRawOrJPGItem(["a.CR3", "a.JPG"], "Y") == "raw"


def test_new_sidecars_agree_with_the_merge(tmp_path):
    """The recipe and focus_distance() are two spellings of one rule."""
    names = [n for n in SAMPLES.rglob("*") if n.suffix.lower() in
             (".cr2", ".cr3", ".arw", ".nef", ".orf", ".rw2")] if SAMPLES.exists() else []
    if not names:
        pytest.skip("no sample pictures on this computer")
    from engine.exif_writer import run_exiftool_files
    from engine.focus_distance import TAGS
    from engine.sidecarlib import sidecar_opts
    # -o writes elsewhere: the samples themselves are only read.
    run_exiftool_files(sidecar_opts(f"{tmp_path.as_posix()}/%f_%e.xmp"), names)
    wrong = []
    for r in json.loads(run_exiftool_files(["-j", "-G", *TAGS], names).stdout):
        p = Path(r["SourceFile"])
        xmp = tmp_path / f"{p.stem}_{p.suffix[1:]}.xmp"
        x = json.loads(run_exiftool_files(["-j", "-SubjectDistance"], [xmp]).stdout)[0]
        want, got = focus_distance(r), str(x.get("SubjectDistance", ""))
        same = (got == want if want in ("", "inf") or got in ("", "inf") else
                abs(float(want.split()[0]) - float(got.split()[0]))
                <= max(0.02, 0.005 * float(want.split()[0])))
        if not same:
            wrong.append((p.name, want, got, r))
    assert not wrong, wrong


def test_editor_item_asks_the_file_once(tmp_path):
    from gui.sidecar_provider import SidecarItem
    raw = tmp_path / "a.CR3"
    raw.write_bytes(b"x")
    xmp = tmp_path / "a.xmp"
    from gui.sidecar_provider import _norm
    col = SimpleNamespace(known_distances={}, readonly=False, allow_crop=False, _rows={_norm(xmp): {}},
                          _groups={"a": {"raw": raw, "meta": xmp, "xmp": xmp}},
                          raw_path=lambda k: raw)
    item = SidecarItem(col, "a")
    assert item.distance_source() == raw
    item.note_distance("1.07 m")
    assert item.distance_source() is None
    assert item.exif.distance == "1.07 m"
    col._rows[_norm(xmp)]["SubjectDistance"] = "0 m"      # infinity, in an old sidecar
    col.known_distances.clear()
    assert item.distance_source() == raw
    col._rows[_norm(xmp)]["SubjectDistance"] = "3 m"
    assert item.exif.distance == "3 m"
