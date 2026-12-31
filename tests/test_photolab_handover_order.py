"""Open in PhotoLab, with PhotoLab running: when do the held crops go to the .dop?
Windows: some seconds AFTER PhotoLab was pointed at the folder (it reads our colours
first). Mac: BEFORE, it reads the .dop files only on entering the folder."""
import pytest

from gui import large_image_view as v


@pytest.fixture
def handover(tmp_path, monkeypatch):
    raw = tmp_path / "a.ORF"
    raw.write_bytes(b"raw")
    raw.with_suffix(".xmp").write_text("x", encoding="utf-8")
    seen = {"raw": raw, "written": [], "timers": [], "running": True}
    monkeypatch.setattr("engine.sidecarlib.handover_to_photolab", lambda raws: (
        seen["written"].append(list(raws)), {"done": [(raws[0], ["crop"])], "waiting": []})[1])
    monkeypatch.setattr("utils.photolab_process.photolab_running", lambda: seen["running"])
    monkeypatch.setattr(v, "_handover_delay_s", lambda: 5.0)
    monkeypatch.setattr(v.QTimer, "singleShot", lambda ms, f: seen["timers"].append((ms, f)))
    return seen


def test_on_the_mac_the_crop_is_written_before_photolab_opens_the_folder(handover, monkeypatch):
    monkeypatch.setattr(v.sys, "platform", "darwin")
    told = []
    v.handover_around_launch(handover["raw"], on_done=lambda: told.append(1))
    assert handover["written"] == [[str(handover["raw"])]]
    assert handover["timers"] == [] and told == [1]


def test_on_windows_the_crop_still_waits_five_seconds(handover, monkeypatch):
    monkeypatch.setattr(v.sys, "platform", "win32")
    v.handover_around_launch(handover["raw"])
    assert handover["written"] == []
    (ms, later), = handover["timers"]
    assert ms == 5000
    later()
    assert handover["written"] == [[str(handover["raw"])]]


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_with_photolab_closed_it_is_written_at_once(handover, monkeypatch, platform):
    monkeypatch.setattr(v.sys, "platform", platform)
    handover["running"] = False
    v.handover_around_launch(handover["raw"])
    assert len(handover["written"]) == 1 and handover["timers"] == []
