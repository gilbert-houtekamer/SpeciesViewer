"""The Sharpness tab on a picture still on its card: measured on the kept
preview, with the AF point the catalogue read from the RAW (2026-12-16)."""
from PyQt6.QtWidgets import QApplication

_APP = QApplication.instance() or QApplication([])


def test_a_given_af_point_is_used_not_read_again(tmp_path, monkeypatch):
    from PIL import Image
    from engine import af_point
    from gui import sharpness_view
    prev = tmp_path / "na300006.jpg"
    Image.new("RGB", (320, 240), (120, 140, 90)).save(prev)
    monkeypatch.setattr(af_point, "read",
                        lambda paths: (_ for _ in ()).throw(AssertionError("read")))
    given = {"box": (0.4, 0.4, 0.1, 0.1), "found": None, "in_focus": [], "name": "",
             "estimated": False, "model": "OM-1MarkII", "native": 0}
    t = sharpness_view._Load(1, prev, alive=lambda: False, af=given)
    got = []
    t.done.connect(lambda gen, res: got.append(res))
    t.run()                                      # in this thread: no AI (not alive)
    assert got and "error" not in got[0]
    assert got[0]["af"] is given
