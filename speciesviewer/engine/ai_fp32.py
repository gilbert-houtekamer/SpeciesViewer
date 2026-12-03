"""A 32-bit copy of a 16-bit AI model, for the Mac.

ONE JOB: next to `<name>_fp16.onnx` write `<name>_fp32.onnx` (the same model
with its weights widened to 32 bit) and say which of the two to load.

Why (2026-12-03, MacBoy, Apple M5): the download is 16 bit because that is 1.9x
faster on a Windows laptop's graphics. On the Mac it is the slow choice: CoreML
hardly takes the 16-bit models, and 16 bit on the CPU is slow. Measured per
picture: MegaDetector 1,790 ms (16 bit) → 49 ms (32 bit, CoreML); BioCLIP
600 ms → 187 ms (32 bit, CPU). Same boxes, same species.

INVARIANT: optional and never in the way. Only on macOS; the 16-bit file is
never touched; any failure (no `onnx` package, no disk space) logs one line and
the 16-bit model is used as before. A copy older than its 16-bit source (a new
download) is made again.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger("speciesviewer")


def wanted() -> bool:
    return sys.platform == "darwin"


def fp32_path(fp16: Path) -> Path:
    p = Path(fp16)
    return p.with_name(p.name.replace("_fp16", "_fp32"))


def is_fresh(fp16: Path) -> bool:
    dst = fp32_path(fp16)
    try:
        return dst.stat().st_mtime >= Path(fp16).stat().st_mtime
    except OSError:
        return False


def widen(src: Path, dst: Path) -> None:
    """Write *src* with every 16-bit tensor made 32 bit to *dst* (via .part)."""
    import numpy as np
    import onnx
    from onnx import AttributeProto, TensorProto, numpy_helper

    F16, F32 = TensorProto.FLOAT16, TensorProto.FLOAT

    def wide(t):
        return numpy_helper.from_array(numpy_helper.to_array(t).astype(np.float32), t.name)

    def fix(g):
        for i, t in enumerate(g.initializer):
            if t.data_type == F16:
                g.initializer[i].CopyFrom(wide(t))
        for vi in list(g.input) + list(g.output) + list(g.value_info):
            if vi.type.tensor_type.elem_type == F16:
                vi.type.tensor_type.elem_type = F32
        for n in g.node:
            for a in n.attribute:
                if n.op_type == "Cast" and a.name == "to" and a.i == F16:
                    a.i = F32
                elif a.type == AttributeProto.TENSOR and a.t.data_type == F16:
                    a.t.CopyFrom(wide(a.t))
                elif a.type == AttributeProto.GRAPH:
                    fix(a.g)

    m = onnx.load(str(src))
    fix(m.graph)
    part = Path(str(dst) + ".part")
    onnx.save(m, str(part))
    os.replace(part, dst)


def for_this_machine(fp16: Path) -> Path:
    """The file to load: the 32-bit copy on a Mac (made when missing or stale),
    else — and on any failure — the 16-bit file itself."""
    fp16 = Path(fp16)
    if not wanted() or "_fp16" not in fp16.name:
        return fp16
    if is_fresh(fp16):
        return fp32_path(fp16)
    try:
        widen(fp16, fp32_path(fp16))
        logger.info(f"AI models: made the 32-bit copy {fp32_path(fp16).name} for this Mac")
        return fp32_path(fp16)
    except Exception as e:
        logger.info(f"AI models: no 32-bit copy of {fp16.name} ({type(e).__name__}: {e}); "
                    f"using the 16-bit model")
        try:
            Path(str(fp32_path(fp16)) + ".part").unlink(missing_ok=True)
        except OSError:
            pass
        return fp16
