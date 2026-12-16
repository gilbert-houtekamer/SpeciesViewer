"""Load the AI's models in the background, before they are asked for.

ONE JOB: shortly after SpeciesViewer starts, load the animal finder and
BioCLIP (engine.ai_models' shared models) on a helper thread, so the first
AI… , "AI: name a part" or card read with the AI does not wait for them —
tens of seconds from a cold disk, and the window may hang meanwhile.

INVARIANT: only when the models are installed and [ai] preload is not "no";
it loads what ai_models would load anyway (same objects, same locks), so
nothing changes but WHEN. A failure is logged and forgotten: the first real
use loads (and reports) as it always did.
"""
from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger("speciesviewer")

_started = threading.Event()


def wanted() -> bool:
    """[ai] preload = yes (the default) | no."""
    from utils.config import _config
    return _config.get("ai", "preload", fallback="yes").strip().lower() != "no"


def remember(on: bool) -> None:
    from utils.config import set_setting
    set_setting("ai", "preload", "yes" if on else "no")


def _load() -> None:
    t0 = time.time()
    try:
        from engine import ai_models
        if ai_models.missing_files() or not ai_models.runtime_available():
            return                       # not installed: nothing to load
        import engine.day_measure  # noqa: F401  — the code AI… runs, imported once
        ai_models.detector()
        ai_models.bioclip()
        logger.debug(f"AI preload: the models are ready ({time.time() - t0:.0f} s).")
    except Exception as e:
        logger.debug(f"AI preload failed (the first use loads them): {e}")


def start() -> bool:
    """Start the preload once, when wanted and installed. True when started."""
    if _started.is_set() or not wanted():
        return False
    try:
        from engine import ai_models     # light: the heavy parts load on the thread
        if ai_models.missing_files():
            return False
    except Exception:
        return False
    _started.set()
    threading.Thread(target=_load, name="AiPreload", daemon=True).start()
    return True
