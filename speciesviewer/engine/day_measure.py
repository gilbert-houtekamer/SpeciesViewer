"""Measure a batch of pictures for the AI — the heavy part of AI…, on its own.

ONE JOB: for a list of picture dicts of ONE day (in time order) measure what
the AI needs: sharpness per picture (engine.picture_score), the camera's AF
point, the animal in each picture (detected, or followed from the frame before:
engine.day_ai.find_animals), and BioCLIP's vector of the frame each pose is
named from (or, with plants, the whole picture of a pose without an animal).
With names=True those vectors are also turned into names for the region.

Two callers: the culling grid's AI… window (names=True, then decide) and the
card read (names=False: the country is often not known yet while copying — the
tracklog pass comes after — and names are cheap later, from the stored vectors).

INVARIANT: read-only for the pictures. Everything lands in the app-data caches
(engine.picture_score.Cache, engine.ai_measure.AiCache), keyed on path + size +
mtime — so what the card read measured, AI… finds again without looking.
A batch may be part of a day (a long day handed over in pieces): poses cut at
the edge cost at most one extra detector run.
"""
from __future__ import annotations

import io
import logging
import sys
import threading
import time
from pathlib import Path

logger = logging.getLogger("speciesviewer")


def load_upright(src):
    """The upright RGB picture (the camera's embedded JPEG for a RAW)."""
    from PIL import Image, ImageOps
    from engine.picture_score import image_bytes
    data = image_bytes(src)
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")


SLOW_AFTER = 5.0      # seconds before a model's start is called slow


def slow_note(what: str) -> str:
    """What the window says while *what* takes long to start. On a Mac the
    first start of a model in an app is macOS making its own copy for the
    graphics chip: 151 s for the species names in SpeciesViewer.app, with the
    bar standing still at 100 % — it looked hung (2026-12-04)."""
    if sys.platform == "darwin":
        return (f"Preparing {what} for this Mac's graphics chip, so the AI is quick "
                f"from now on. Only this first time: it can take a few minutes")
    return f"Getting {what} ready"


def start_early(fn, name="ai-names-early"):
    """Run fn() on a helper thread now; returns wait(), which blocks until it
    has finished — and runs fn() once more here if it failed there, so an error
    surfaces where it always did. For loading BioCLIP and its names (disk and
    processor) while the detector has the graphics card: 7 s a day on BigBoy,
    14 s on SmallBoy were spent waiting for it after the animals (2026-12-03).

    wait(note) calls note() once when fn is still busy after SLOW_AFTER
    seconds, so the window can say why nothing moves."""
    failed = []

    def run():
        try:
            fn()
        except Exception as e:
            failed.append(e)

    th = threading.Thread(target=run, name=name, daemon=True)
    th.start()

    def wait(note=None):
        th.join(SLOW_AFTER if note else None)
        if th.is_alive():
            note()
            th.join()
        if failed:
            logger.info(f"Day AI: {name} failed on its own thread "
                        f"({failed[0]}); trying once more")
            fn()
    return wait


def measure_day(pics: list[dict], region: str = "", master_root=None, *,
                names: bool = True, aggressive: bool = False,
                progress=None, stopped=lambda: False, clock=None,
                timing: list | None = None) -> dict:
    """Measure `pics` (dicts with src, time, …; sorted by time) in place.
    progress(what, i, n); stopped() → True stops early (returns what is done).
    `timing` gets [(step, seconds)]; `clock` (day_ai.Stopwatch) the detail.
    Returns the animal counts {"detected", "followed", "cached"}."""
    from engine import af_point, ai_measure, ai_models, ai_yardstick, day_ai
    from engine.picture_score import Cache, score_pictures
    progress = progress or (lambda what, i, n: None)
    clock = clock or day_ai.Stopwatch()
    timing = timing if timing is not None else []
    n = len(pics)
    t = [time.time()]

    def took(step):
        now = time.time()
        timing.append((step, now - t[0]))
        t[0] = now

    cache = Cache()
    try:
        score_pictures(pics, cache, cancelled=stopped,
                       progress=lambda i, k: progress("Checking how sharp each picture is", i, k))
    finally:
        cache.close()
    if stopped():
        return {}
    took("sharpness")
    progress("Reading where your camera focused", 0, n)
    af = af_point.read([p["src"] for p in pics])
    # A picture still on its card is measured on its cached preview, which has
    # no camera data: what the catalogue read from the RAW stands in (or, for
    # one catalogued before that, the RAW on the card when the card is in).
    on_card = [p for p in pics if p.get("card_raw") and not p.get("af")]
    if on_card:
        from_card = af_point.read([p["card_raw"] for p in on_card])
        for p in on_card:
            p["af"] = from_card.get(af_point._key(p["card_raw"]))
    for p in pics:
        if p.get("af"):
            af[af_point._key(p["src"])] = p["af"]
    took("cameras")
    progress("Comparing with the sharpest pictures in your master", 0, n)
    yard = ai_yardstick.get(master_root)
    took("yardstick")
    aic = ai_measure.AiCache()
    count: dict = {}
    try:
        def measure_one(p, im, box):
            info = af_point.lookup_info(af, p["src"])
            try:
                p.update(ai_measure.measure(
                    p["src"], im if im is not None else (lambda s=p["src"]: load_upright(s)),
                    p, info.get("model", ""),
                    native=info.get("native") or 0, cache=aic,
                    region=region, master_root=master_root or None,
                    yardstick=yard, name=False, box=box))
            except Exception as e:
                logger.warning(f"Day AI: {p['src'].name}: {e}")
                p.update({"box": None, "names": [], "px": 0, "sharp_pct": 0.0,
                          "ai_failed": True})      # not "no animal": not saved
        with clock.part("starting the detector"):
            start_early(ai_models.detector, "ai-detector")(
                note=lambda: progress(slow_note("the animal finder"), 0, 0))
        # BioCLIP and the names load alongside the animal step (only the file
        # reading overlaps: BioCLIP's session opens under the models' run lock).
        names_loaded = start_early(
            (lambda: ai_measure.prepare_names(region)) if names else ai_models.bioclip)
        count = day_ai.find_animals(
            pics, measure_one, load_upright, aic,
            progress=lambda i, k: progress("Looking for the animals", i, k),
            stopped=stopped, join=aggressive, clock=clock)
        # what each camera's sharpness was judged against (AI… says so)
        models = {af_point.lookup_info(af, p["src"]).get("model", "") for p in pics}
        count["yardstick"] = {m: (yard.source(m) if yard else "none") for m in models if m}
        if stopped():
            return count
        logger.info(f"Day AI: animals detected {count['detected']}, followed "
                    f"{count['followed']}, from earlier {count['cached']}")
        took("animals")
        with clock.part("starting the names (BioCLIP, eBird's list)" if names
                        else "starting BioCLIP"):
            names_loaded(                  # the rest of the wait, if any
                note=lambda: progress(slow_note("the species names"), 0, 0))
        _name_animals(pics, aic, region, master_root, names, aggressive,
                      progress, stopped, clock)
        if stopped():
            return count
        if not names or ai_measure.still_groups(region):
            _name_plants(pics, aic, region, master_root, names, progress, stopped, clock)
    finally:
        aic.close()
    took("names" if names else "vectors")
    return count


def _name_animals(pics, aic, region, master_root, names, aggressive,
                  progress, stopped, clock):
    """One name per pose: only the frame whose name the pose gets. One name per
    series: poses that show the same animal (followed from one into the next)
    share their best frame's name. First every vector (stored), then — with
    names — all names at once (ai_measure.names_many: one sum, not one per pose)."""
    from engine import ai_measure, day_ai
    series = (day_ai.name_series(pics) if aggressive else
              [[p] for p in day_ai.pose_leaders(pics)])
    vecs = _vectors([x[0] for x in series], aic, lambda p: p["box"],
                    "Looking closer at each animal", "names", progress, stopped, clock)
    if stopped():
        return
    if names:
        done = [i for i, v in enumerate(vecs) if v is not None]
        with clock.part("names, all at once"):
            found = ai_measure.names_many([vecs[i] for i in done], region,
                                          master_root or None)
        for i, (nm, among) in zip(done, found):
            for q in series[i]:
                q["names"], q["among"] = nm, among
        if not aggressive:          # aggressive: a series shares one name already
            changed = day_ai.vote_sittings([x[0] for x in series], vecs)
            if changed:
                logger.info(f"Day AI: {changed} poses took their sitting's name (vote)")
    logger.info(f"Day AI: {len(series)} series {'named' if names else 'looked at'} "
                f"({sum(len(x) for x in series)} poses with an animal)")


def _name_plants(pics, aic, region, master_root, names, progress, stopped, clock):
    """Poses without an animal: the whole sharpest frame, named among the
    country's plants (only when BioCLIP agrees: ai_measure.plant_names_many)."""
    from engine import ai_measure, day_ai
    still = day_ai.still_leaders(pics)
    vecs = _vectors(still, aic, lambda p: None, "Looking at the scenery", "plants",
                    progress, stopped, clock)
    if stopped():
        return
    named = 0
    if names:
        done = [i for i, v in enumerate(vecs) if v is not None]
        with clock.part("plant names, all at once"):
            found = ai_measure.plant_names_many([vecs[i] for i in done], region,
                                                master_root or None)
        for i, (nm, among) in zip(done, found):
            still[i]["names"], still[i]["among"] = nm, among
            named += bool(nm)
    logger.info(f"Day AI: {len(still)} poses without an animal"
                + (f", {named} named as a plant" if names else ""))


def _vectors(leaders, aic, box_of, what, label, progress, stopped, clock) -> list:
    """BioCLIP's vector per leader (from the cache, or made and stored; the
    pictures decoded ahead on helper threads). None where a picture fails."""
    from engine import ai_measure, day_ai
    ahead = day_ai.Prefetch([p["src"] for p in leaders
                             if aic.vector(p["src"], box_of(p)) is None], load_upright)
    out: list = []
    try:
        for i, p in enumerate(leaders, 1):
            if stopped():
                break

            def picture(src=p["src"]):
                with clock.part(f"waiting for a decoded picture ({label})"):
                    return ahead.get(src)
            seen = aic.vector(p["src"], box_of(p)) is not None
            try:
                with clock.part(f"a vector ({label}), seen before" if seen
                                else f"a vector ({label})"):
                    out.append(ai_measure.vector_of(p["src"], picture, box_of(p), cache=aic))
            except Exception as e:
                logger.warning(f"Day AI: {p['src'].name}: {e}")
                out.append(None)
            if i % 5 == 0 or i == len(leaders):
                progress(what, i, len(leaders))
    finally:
        ahead.close()
    return out


# ── a batch of copied files, for the card read ──────────────────────────────

def card_batch(files) -> list[dict]:
    """Picture dicts for files just copied into ONE day folder, one per picture
    the way the culling grid sees it: the RAW (or HEIC) when there is one, else
    the camera JPG, else a render (_DxO …) — a folder of finished JPGs whose
    RAWs stayed at home has nothing else to look at. Videos and sidecars are
    left out. Grouped by picture name (deriveUniquePictureName), as the grid
    does, so a render beside its RAW is never a second picture. The capture
    time comes from the files (one batched ExifTool run), sorted by time."""
    from engine import redundancy as rd
    from engine.handling import deriveUniquePictureName
    from utils.raw_extensions import is_jpeg, is_raw_or_heic

    def rank_of(f: Path):
        if is_raw_or_heic(f):
            return 0
        if is_jpeg(f):
            return 2 if _is_render(f.name) else 1
        return None

    best: dict[tuple, tuple[int, Path]] = {}
    for f in map(Path, files):
        if not f.exists():
            continue
        rank = rank_of(f)
        if rank is None or f.name.lower().endswith("-small.jpg"):
            continue
        k = (str(f.parent).lower(), deriveUniquePictureName(f.name))
        if k not in best or rank < best[k][0]:
            best[k] = (rank, f)
    best = {k: f for k, (_, f) in best.items()}
    srcs = list(best.values())
    times = capture_times(srcs)
    from datetime import datetime
    pics = [{"key": str(s), "upn": str(s), "src": s, "time": rd._time(times.get(_k(s))),
             "stars": 0, "label": "", "jpg": False, "bytes": s.stat().st_size}
            for s in srcs]
    pics.sort(key=lambda p: (p["time"] or datetime.min, p["key"]))
    return pics


def _is_render(name: str) -> bool:
    """A JPG made FROM a picture (PhotoLab "_DxO", …): its picture name is
    shorter than its file name (the rule of batch/sv0ReadSDCard._is_render)."""
    from engine.handling import deriveUniquePictureName
    p = Path(name)
    return (p.suffix.lower() in (".jpg", ".jpeg")
            and deriveUniquePictureName(name) != p.stem.lower())


def _k(p) -> str:
    import os
    return os.path.normcase(os.path.normpath(str(p)))


def capture_times(paths) -> dict[str, str]:
    """{normalised path: "YYYY:MM:DD HH:MM:SS"} — one batched ExifTool run."""
    import json
    from engine.exif_writer import run_exiftool_files_parallel
    if not paths:
        return {}
    out = {}
    for cp in run_exiftool_files_parallel(["-j", "-DateTimeOriginal", "-CreateDate"],
                                          [Path(p) for p in paths]):
        try:
            rows = json.loads(cp.stdout or "[]")
        except ValueError:
            continue
        for r in rows:
            t = str(r.get("DateTimeOriginal") or r.get("CreateDate") or "")
            if t:
                out[_k(r.get("SourceFile", ""))] = t
    return out
