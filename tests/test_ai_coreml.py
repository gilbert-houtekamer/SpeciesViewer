"""BioCLIP's GPU version on a Mac (engine/ai_coreml.py): the batch-1 copy gives
the same answer, the ready/failed markers belong to one version of the file,
it is prepared at first use only when never tried, a preparation cut short is
given up (no loop), and nothing happens off the Mac. CoreML itself is not run."""
import os

import numpy as np
import pytest

from engine import ai_coreml, ai_fp32
from engine.ai_models import CLIP_IMAGE_FILE

onnx = pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")


def _tiny_model(path):
    """image [n, 3] → image * w → vector [n, 3], with an open batch size n."""
    from onnx import TensorProto, helper, numpy_helper
    w = numpy_helper.from_array(np.array([0.5, -1.25, 2.0], np.float32), "w")
    g = helper.make_graph(
        [helper.make_node("Mul", ["image", "w"], ["vector"])], "tiny",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, ["n", 3])],
        [helper.make_tensor_value_info("vector", TensorProto.FLOAT, ["n", 3])], [w])
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    onnx.save(m, str(path))


@pytest.fixture
def ai(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_coreml, "_ai_dir", lambda: tmp_path)
    wide = ai_fp32.fp32_path(tmp_path / CLIP_IMAGE_FILE)
    _tiny_model(wide)
    return tmp_path, wide


def test_the_batch_1_copy_gives_the_same_answer(ai):
    _, wide = ai
    b1 = ai_coreml.b1_path()
    assert b1.name == "bioclip2_image_fp32_b1.onnx"
    ai_coreml.static_batch(wide, b1)
    x = np.array([[1.0, 2.0, 3.0]], np.float32)
    run = lambda p: ort.InferenceSession(str(p), providers=["CPUExecutionProvider"]) \
        .run(None, {"image": x})[0]
    assert np.allclose(run(wide), run(b1))
    dim = onnx.load(str(b1)).graph.input[0].type.tensor_type.shape.dim[0]
    assert dim.dim_value == 1


def test_ready_and_failed_belong_to_one_version_of_the_file(ai, monkeypatch):
    _, wide = ai
    monkeypatch.setattr(ai_coreml, "wanted", lambda: True)
    assert ai_coreml.state() == "" and ai_coreml.ready_model() is None
    b1 = ai_coreml.b1_path()
    ai_coreml.static_batch(wide, b1)
    ai_coreml.cache_dir(b1)
    assert ai_coreml.state() == ""
    ai_coreml._marker(b1, "ready").write_text("{}")
    assert ai_coreml.state() == "ready" and ai_coreml.ready_model() == b1
    older = wide.stat().st_mtime - 10              # a newer 32-bit model arrived
    os.utime(b1, (older, older))
    assert ai_coreml.state() == "" and ai_coreml.ready_model() is None


def test_a_failure_is_not_tried_again(ai, monkeypatch):
    _, wide = ai
    b1 = ai_coreml.b1_path()
    ai_coreml.static_batch(wide, b1)
    ai_coreml.cache_dir(b1)
    ai_coreml.mark_failed("crashed")
    assert ai_coreml.state() == "failed"
    monkeypatch.setattr(ai_coreml, "wanted", lambda: True)
    assert ai_coreml.ready_model() is None
    monkeypatch.setattr(ai_coreml, "_prepare", lambda: pytest.fail("tried again"))
    assert ai_coreml.ensure_ready() is None


def test_a_new_file_version_clears_the_old_cache(ai):
    _, wide = ai
    b1 = ai_coreml.b1_path()
    ai_coreml.static_batch(wide, b1)
    first = ai_coreml.cache_dir(b1)
    ai_coreml._marker(b1, "ready").write_text("{}")
    later = b1.stat().st_mtime + 10
    os.utime(b1, (later, later))
    second = ai_coreml.cache_dir(b1)
    assert second != first and second.is_dir()
    assert not first.exists()
    assert not list(first.parent.glob("*.ready"))


def test_nothing_starts_off_the_mac(monkeypatch):
    monkeypatch.setattr(ai_coreml, "wanted", lambda: False)
    monkeypatch.setattr(ai_coreml, "_prepare", lambda: pytest.fail("prepared"))
    assert ai_coreml.ensure_ready() is None
    assert ai_coreml.ready_model() is None


def test_ready_is_used_as_it_is(ai, monkeypatch):
    _, wide = ai
    monkeypatch.setattr(ai_coreml, "wanted", lambda: True)
    b1 = ai_coreml.b1_path()
    ai_coreml.static_batch(wide, b1)
    ai_coreml.cache_dir(b1)
    ai_coreml._marker(b1, "ready").write_text("{}")
    monkeypatch.setattr(ai_coreml, "_prepare", lambda: pytest.fail("prepared again"))
    assert ai_coreml.ensure_ready() == b1


def test_never_tried_is_prepared_at_first_use(ai, monkeypatch):
    monkeypatch.setattr(ai_coreml, "wanted", lambda: True)
    calls = []
    monkeypatch.setattr(ai_coreml, "_prepare", lambda: calls.append(1) or True)
    assert ai_coreml.ensure_ready() == ai_coreml.b1_path()
    assert calls == [1]


def test_a_preparation_cut_short_is_given_up(ai, monkeypatch):
    _, wide = ai
    monkeypatch.setattr(ai_coreml, "wanted", lambda: True)
    b1 = ai_coreml.b1_path()
    ai_coreml.static_batch(wide, b1)
    ai_coreml.cache_dir(b1)
    ai_coreml._marker(b1, "preparing").write_text("2026-12-04 17:00")   # SV stopped
    monkeypatch.setattr(ai_coreml, "_prepare", lambda: pytest.fail("tried again"))
    assert ai_coreml.ensure_ready() is None
    assert ai_coreml.state() == "failed"
