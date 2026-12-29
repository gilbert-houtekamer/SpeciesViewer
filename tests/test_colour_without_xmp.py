"""A colour or star on a RAW without an .xmp reaches the disk (2026-12-29): the
sidecar is made, or found when it was made after the day was read. Before, it
lived in the day's list only and the next Read & Summarize dropped it."""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine import sidecarlib
from gui.preview_provider import PreviewCollection
from gui.rating_provider import RatingEditorCollection


def _fpr(folder, pictures):
    files, upns = {}, {}
    for key, names in pictures.items():
        for n in names:
            files[n] = {"UniquePictureName": key, "WindowsExtension": n.rsplit(".", 1)[1],
                        "WindowsFileName": str(folder / n)}
        upns[key] = {"Files": list(names), "Rating": "0", "Label": ""}
    return SimpleNamespace(
        fi=SimpleNamespace(files_dict=files, write_project_files=lambda: None),
        upn=SimpleNamespace(UniquePictureName_dict=upns, write_project_summary=lambda: None))


@pytest.fixture
def day(tmp_path, monkeypatch):
    for n in ("a.ORF", "b.ORF", "c.ORF", "d.ORF", "d.jpg"):
        (tmp_path / n).write_bytes(b"raw")
    (tmp_path / "b.xmp").write_text("")                 # made since the day was read
    disk = {}

    def make(raws):
        out = {}
        for r in raws:
            if "c.ORF" in str(r):
                continue                                # this one cannot be made
            x = os.path.splitext(r)[0] + ".xmp"
            Path(x).touch()
            out[r] = x
        return out

    def write(path, args):
        if Path(path).name in locked:
            raise subprocess.CalledProcessError(1, "exiftool")
        disk.setdefault(Path(path).name, {}).update(a[5:].split("=") for a in args if "XMP:" in a)

    def many(args, paths, **_k):
        ok = not any(Path(p).name in locked for p in paths)
        if ok:
            for p in paths:
                write(p, args)
        return SimpleNamespace(returncode=0 if ok else 1, stderr="",
                               stdout="1 image files updated" if ok else "")

    locked = set()
    from engine import exif_writer
    monkeypatch.setattr(sidecarlib, "ensure_xmps", make)
    monkeypatch.setattr("gui.preview_provider.exiftool_write", write)
    monkeypatch.setattr("gui.rating_provider.exiftool_write", write)
    monkeypatch.setattr(exif_writer, "run_exiftool_files", many)
    monkeypatch.setattr(exif_writer, "_reports_success", lambda out: "updated" in out)
    fpr = _fpr(tmp_path, {"a": ["a.ORF"], "b": ["b.ORF"], "c": ["c.ORF"],
                          "d": ["d.ORF", "d.jpg"]})
    return SimpleNamespace(fpr=fpr, disk=disk, folder=tmp_path, locked=locked,
                           row=fpr.upn.UniquePictureName_dict)


def _preview(day):
    c = PreviewCollection.__new__(PreviewCollection)
    c.fpr, c.read_only = day.fpr, False
    c._csv_dirty_summary = c._csv_dirty_files = False
    c._self_write_ts = 0
    return c


def _trip(day):
    c = RatingEditorCollection.__new__(RatingEditorCollection)
    c.fpr, c._master_keys, c._day_objects = day.fpr, set(), None
    c._persist_upn = lambda *_a: None
    c.is_frozen_day = lambda _k: False
    return c


@pytest.mark.parametrize("viewer", [_preview, _trip])
def test_one_picture(day, viewer):
    c = viewer(day)
    for k in "abcd":
        c.apply(k, new_color="Purple")
    assert {n: v["Label"] for n, v in day.disk.items()} == \
        {"a.xmp": "Purple", "b.xmp": "Purple", "d.jpg": "Purple"}
    assert day.row["a"]["Label"] == "Purple"
    assert day.row["c"]["Label"] == ""               # not on disk: not shown either
    assert not (day.folder / "d.xmp").exists()        # its JPG holds it, as with a name


def test_many_at_once(day):
    c = _preview(day)
    assert c.apply_many(list("abcd"), new_color="Green") == 3
    assert {n: v["Label"] for n, v in day.disk.items()} == \
        {"a.xmp": "Green", "b.xmp": "Green", "d.jpg": "Green"}
    assert [day.row[k]["Label"] for k in "abcd"] == ["Green", "Green", "", "Green"]


def test_one_locked_file_does_not_cost_the_others(day):
    day.locked.add("b.xmp")
    _preview(day).apply_many(list("abd"), new_color="Green")
    assert [day.row[k]["Label"] for k in "abd"] == ["Green", "", "Green"]
    assert set(day.disk) == {"a.xmp", "d.jpg"}


def test_clearing_makes_no_file_but_does_clear_an_existing_one(day):
    c = _preview(day)
    c.apply("a", new_color="")
    c.apply_many(["a", "b"], new_color="")
    assert not (day.folder / "a.xmp").exists()
    assert day.disk == {"b.xmp": {"Label": ""}}
