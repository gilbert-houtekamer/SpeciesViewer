"""Full-resolution (1:1) decode + cache for the culling 100% view.

The embedded RAW preview is only ~3200x2400, so true pixel-level sharpness — the
whole point of the 100% view — needs the full sensor (e.g. 5220x3912). That means
decoding the RAW with rawpy (libraw), ~1s/file. Results are cached as full-res
JPEGs in the per-user app cache (NEVER in the data tree, same rule as the preview
cache), so the cost is paid once and later viewing is instant.

Callers skip Blue/Purple-labelled pictures (already-rejected) before asking for a
decode, and run batches on a worker thread (a group of 400 ≈ a coffee break).
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("speciesviewer")


# ── Decode quality ────────────────────────────────────────────────────────────
# Configure via Settings → Image Processing.  Defaults (when no config exists)
# use the "Fast, basic" preset: DHT, FBDD Off, no post-denoise (~1 s/photo).
#
# NOTE: noise_thr (rawpy wavelet denoising) is intentionally absent.  It is
# broken with DHT and AAHD in LibRaw 0.22 — the combination produces a 2× green
# channel bias.  Post-decode OpenCV NL-means (below) is used instead.

def _read_fullres_config() -> dict:
    try:
        from utils.config import _config
        sec = "fullres"
        return {
            "algorithm":   _config.get       (sec, "algorithm",   fallback="DHT"),
            "fbdd":        _config.get       (sec, "fbdd",        fallback="Off"),
            "bright":      _config.getfloat  (sec, "bright",      fallback=1.0),
            "auto_bright": _config.getboolean(sec, "auto_bright", fallback=True),
            "scale":       _config.getint    (sec, "scale",       fallback=80),
            "denoise":     _config.get       (sec, "denoise",     fallback="Off"),
            "denoise_h":   _config.getint    (sec, "denoise_h",   fallback=3),
            "denoise_hc":  _config.getint    (sec, "denoise_hc",  fallback=3),
        }
    except Exception:
        return {"algorithm": "DHT", "fbdd": "Off", "bright": 1.0,
                "auto_bright": True, "scale": 80,
                "denoise": "Off", "denoise_h": 3, "denoise_hc": 3}


def _postprocess_params():
    """rawpy.postprocess kwargs from the Image Processing settings."""
    import rawpy
    cfg = _read_fullres_config()
    return dict(
        use_camera_wb=True,
        output_color=rawpy.ColorSpace.sRGB,
        no_auto_bright=not cfg["auto_bright"],
        bright=cfg["bright"],
        median_filter_passes=0,
        demosaic_algorithm=getattr(rawpy.DemosaicAlgorithm, cfg["algorithm"],
                                   rawpy.DemosaicAlgorithm.DHT),
        fbdd_noise_reduction=getattr(rawpy.FBDDNoiseReductionMode, cfg["fbdd"],
                                     rawpy.FBDDNoiseReductionMode.Off),
    )


def _apply_scale(rgb):
    """Downscale the decoded image to the configured percentage (default 80%).
    Decoding/denoising the result at <100% is both faster and visibly cleaner —
    the demosaic and noise-reduction algorithms cope better with a slight
    downsample than with the full sensor grid."""
    try:
        from utils.config import _config
        scale = _config.getint("fullres", "scale", fallback=80)
        if scale and scale != 100:
            import cv2
            h, w = rgb.shape[:2]
            nw, nh = max(1, round(w * scale / 100)), max(1, round(h * scale / 100))
            return cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)
    except Exception as e:
        logger.debug(f"Full-res scale skipped: {e}")
    return rgb


def _apply_denoise(rgb):
    """Apply post-decode OpenCV NL-means if configured; returns rgb (may be a new array)."""
    try:
        from utils.config import _config
        if _config.get("fullres", "denoise", fallback="Off") == "OpenCV NL":
            import cv2
            import numpy as np
            h  = _config.getint("fullres", "denoise_h",  fallback=3)
            hc = _config.getint("fullres", "denoise_hc", fallback=3)
            return cv2.fastNlMeansDenoisingColored(
                np.ascontiguousarray(rgb), None, float(h), float(hc), 7, 21)
    except Exception as e:
        logger.debug(f"Full-res denoise skipped: {e}")
    return rgb


def fullres_cache_dir() -> Path:
    """Per-user cache directory for full-res JPEGs (never in the data tree)."""
    from utils.cache_paths import cache_root
    return cache_root("fullres")


def fullres_cache_path(raw_path, cache_root) -> Path:
    """Where the cached full-res JPEG for `raw_path` lives."""
    return Path(cache_root) / (Path(raw_path).stem + ".fullres.jpg")


def fullres_cache_stats():
    """(file_count, total_bytes) for the full-res cache."""
    d = fullres_cache_dir()
    count = total = 0
    if d.is_dir():
        for f in d.glob("*.fullres.jpg"):
            try:
                total += f.stat().st_size
                count += 1
            except OSError:
                pass
    return count, total


def clear_fullres_cache() -> int:
    """Delete all cached full-res JPEGs. Returns how many files were removed."""
    d = fullres_cache_dir()
    if not d.is_dir():
        return 0
    n = 0
    for f in d.glob("*.fullres.jpg"):
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    logger.info(f"Cleared {n} full-resolution cache file(s) from {d}.")
    return n


# ── Preview cache helpers (AppData/SpeciesViewer/preview_cache/) ──────────────

def preview_cache_root() -> Path:
    from utils.cache_paths import cache_root
    return cache_root("preview")


def preview_cache_stats() -> tuple[int, int]:
    """(file_count, total_bytes) for the preview cache."""
    d = preview_cache_root()
    count = total = 0
    if d.is_dir():
        for f in d.rglob("*.jpg"):
            try:
                total += f.stat().st_size
                count += 1
            except OSError:
                pass
    return count, total


def clear_preview_cache() -> int:
    """Delete the entire preview cache tree. Returns approximate file count."""
    import shutil
    from utils.preview_cache import forget
    d = preview_cache_root()
    if not d.is_dir():
        return 0
    count, _ = preview_cache_stats()
    shutil.rmtree(d, ignore_errors=True)
    forget()      # the folders will be recreated — they must be re-marked too
    logger.info(f"Cleared ~{count} preview cache file(s) from {d}.")
    return count


# A full embedded preview is ~1 MB (typically 1600px+); the small ThumbnailImage
# fallback is ~6-8 KB (160x120). Anything under this threshold is a degraded
# entry — either a stale fallback written when a concurrent exiftool returned an
# empty preview (the old grid bug), or a genuinely preview-less RAW. Either way
# deleting it is safe: it just forces a re-extract, which now reliably yields the
# full preview (or the same small thumbnail for the rare preview-less file).
_SMALL_PREVIEW_BYTES = 50_000


def small_preview_stats() -> tuple[int, int]:
    """(file_count, total_bytes) of cached previews below the low-res threshold."""
    d = preview_cache_root()
    count = total = 0
    if d.is_dir():
        for f in d.rglob("*.jpg"):
            try:
                sz = f.stat().st_size
            except OSError:
                continue
            if sz < _SMALL_PREVIEW_BYTES:
                total += sz
                count += 1
    return count, total


def purge_small_previews() -> int:
    """Delete only the low-res preview entries (< ~50 KB), leaving the good
    full-size previews in place. Returns the number removed.

    Unlike clear_preview_cache (which nukes everything and forces a slow
    re-extract of the whole master), this targets just the degraded thumbnails,
    so the next view re-extracts only those at full resolution."""
    d = preview_cache_root()
    if not d.is_dir():
        return 0
    removed = 0
    for f in d.rglob("*.jpg"):
        try:
            if f.stat().st_size < _SMALL_PREVIEW_BYTES:
                f.unlink()
                removed += 1
        except OSError:
            pass
    logger.info(f"Removed {removed} low-res preview cache file(s) from {d}.")
    return removed


def raw_label() -> str:
    """"RAW 80%": the decoded RAW at the configured size — the Editor's tab, and the
    grids' "Preload RAW 80%" that prepares it."""
    try:
        from utils.config import _config
        return f"RAW {_config.getint('fullres', 'scale', fallback=80)}%"
    except Exception:
        return "RAW 100%"


PRELOAD_TIP = ("Decode these RAWs now, so that the Editor's RAW tab opens at once "
               "for each of them. Blue and purple pictures are skipped.")


def run_fullres_batch(parent, raw_paths, cache_root=None):
    """Decode a list of RAWs into the full-res cache on a worker thread, behind a
    modal progress dialog with Stop. Already-cached files are quick no-ops, so
    re-running is cheap. (Select a few hundred, start it, go for coffee.)"""
    from PyQt6.QtCore import Qt, QThread, QObject, pyqtSignal
    from PyQt6.QtWidgets import QProgressDialog

    raws = [str(r) for r in raw_paths if r]
    if not raws:
        return
    cache_root = str(cache_root or fullres_cache_dir())

    class _Worker(QObject):
        progress = pyqtSignal(int, str)
        finished = pyqtSignal(int)

        def __init__(self):
            super().__init__()
            self._cancel = False

        def cancel(self):
            self._cancel = True

        def run(self):
            done = 0
            for i, r in enumerate(raws, 1):
                if self._cancel:
                    break
                self.progress.emit(i, Path(r).name)
                if ensure_fullres_jpeg(r, cache_root):
                    done += 1
            self.finished.emit(done)

    from gui.wait_picture import picture_text, stop_with

    def words(i, name):
        return picture_text("orchid", "Bringing out the finest detail of your pictures…",
                            below=f"{i} of {len(raws)}: {name}" if name else "")
    dlg = QProgressDialog(words(0, ""),
                          "Stop", 0, len(raws), parent)
    dlg.setWindowTitle(f"Preload {raw_label()}")
    dlg.setAutoClose(False)        # the last one is still being decoded at 360 of 360
    dlg.setAutoReset(False)
    dlg.setMinimumDuration(0)
    dlg.setWindowModality(Qt.WindowModality.WindowModal)
    thread = QThread(parent)
    worker = _Worker()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.progress.connect(lambda i, name: (dlg.setValue(i),
                                             dlg.setLabelText(words(i, name))))
    stop_with(dlg, worker.cancel)

    def on_finished(done):
        thread.quit()
        thread.wait()
        dlg.close()
        logger.info(f"Preload {raw_label()}: {done} of {len(raws)} pictures ready"
                    + (", stopped." if worker._cancel and done < len(raws) else "."))

    worker.finished.connect(on_finished)
    dlg._thread, dlg._worker = thread, worker  # keep alive until done
    thread.start()
    dlg.exec()


# ── The macOS decoder ─────────────────────────────────────────────────────────
# On a Mac, Apple's own RAW decoder (the one Preview and Photos use), through
# the system's `sips` command. Measured 2026-12-04 on OM-1 pictures with the
# "Fast with denoise" settings: 0.8 s against LibRaw's 3.2 s, the look close to
# the camera JPEG (LibRaw's auto brightness lifted and flattened it), the fine
# feather pattern kept. It also reads Nikon's High Efficiency NEF, which LibRaw
# cannot (TicoRAW). sips writes Display P3 unless told otherwise: --matchTo sRGB.

_SRGB_PROFILE = "/System/Library/ColorSync/Profiles/sRGB Profile.icc"


def decoder() -> str:
    """'macos' or 'libraw'. On a Mac the default is macOS; elsewhere LibRaw."""
    import sys
    if sys.platform != "darwin":
        return "libraw"
    try:
        from utils.config import _config
        v = _config.get("fullres", "decoder", fallback="macos").strip().lower()
    except Exception:
        v = "macos"
    return v if v in ("macos", "libraw") else "macos"


def _decode_macos(raw_path: Path):
    """The RAW decoded by macOS as an sRGB uint8 array, upright; None if not."""
    import subprocess
    import sys
    import tempfile
    if sys.platform != "darwin":
        return None
    try:
        import numpy as np
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix="sv-decode-") as tmp:
            tif = Path(tmp) / "decoded.tif"
            r = subprocess.run(["sips", "-s", "format", "tiff", "--matchTo", _SRGB_PROFILE,
                                str(raw_path), "--out", str(tif)],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not tif.exists():
                logger.debug(f"macOS decode refused {raw_path.name}: {r.stderr.strip()[:200]}")
                return None
            with Image.open(tif) as im:
                return np.asarray(im.convert("RGB")).copy()
    except Exception as e:
        logger.debug(f"macOS decode failed for {raw_path.name}: {e}")
        return None


def _decode_libraw(raw_path: Path):
    """The RAW decoded by LibRaw with the Decode Quality settings, denoised."""
    import rawpy
    with rawpy.imread(str(raw_path)) as raw:
        rgb = raw.postprocess(**_postprocess_params())
    return _apply_denoise(_apply_scale(rgb))


def ensure_fullres_jpeg(raw_path, cache_root, quality=90):
    """Return a cached full-res JPEG Path for `raw_path`, decoding the RAW once
    if not already cached — by macOS or LibRaw (decoder()), the other one when
    the chosen one cannot read the file (a High Efficiency NEF: LibRaw cannot,
    macOS can). Returns None on failure (missing file, no decoder could)."""
    raw_path = Path(raw_path)
    out = fullres_cache_path(raw_path, cache_root)
    if out.exists():
        return out
    if not raw_path.exists():
        return None
    from PIL import Image
    rgb, how, first_error = None, "", None
    order = ("macos", "libraw") if decoder() == "macos" else ("libraw", "macos")
    for name in order:
        try:
            if name == "macos":
                rgb = _decode_macos(raw_path)
                if rgb is not None:
                    rgb = _apply_scale(rgb)        # same scale; LibRaw's denoise not
            else:
                rgb = _decode_libraw(raw_path)
        except Exception as e:
            first_error = first_error or e
            rgb = None
        if rgb is not None:
            how = name
            break
    if rgb is None:
        logger.warning(f"Full-res decode failed for {raw_path.name}: "
                       f"{first_error or 'no decoder could read it'}")
        return None
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb).save(str(out), "JPEG", quality=quality)
    except Exception as e:
        logger.warning(f"Full-res save failed for {raw_path.name}: {e}")
        return None
    if how != order[0]:
        logger.info(f"Full resolution: {raw_path.name} decoded by "
                    f"{'macOS' if how == 'macos' else 'LibRaw'} (the other could not)")
    return out


def camera_jpeg_instead(raw_path) -> bytes | None:
    """The camera's own JPEG from inside the RAW, for the RAW tab when no decoder
    on this computer reads the file; None when the RAW carries none.

    Who needs it: a Nikon High Efficiency NEF on Windows (LibRaw cannot read
    TicoRAW: Z 8, Z 9, Z50II), and any camera newer than the LibRaw that ships
    with the program — for months after a body comes out, LibRaw does not know
    it. Nikon, Canon, Sony and Panasonic embed a full-size JPEG, so the sharpness
    can still be judged; the caller says it is the camera's picture, not a decode.

    Nothing is cached: the extract is ~40 ms, and a cached copy would hide the
    real decode once LibRaw learns the camera."""
    from gui.preview_extract import extract_preview_bytes
    raw_path = Path(raw_path)
    if not raw_path.exists():
        return None
    data = extract_preview_bytes(raw_path)
    if data:
        logger.info(f"Full resolution: {raw_path.name} could not be decoded on this "
                    f"computer — showing the camera's own JPEG instead")
    return data
