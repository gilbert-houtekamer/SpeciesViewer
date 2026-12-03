"""The Mac's 32-bit copy of a 16-bit AI model (engine/ai_fp32.py): same answers,
made once, remade after a new download, and never in the way when it fails."""
import os

import numpy as np
import pytest

from engine import ai_fp32

onnx = pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")


def _tiny_fp16_model(path):
    """image (fp32) → Cast fp16 → + w (fp16) → Cast fp32 — how the real models look."""
    from onnx import TensorProto, helper, numpy_helper
    w = numpy_helper.from_array(np.array([0.5, -1.25, 2.0], np.float16), "w")
    g = helper.make_graph(
        [helper.make_node("Cast", ["image"], ["h"], to=TensorProto.FLOAT16),
         helper.make_node("Add", ["h", "w"], ["s"]),
         helper.make_node("Cast", ["s"], ["out"], to=TensorProto.FLOAT)],
        "tiny",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, [3])],
        [helper.make_tensor_value_info("out", TensorProto.FLOAT, [3])],
        [w])
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    onnx.save(m, str(path))


def _run(path):
    s = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return s.run(None, {"image": np.array([1.0, 2.0, 3.0], np.float32)})[0]


def test_the_copy_gives_the_same_answer_with_no_16_bit_left(tmp_path):
    src = tmp_path / "model_fp16.onnx"
    _tiny_fp16_model(src)
    dst = ai_fp32.fp32_path(src)
    assert dst.name == "model_fp32.onnx"
    ai_fp32.widen(src, dst)
    assert np.allclose(_run(src), _run(dst))
    m = onnx.load(str(dst))
    assert all(t.data_type != onnx.TensorProto.FLOAT16 for t in m.graph.initializer)
    assert not (tmp_path / "model_fp32.onnx.part").exists()


def test_made_once_and_remade_after_a_new_download(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_fp32, "wanted", lambda: True)
    src = tmp_path / "model_fp16.onnx"
    _tiny_fp16_model(src)
    got = ai_fp32.for_this_machine(src)
    assert got == ai_fp32.fp32_path(src) and got.exists()
    assert ai_fp32.is_fresh(src)
    older = src.stat().st_mtime - 10               # a new 16-bit file arrived
    os.utime(got, (older, older))                  # after the copy was made
    assert not ai_fp32.is_fresh(src)
    assert ai_fp32.for_this_machine(src) == got and ai_fp32.is_fresh(src)


def test_a_failure_falls_back_to_the_16_bit_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_fp32, "wanted", lambda: True)
    src = tmp_path / "model_fp16.onnx"
    src.write_bytes(b"not a model")
    assert ai_fp32.for_this_machine(src) == src
    assert not ai_fp32.fp32_path(src).exists()
    assert not (tmp_path / "model_fp32.onnx.part").exists()


def test_windows_keeps_the_16_bit_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_fp32, "wanted", lambda: False)
    src = tmp_path / "model_fp16.onnx"
    _tiny_fp16_model(src)
    assert ai_fp32.for_this_machine(src) == src
    assert not ai_fp32.fp32_path(src).exists()
