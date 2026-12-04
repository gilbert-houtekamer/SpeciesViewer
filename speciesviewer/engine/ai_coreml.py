"""BioCLIP on the Mac's graphics chip, prepared once, inside SpeciesViewer.

ONE JOB: have BioCLIP's GPU version ready on a Mac, preparing it the first time
the AI needs the species names, and say whether it is ready.

Why (2026-12-03, MacBoy, Apple M5): with its batch size fixed at 1, the 32-bit
BioCLIP runs on CoreML's GPU in 48 ms a picture instead of 165 ms on the CPU —
the same vectors and names (20 of 20 master pictures). With an open batch size
CoreML crashes on it. CoreML needs ~3 minutes to compile it, once; the compiled
model is kept (0.4 s to load afterwards).

How (2026-12-04): the first AI run that needs the names prepares it on the AI's
own thread — batch-1 copy, compile, the answer checked against the CPU's, a
`.ready` marker — while the AI window says it is getting the names ready, only
the first time. No helper process: the packaged app had none to start, and
macOS keeps a compiled model per program, so compiling where it is used avoids
compiling it twice. A `.preparing` marker stands for the minutes of compiling:
found at the next preparation, SpeciesViewer stopped during it (a crash, or
quit) and the GPU version is given up (`.failed`), never tried in a loop.

INVARIANT: optional and never in the way of the result: any failure means the
CPU, as before, and is not tried again until the model file changes. Only on a
Mac; the downloaded files are never touched.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import threading
import time
from pathlib import Path

logger = logging.getLogger("speciesviewer")

MIN_COSINE = 0.999          # GPU vs CPU answer on the same input
_PREPARING_HERE = threading.Lock()


def wanted() -> bool:
    """The GPU version is for a Mac (source or packaged app)."""
    return sys.platform == "darwin"


def _ai_dir() -> Path:
    from engine.ai_models import ai_dir
    return ai_dir()


def b1_path() -> Path:
    """bioclip2_image_fp32_b1.onnx, beside the downloaded model."""
    from engine import ai_fp32
    from engine.ai_models import CLIP_IMAGE_FILE
    wide = ai_fp32.fp32_path(_ai_dir() / CLIP_IMAGE_FILE)
    return wide.with_name(wide.stem + "_b1" + wide.suffix)


def _key(path: Path) -> str:
    st = path.stat()
    return f"{path.stem}-{st.st_size}-{int(st.st_mtime)}"


def cache_dir(path: Path) -> Path:
    """CoreML's compile cache for *path*: one folder per file version (size and
    date), so a new file never meets an old compiled model. Older folders and
    markers of the same file are cleared."""
    root = _ai_dir() / "coreml-cache"
    key = _key(path)
    try:
        for old in root.glob(f"{path.stem}-*"):
            if old.name.split(".")[0] != key:
                if old.is_dir():
                    shutil.rmtree(old, ignore_errors=True)
                else:
                    old.unlink(missing_ok=True)
        (root / key).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return root / key


def _marker(path: Path, kind: str) -> Path:
    return _ai_dir() / "coreml-cache" / f"{_key(path)}.{kind}"


def _b1_fresh(b1: Path, wide: Path) -> bool:
    try:
        return b1.stat().st_mtime >= wide.stat().st_mtime
    except OSError:
        return False


def state() -> str:
    """'ready', 'failed', 'preparing' (begun, not finished), or '' (not
    prepared for the current model yet)."""
    from engine import ai_fp32
    from engine.ai_models import CLIP_IMAGE_FILE
    b1 = b1_path()
    wide = ai_fp32.fp32_path(_ai_dir() / CLIP_IMAGE_FILE)
    if not _b1_fresh(b1, wide):
        return ""
    for kind in ("ready", "failed", "preparing"):
        if _marker(b1, kind).exists():
            return kind
    return ""


def ready_model() -> Path | None:
    """The batch-1 model when it is ready for the GPU, else None."""
    if not wanted():
        return None
    try:
        return b1_path() if state() == "ready" else None
    except Exception:
        return None


def gpu_providers(path: Path) -> list:
    return [("CoreMLExecutionProvider",
             {"ModelFormat": "MLProgram", "MLComputeUnits": "CPUAndGPU",
              "ModelCacheDirectory": str(cache_dir(path))}),
            "CPUExecutionProvider"]


def static_batch(src: Path, dst: Path) -> None:
    """Write *src* with its batch size fixed at 1 to *dst* (via .part)."""
    import onnx
    m = onnx.load(str(src))
    for vi in list(m.graph.input) + list(m.graph.output):
        dim = vi.type.tensor_type.shape.dim[0]
        dim.ClearField("dim_param")
        dim.dim_value = 1
    del m.graph.value_info[:]
    m = onnx.shape_inference.infer_shapes(m)
    part = Path(str(dst) + ".part")
    onnx.save(m, str(part))
    os.replace(part, dst)


def mark_failed(why: str) -> None:
    try:
        b1 = b1_path()
        if b1.exists():
            _marker(b1, "failed").write_text(why[-2000:], encoding="utf-8")
    except OSError:
        pass


def _unmark(b1: Path, kind: str) -> None:
    try:
        _marker(b1, kind).unlink(missing_ok=True)
    except OSError:
        pass


def _prepare() -> bool:
    """Copy, compile, check, mark — here, now (~3 minutes). True = ready."""
    import numpy as np
    import onnxruntime as ort
    from engine import ai_fp32
    from engine.ai_models import CLIP_IMAGE_FILE
    fp16 = _ai_dir() / CLIP_IMAGE_FILE
    wide = ai_fp32.for_this_machine(fp16)
    if wide == fp16:
        logger.info("AI models: species names stay on the processor (no 32-bit copy)")
        return False
    b1 = b1_path()
    if not _b1_fresh(b1, wide):
        static_batch(wide, b1)
    cache_dir(b1)
    _marker(b1, "preparing").write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
    logger.info("AI models: getting the species names ready for this Mac's graphics "
                "chip — only the first time, about 3 minutes")
    try:
        opt = ort.SessionOptions()
        opt.log_severity_level = 3
        opt.enable_mem_pattern = False
        t = time.time()
        gpu = ort.InferenceSession(str(b1), opt, providers=gpu_providers(b1))
        seconds = time.time() - t
        if gpu.get_providers()[0] != "CoreMLExecutionProvider":
            mark_failed("CoreML did not take the model")
            return False
        x = np.random.default_rng(1).random((1, 3, 224, 224), np.float32)
        a = gpu.run(None, {"image": x})[0][0]
        cpu = ort.InferenceSession(str(wide), opt, providers=["CPUExecutionProvider"])
        b = cpu.run(None, {"image": x})[0][0]
        cos = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
        if not cos >= MIN_COSINE:
            mark_failed(f"the graphics gave another answer (cosine {cos:.4f})")
            logger.info(f"AI models: species names stay on the processor (the "
                        f"graphics chip answered differently, cosine {cos:.4f})")
            return False
        _marker(b1, "ready").write_text(
            json.dumps({"compile_seconds": round(seconds), "cosine": round(cos, 5)}),
            encoding="utf-8")
        logger.info(f"AI models: species names ready on this Mac's graphics chip "
                    f"(compiled in {seconds:.0f} s)")
        return True
    finally:
        _unmark(b1, "preparing")


def ensure_ready() -> Path | None:
    """The GPU model — prepared now when it never was (the first AI run on this
    Mac, ~3 minutes). None = the names run on the CPU."""
    if not wanted():
        return None
    try:
        with _PREPARING_HERE:              # one preparation at a time, in this process
            st = state()
            if st == "ready":
                return b1_path()
            if st == "failed":
                return None
            if st == "preparing":          # left by a SpeciesViewer that stopped during it
                mark_failed("SpeciesViewer stopped while preparing it")
                _unmark(b1_path(), "preparing")
                logger.info("AI models: species names stay on the processor — "
                            "SpeciesViewer stopped while getting them ready for the "
                            "graphics chip last time")
                return None
            return b1_path() if _prepare() else None
    except Exception as e:
        mark_failed(f"{type(e).__name__}: {e}")
        logger.info(f"AI models: species names stay on the processor ({e})")
        return None
