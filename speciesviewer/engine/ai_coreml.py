"""BioCLIP on the Mac's graphics, prepared in the background.

ONE JOB: make BioCLIP's GPU version on a Mac ready, without anyone waiting for
it, and say when it is ready.

Why (2026-12-03, MacBoy, Apple M5): with its batch size fixed at 1, the 32-bit
BioCLIP runs on CoreML's GPU in 48 ms a picture instead of 165 ms on the CPU —
the same vectors and names (20 of 20 master pictures). With an open batch size
CoreML crashes on it. But CoreML needs ~3 minutes to compile it, once; the
compiled model is kept in a cache folder (0.4 s to load afterwards).

How: a separate process (low priority) writes the batch-1 copy, compiles it,
checks its answer against the CPU's and leaves a `.ready` marker. A separate
process, so the 3 minutes cannot freeze the window and an Apple-side crash
(seen with the open batch size) cannot take SpeciesViewer down. A process that
fails or crashes leaves a `.failed` marker: not tried again until the model
file changes. Until it is ready, BioCLIP runs on the CPU, as before.

INVARIANT: optional and never in the way. Only on macOS run from source (a
packaged app has no Python to start the process with); the downloaded files
are never touched; any failure means the CPU, as before.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

logger = logging.getLogger("speciesviewer")

SV_DIR = Path(__file__).resolve().parents[1]
MIN_COSINE = 0.999          # GPU vs CPU answer on the same input
_thread: threading.Thread | None = None


def wanted() -> bool:
    """Use the GPU version on a Mac, also in the packaged app (2026-12-04: the
    app ran BioCLIP on the processor though the GPU version was ready)."""
    return sys.platform == "darwin"


def can_prepare() -> bool:
    """Preparing runs a Python helper (_run_helper), which a packaged app
    cannot start: there the GPU version must have been prepared already."""
    return wanted() and not getattr(sys, "frozen", False)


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
    """'ready', 'failed', or '' (not prepared for the current model yet)."""
    from engine import ai_fp32
    from engine.ai_models import CLIP_IMAGE_FILE
    b1 = b1_path()
    wide = ai_fp32.fp32_path(_ai_dir() / CLIP_IMAGE_FILE)
    if not _b1_fresh(b1, wide):
        return ""
    for kind in ("ready", "failed"):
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


def prepare_now() -> int:
    """In the helper process: copy, compile, check, mark. 0 = ready."""
    import time
    import numpy as np
    import onnxruntime as ort
    from engine import ai_fp32
    from engine.ai_models import CLIP_IMAGE_FILE
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass
    fp16 = _ai_dir() / CLIP_IMAGE_FILE
    wide = ai_fp32.for_this_machine(fp16)
    if wide == fp16:
        print("no 32-bit copy", file=sys.stderr)
        return 2
    b1 = b1_path()
    if not _b1_fresh(b1, wide):
        static_batch(wide, b1)
    opt = ort.SessionOptions()
    opt.log_severity_level = 3
    opt.enable_mem_pattern = False
    t = time.time()
    gpu = ort.InferenceSession(str(b1), opt, providers=gpu_providers(b1))
    seconds = time.time() - t
    if gpu.get_providers()[0] != "CoreMLExecutionProvider":
        mark_failed("CoreML did not take the model")
        return 1
    x = np.random.default_rng(1).random((1, 3, 224, 224), np.float32)
    a = gpu.run(None, {"image": x})[0][0]
    cpu = ort.InferenceSession(str(wide), opt, providers=["CPUExecutionProvider"])
    b = cpu.run(None, {"image": x})[0][0]
    cos = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
    if not cos >= MIN_COSINE:
        mark_failed(f"the graphics gave another answer (cosine {cos:.4f})")
        return 1
    _marker(b1, "ready").write_text(
        json.dumps({"compile_seconds": round(seconds), "cosine": round(cos, 5)}),
        encoding="utf-8")
    return 0


def _run_helper() -> None:
    code = (f"import sys; sys.path.insert(0, {str(SV_DIR)!r}); "
            f"from engine import ai_coreml; sys.exit(ai_coreml.prepare_now())")
    try:
        r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                           text=True, timeout=1800)
        ok, err = r.returncode == 0, (r.stderr or "").strip()
    except Exception as e:                       # timeout, cannot start
        ok, err = False, f"{type(e).__name__}: {e}"
    if ok and state() == "ready":
        logger.info("AI models: species names are ready to run on this Mac's "
                    "graphics — used from the next start of SpeciesViewer")
        return
    if state() != "failed":
        mark_failed(err or "the helper ended without a result")
    tail = err.splitlines()[-1] if err else "no message"
    logger.info(f"AI models: species names stay on the processor ({tail[:200]})")


def prepare_in_background() -> bool:
    """Start the helper unless there is nothing to do. True = started."""
    global _thread
    if not can_prepare() or (_thread is not None and _thread.is_alive()):
        return False
    try:
        from engine import ai_models
        if not ai_models.available() or state():
            return False
    except Exception:
        return False
    logger.info("AI models: preparing species names for this Mac's graphics, "
                "in the background (a few minutes, once)")
    _thread = threading.Thread(target=_run_helper, name="ai-coreml", daemon=True)
    _thread.start()
    return True
