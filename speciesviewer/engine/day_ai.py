"""The AI's suggestion for ONE DAY of new pictures — what could go, and what each
pose is.

ONE JOB: from the measured pictures of a day (engine.ai_measure: animal box,
size, sharp on the animal, names; engine.picture_score: the pose hash) decide
per picture a verdict and per pose a name:
  verdict  "purple" with a reason — out of focus / small (an animal below
           DaySettings.small_px, whatever the rest of its pose) / cut off by the edge,
           and only when thinning (DaySettings.thin) also too many of the same /
           plenty of this species — or "keep"; None for a picture without an
           animal (a landscape, people, a market: never the AI's to judge) and
           for a picture that is yours
           already (a keeper: stars above the day's usual, Red, Yellow, a JPG —
           or decided: Blue, Purple), exactly the candidate rule of the master
           suggestion (engine.redundancy.is_candidate);
  name     yours when you set a species on a frame of that animal (the
           most-used one), else
           the first name of the pose's best frame when it is at or above the
           threshold, else "not sure" — and none when that frame's animal is
           smaller than small_px (p["small_pose"]: too small to name, GH
           2026-12-08: a gull of 138 px named as a Caspian gull at 88 %); a pose
           where nothing has an animal is
           named only from its sharpest frame as a whole picture (plants, when
           chosen for the country: still_leaders, engine.ai_measure.plant_names);
           p["plant_pose"] says so.
Within a pose the frames are ranked: a whole animal before one cut off by the
frame's edge (GH 2026-11-24: "strafpunten"), then sharp on the animal, then
size. A cut-off frame goes when its pose has a whole one that is in focus.
A first look at a new day (thin off, the default) stops there: every sharp,
whole animal stays (GH 2026-11-27: "for a new day, any sharp picture is good" —
the aim is to prime the day, not to make the final choice). Thinning adds the
frames-per-pose limit and then, per species (a pose with a sure name), keeps
no more than the
master's own rule allows (engine.redundancy.per_day_for): 12 for a species
your master has never had, down to 4 for one you photographed on 32 days or
more — your own keepers count — so common birds are thinned much harder.

INVARIANT: a view only — nothing is written here. Only candidates are ever
"purple"; your keepers count toward the frames kept of their pose.
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from engine import redundancy as rd

logger = logging.getLogger("speciesviewer")

NO_ANIMAL, OUT_OF_FOCUS, SMALL, CUT_OFF, TOO_MANY, PLENTY = (
    "no animal found", "out of focus", "small", "cut off by the edge",
    "too many of the same", "plenty of this species")
EDGE = 0.005             # a box this close to the frame's edge = the animal is cut off
JOIN_GAP = 120           # s — following goes on into the next pose when it starts this soon


@dataclass
class DaySettings:
    threshold: int = 45      # % — a pose's name is used at or above this
    sharp_cut: int = 15      # % — below this, sharp on the animal = out of focus
    per_pose: int = 2        # frames kept per pose (your keepers count)
    small_px: int = 250      # px — a smaller animal could go and is not named (0 = off)
    use_master: bool = True  # fewer per day of a species your master has often (thin only)
    thin: bool = False       # also "too many of the same" + the master rule (off: first look)
    gap: float = rd.Settings().gap
    change: float = rd.Settings().change


def cut_off(box, edge: float = EDGE) -> bool:
    """The animal box touches the frame's edge: part of the animal is outside."""
    if not box:
        return False
    x0, y0, x1, y1 = box
    return x0 <= edge or y0 <= edge or x1 >= 1 - edge or y1 >= 1 - edge


def going(p) -> bool:
    """Suggested to go, or already marked to go (Blue / Purple)."""
    return p.get("verdict") == "purple" or p.get("label") in ("Blue", "Purple")


REDUNDANT = (TOO_MANY, PLENTY)                       # good pictures, just more than needed
FAULTY = (OUT_OF_FOCUS, SMALL, CUT_OFF)   # the picture itself falls short


def groups_of(pics: list[dict]) -> dict[str, list]:
    """The day's pictures in the groups worth a look of their own (keys, in
    order): "keep" — the AI would keep (Green); "best" — the best picture of each
    species per encounter (mark_best: suggested Yellow); "redundant" — could go because there are enough of the same or of
    the species; "faulty" — could go because of the picture itself; "new" —
    named, but not a name in your list; "nothing" — no animal found and no
    name (no life the AI recognises). A view only."""
    out = {"keep": [], "best": [], "redundant": [], "faulty": [], "new": [], "nothing": []}
    for p in pics:
        k = p.get("key")
        if p.get("best"):
            out["best"].append(k)
        if p.get("verdict") == "keep":
            out["keep"].append(k)
        elif p.get("verdict") == "purple":
            out["redundant" if p.get("why") in REDUNDANT else "faulty"].append(k)
        n = p.get("name")
        if n is not None and not n.get("how"):
            out["new"].append(k)
        if n is None and not p.get("has_animal_pose"):
            out["nothing"].append(k)
    return out


def _rank(p) -> tuple:
    return (not cut_off(p.get("box")), p.get("sharp_pct") or 0.0, p.get("px") or 0)


def day_limit(master_days: int) -> int:
    """Pictures of one species kept today, given the days the master has it."""
    return rd.per_day_for(master_days + 1)


class Stopwatch:
    """Where the time of a run went, per part: seconds and how often. Parts
    timed on helper threads (decoding ahead) run AT THE SAME TIME as the rest,
    so they are not part of the total; "waiting for …" is what they cost."""

    def __init__(self):
        import threading
        self.secs: dict = {}
        self.count: Counter = Counter()
        self._lock = threading.Lock()

    def add(self, name: str, secs: float) -> None:
        with self._lock:
            self.secs[name] = self.secs.get(name, 0.0) + secs
            self.count[name] += 1

    def part(self, name: str):
        import time
        from contextlib import contextmanager

        @contextmanager
        def timed():
            t = time.perf_counter()
            try:
                yield
            finally:
                self.add(name, time.perf_counter() - t)
        return timed()

    def line(self) -> str:
        """"part 12.3 s (40×, 308 ms each); …" in the order first timed."""
        out = []
        for name, s in self.secs.items():
            n = self.count[name]
            out.append(f"{name} {s:.1f} s" + (f" ({n}×, {s / n * 1000:.0f} ms each)"
                                                 if n > 1 else ""))
        return "; ".join(out)


class Prefetch:
    """load(key) for keys in a known order, AHEAD on worker threads: while the
    detector works on one picture (graphics card), the next ones are decoded
    (processor). get(key) in the same order; at most `ahead` held at a time."""

    def __init__(self, keys, load, ahead: int = 2):
        from concurrent.futures import ThreadPoolExecutor
        self.keys, self.load, self.ahead = list(keys), load, ahead
        self.pool = ThreadPoolExecutor(max_workers=ahead) if keys else None
        self.futures: dict = {}
        self.next = 0
        self._fill()

    def _fill(self):
        while self.next < len(self.keys) and len(self.futures) < self.ahead + 1:
            k = self.keys[self.next]
            self.futures[k] = self.pool.submit(self.load, k)
            self.next += 1

    def get(self, key):
        f = self.futures.pop(key, None)
        out = f.result() if f is not None else self.load(key)
        self._fill()
        return out

    def close(self):
        if self.pool:
            for f in self.futures.values():
                f.cancel()
            self.pool.shutdown(wait=True)


def find_animals(pics: list[dict], measure_one, load, cache, s: DaySettings | None = None,
                 progress=None, stopped=lambda: False, join: bool = False,
                 clock: Stopwatch | None = None) -> dict:
    """The animal in every picture, in time order: the detector on the first
    frame, then the animal FOLLOWED to the next frames of its pose
    (ai_measure.follow) — with `join` also into the next pose when it starts
    within JOIN_GAP ("Group similar pictures aggressively"); the detector
    again where the match is weak. p["followed"] says which frames were followed: a
    pose whose first frame was followed shows the same animal as the pose
    before, so it can share that pose's name (name_series). measure_one(p, im, box) =
    ai_measure.measure for one picture (box None = detect); load(src) = the
    upright picture; cache = ai_measure.AiCache. A picture measured before
    (detected or followed) is taken from the cache, undecoded.
    `clock` (Stopwatch) gets where the time went.
    Returns {"detected", "followed", "cached"} counts."""
    from engine.ai_measure import small_gray
    s = s or DaySettings()
    clock = clock or Stopwatch()
    for p in pics:
        p.setdefault("dhash", "0" * 16)
    done = {"detected": 0, "followed": 0, "cached": 0}
    n, i = len(pics), 0
    groups = rd.poses(pics, s.gap, s.change)
    todo = [p["src"] for g in groups for p in g
            if cache.boxes(p["src"]) is None and cache.followed(p["src"]) is None]
    def both(src):                       # on the worker thread: decode + grey copy
        with clock.part("decoding (helpers, alongside)"):
            im = load(src)
        with clock.part("grey copy (helpers, alongside)"):
            return im, small_gray(im)
    ahead = Prefetch(todo, both)
    try:
        _find(groups, measure_one, ahead.get, cache, done, n, progress, stopped, join, clock)
    finally:
        ahead.close()
    return done


def _find(groups, measure_one, load, cache, done, n, progress, stopped, join, clock):
    from engine.ai_measure import FOLLOW_MIN, follow
    i = 0
    prev = None                              # (grey picture, box, time) of the frame before
    for g in groups:
        if prev is not None and (not join or prev[2] is None or g[0]["time"] is None or
                                 (g[0]["time"] - prev[2]).total_seconds() > JOIN_GAP):
            prev = None
        for p in g:
            if stopped():
                return
            i += 1
            src = p["src"]
            p["followed"] = False
            if cache.boxes(src) is not None:
                with clock.part("from earlier"):
                    measure_one(p, None, None)                 # detected before
                done["cached"] += 1
                prev = None
            elif cache.followed(src) is not None:
                with clock.part("from earlier"):
                    measure_one(p, None, cache.followed(src))  # followed before
                p["followed"] = True
                done["cached"] += 1
                prev = None
            else:
                try:
                    with clock.part("waiting for a decoded picture"):
                        im, cur = load(src)
                except Exception as e:
                    # One picture that cannot be decoded (a damaged preview in
                    # the RAW, 2023 augustus-P8030779.ORF) must not stop the
                    # day: it is shown as a picture without an animal, but
                    # marked failed so it is never SAVED as "no animal" (3
                    # points for a file the AI never saw; master run 2026-12-26).
                    logger.warning(f"AI: could not read {Path(src).name} ({e}) — skipped")
                    p.update({"box": None, "names": [], "px": 0, "sharp_pct": 0.0,
                              "ai_failed": True})
                    prev = None
                    if progress and (i % 5 == 0 or i == n):
                        progress(i, n)
                    continue
                with clock.part("following"):
                    box, score = follow(prev[0], cur, prev[1]) if prev else (None, 0.0)
                if box is not None and score >= FOLLOW_MIN:
                    with clock.part("measuring a followed frame"):
                        measure_one(p, im, box)
                    cache.put_followed(src, box)
                    p["followed"] = True
                    done["followed"] += 1
                else:
                    with clock.part("detector"):
                        measure_one(p, im, None)
                    done["detected"] += 1
                prev = (cur, p.get("box"), p.get("time"))
            if progress and (i % 5 == 0 or i == n):
                progress(i, n)


SIZE_JUMP = 1.4    # the animal suddenly this much bigger or smaller = another animal
SHAPE_JUMP = 1.5   # … or its box this much wider or taller (a duck is wide, a heron tall)


def name_runs(g: list[dict]) -> list[list[dict]]:
    """A pose (frames in time order) cut where the animal changes: a frame whose
    animal is more than SIZE_JUMP bigger or smaller than the one before, or
    whose box is more than SHAPE_JUMP wider or taller for its size, is another animal, and gets a name of its own. Only for the names — keeping
    still counts per pose. A cormorant (1137 px) beside gadwalls, then a frame
    where the AI's box is on a gadwall (464 px): one pose, and the sharpest
    frame, the duck's, named the cormorant "krakeend" (GH 2026-12-08)."""
    def jump(a, b, by):
        return bool(a and b) and max(a, b) > by * min(a, b)

    runs: list[list[dict]] = [[]]
    last = None                       # (px, shape) of the animal before
    for p in g:
        b = p.get("box")
        now = None
        if b and p.get("px"):
            w, h = b[2] - b[0], b[3] - b[1]
            now = (p["px"], (w / h) if w > 0 and h > 0 else None)
        if (now and last and any(q.get("box") for q in runs[-1])
                and (jump(now[0], last[0], SIZE_JUMP) or jump(now[1], last[1], SHAPE_JUMP))):
            runs.append([])
        runs[-1].append(p)
        if now:
            last = now
    return runs


def pose_leaders(pics: list[dict], s: DaySettings | None = None) -> list[dict]:
    """Per pose, the frame whose name becomes the pose's name in decide(): the
    best-ranked frame with an animal, per name run (name_runs). Only these need
    the AI's names — a day of 363 pictures has ~126 poses (GH 2026-11-24: one
    name per pose)."""
    s = s or DaySettings()
    for p in pics:
        p.setdefault("dhash", "0" * 16)
    out = []
    for g in rd.poses(pics, s.gap, s.change):
        for r in name_runs(g):
            boxed = [p for p in r if p.get("box")]
            if boxed:
                out.append(max(boxed, key=_rank))
    return out


def still_leaders(pics: list[dict], s: DaySettings | None = None) -> list[dict]:
    """Per pose WITHOUT an animal in any frame, its sharpest frame: the one a
    plant name comes from (the whole picture)."""
    s = s or DaySettings()
    for p in pics:
        p.setdefault("dhash", "0" * 16)
    return [max(g, key=lambda p: p.get("sharp") or 0.0)
            for g in rd.poses(pics, s.gap, s.change)
            if not any(p.get("box") for p in g)]


ALIKE = 0.85    # cosine of two poses' animal vectors: the same animal (calibrated below)
SURE = 0.95     # a name this certain is never outvoted, and two such names split a sitting


def vote_sittings(leaders: list[dict], vecs: list) -> int:
    """One name per sitting: neighbouring pose leaders (time order) at most
    JOIN_GAP apart whose animals look alike (cosine of BioCLIP's vectors >=
    ALIKE) form a sitting; every pose of it gets the name with the highest
    summed certainty (GH 2026-11-27: "pictures in a pose get different names —
    override with voting"). The winner's own best entry is put first in each
    leader's p["names"]. Calibrated on 2024-06-25 (1315 poses, his names): links
    775 neighbours of which 0.9 % two species, catches 89 % of same-species
    neighbours; the right-rate hardly moves (82.3 → 82.5 %) — it makes a
    sitting consistent, it does not make the AI cleverer.
    A SURE name (>= SURE) is never changed, and two neighbours each SURE of a
    different species are two animals — the sitting splits there (GH 2026-12-01,
    polder 2026-11-23: far-off birds on one field look alike at 0.85-0.87, and
    two 98 % buzzards and a 99 % lapwing were outvoted into grey herons).
    Returns how many poses changed name."""
    import numpy as np
    n = len(leaders)
    unit = [None if v is None else np.asarray(v, np.float32) / (np.linalg.norm(v) or 1.0)
            for v in vecs]

    def sure(ld):
        nm = ld.get("names") or []
        return (nm[0].get("sci") or "").lower() if nm and nm[0]["prob"] >= SURE else ""

    sittings, cur = [], [0] if n else []
    for i in range(1, n):
        a, b = leaders[i - 1], leaders[i]
        near = (a.get("time") is not None and b.get("time") is not None
                and abs((b["time"] - a["time"]).total_seconds()) <= JOIN_GAP)
        alike = (unit[i - 1] is not None and unit[i] is not None
                 and float(unit[i - 1] @ unit[i]) >= ALIKE)
        two = sure(a) and sure(b) and sure(a) != sure(b)
        if near and alike and not two:
            cur.append(i)
        else:
            sittings.append(cur)
            cur = [i]
    if cur:
        sittings.append(cur)
    changed = 0
    for sit in sittings:
        if len(sit) < 2:
            continue
        tally: dict[str, float] = {}
        best: dict[str, dict] = {}
        for i in sit:
            nm = leaders[i].get("names") or []
            if not nm:
                continue
            k = (nm[0].get("sci") or "").lower()
            tally[k] = tally.get(k, 0.0) + nm[0]["prob"]
            if k not in best or nm[0]["prob"] > best[k]["prob"]:
                best[k] = nm[0]
        if len(tally) < 2:
            continue
        win = max(tally, key=tally.get)
        for i in sit:
            nm = leaders[i].get("names") or []
            if nm and (nm[0].get("sci") or "").lower() != win and nm[0]["prob"] < SURE:
                leaders[i]["names"] = [dict(best[win])] + [
                    x for x in nm if (x.get("sci") or "").lower() != win]
                changed += 1
    return changed


def name_series(pics: list[dict], s: DaySettings | None = None) -> list[list[dict]]:
    """The frames to name, as series: each series = the leaders (pose_leaders)
    of consecutive poses showing the SAME animal — a pose joins the one before
    when its first frame was followed from it (find_animals). Only the first
    of each series needs the AI's names (its best-ranked leader first); the
    others get the same (GH 2026-11-24: Eempolder 126 poses ≈ 35 series)."""
    s = s or DaySettings()
    for p in pics:
        p.setdefault("dhash", "0" * 16)
    out: list[list[dict]] = []
    for g in rd.poses(pics, s.gap, s.change):
        for ri, r in enumerate(name_runs(g)):
            boxed = [p for p in r if p.get("box")]
            if not boxed:
                continue
            lead = max(boxed, key=_rank)
            # followed = it has an animal, and so had the frame before (the pose
            # before); a run cut off inside a pose is another animal: its own series
            if ri == 0 and g[0].get("followed") and out:
                out[-1].append(lead)
            else:
                out.append([lead])
    return [sorted(x, key=_rank, reverse=True) for x in out]


def yours_of(run: list[dict]) -> dict | None:
    """The name you gave this animal: the species set on most of the run's
    frames (p["yours"], engine.ai_names.from_subject); None when you named none."""
    mine = [p["yours"] for p in run if p.get("yours")]
    if not mine:
        return None
    top = Counter(n["sci"].lower() for n in mine).most_common(1)[0][0]
    return next(n for n in mine if n["sci"].lower() == top)


def decide(pics: list[dict], s: DaySettings,
           master_days: dict | None = None) -> list[list[dict]]:
    """Set p["verdict"], p["why"], p["pose"], p["name"] (dict | None) and
    p["sure"] on every picture (sorted by time); returns the poses.
    p["yours"] (a name you gave, optional) beats the AI's for the whole run of
    that animal; the AI's own first name is kept in p["ai_name"].
    `master_days` = {lower-case scientific name: days in the master}."""
    counts = Counter(p.get("stars", 0) for p in pics)
    floor = rd.star_floor(counts)
    for p in pics:
        p["star_floor"] = floor
        p.setdefault("dhash", "0" * 16)
    groups = rd.poses(pics, s.gap, s.change)
    for gi, g in enumerate(groups):
        order = sorted(g, key=_rank, reverse=True)
        for ri, r in enumerate(name_runs(g)):        # the names: per animal in the pose
            best = max((p for p in r if p.get("box")), key=_rank, default=None)
            still = (None if best is not None else
                     next((p for p in r if p.get("names")), None))   # a plant: the whole picture
            name, sure = None, False
            named = best if best is not None else still
            if named is not None and named.get("names"):
                first = named["names"][0]
                sure = first["prob"] * 100 >= s.threshold
                name = first if sure else None
            # Too small to name: the frame the name comes from shows the animal
            # smaller than small_px. Plants (no animal box) are named as a whole.
            # No size measured (None) = not judged by size.
            small_pose = bool(best is not None and s.small_px
                              and best.get("px") is not None and best["px"] < s.small_px)
            if small_pose:
                name, sure = None, False
            # Yours wins: a species you set on a frame of this animal is its
            # name — the AI's own stays in p["ai_name"] (GH 2026-12-13: correct
            # one cormorant, the other frames of the pose follow).
            ai_name = named["names"][0] if named is not None and named.get("names") else None
            mine = yours_of(r)
            if mine is not None:
                name, sure, small_pose = mine, True, False
            for p in r:
                own = p.get("yours")
                p["run"], p["name"], p["sure"] = ri, (own or name), sure or bool(own)
                p["ai_name"] = ai_name
                p["has_animal_pose"] = best is not None
                p["plant_pose"] = still is not None
                p["small_pose"] = small_pose
        whole = any(p.get("box") and not cut_off(p["box"])
                    and (p.get("sharp_pct") is None or p["sharp_pct"] >= s.sharp_cut)
                    for p in g)
        kept = sum(1 for p in g if rd.is_keeper(p))
        for p in order:
            p["pose"] = gi
            p["why"] = ""
            if not rd.is_candidate(p):
                p["verdict"] = None
                continue
            if not p.get("box"):
                # No animal found: a landscape, people, a market, a flower — or an
                # animal the detector missed. Never a reason to go (GH 2026-11-27).
                p["verdict"] = None
            elif (p.get("sharp_pct") is not None) and p["sharp_pct"] < s.sharp_cut:
                p["verdict"], p["why"] = "purple", OUT_OF_FOCUS
            elif s.small_px and p.get("px") is not None and p["px"] < s.small_px:
                p["verdict"], p["why"] = "purple", SMALL
            elif whole and cut_off(p["box"]):
                p["verdict"], p["why"] = "purple", CUT_OFF
            elif not s.thin or kept < s.per_pose:
                p["verdict"] = "keep"
                kept += 1
            else:
                p["verdict"], p["why"] = "purple", TOO_MANY
    if s.thin and s.use_master and master_days is not None:
        # Per species PER CALENDAR DAY: a card read of 41 days is opened as one
        # set, and "no more today" over all of it kept one Egyptian goose in
        # two months (2026-11-26).
        by_species: dict[tuple, list[dict]] = {}
        for p in pics:
            if p.get("name") is not None:
                day = p["time"].date() if p.get("time") else None
                by_species.setdefault((p["name"]["sci"].lower(), day), []).append(p)
        for (sci, _day), group in by_species.items():
            limit = day_limit(master_days.get(sci, 0))
            kept = sum(1 for p in group if rd.is_keeper(p))
            for p in sorted((p for p in group if p.get("verdict") == "keep"),
                            key=_rank, reverse=True):
                if kept < limit:
                    kept += 1
                else:
                    p["verdict"], p["why"] = "purple", PLENTY
    mark_best(pics)
    return groups


SHARP_BAND = 10     # % — frames this close to the sharpest count as sharp alike
SURE_BAND = 10      # % — names this close to the surest count as sure alike
ENCOUNTER_GAP = 3600   # s — the same species again after this long = a new encounter


def encounters(group: list[dict], gap: float = ENCOUNTER_GAP) -> list[list[dict]]:
    """A species' pictures of one day split where more than `gap` seconds
    pass between two of them (GH 2026-11-27: "2 pictures when they are more
    than 1 hour apart"). Pictures without a time stay with the first."""
    timed = sorted((p for p in group if p.get("time")), key=lambda p: p["time"])
    out: list[list[dict]] = []
    for p in timed:
        if out and (p["time"] - out[-1][-1]["time"]).total_seconds() <= gap:
            out[-1].append(p)
        else:
            out.append([p])
    rest = [p for p in group if not p.get("time")]
    if rest:
        if not out:
            out.append([])
        out[0].extend(rest)
    return out


def mark_best(pics: list[dict]) -> int:
    """p["best"] = True on the best picture of each species per encounter (the
    same species more than ENCOUNTER_GAP after its last picture is a new one) —
    the one to suggest Yellow (GH 2026-11-27: "at least one Yellow per species";
    he judges sharpness, size, pose, colours, in that order — the AI the first
    two). Among the frames that stay ("keep") with a sure name: a whole animal
    before one cut off by the edge; then only names within SURE_BAND of the
    surest ("76 % is a lot less than 99 %"); then the frames within SHARP_BAND
    of the sharpest; of those the biggest animal. An encounter that already has
    a Yellow or Red picture, or a JPG, gets none — you chose already. Red stays
    yours. Returns how many were marked."""
    by: dict[str, list[dict]] = {}
    for p in pics:
        p["best"] = False
        n = p.get("name")
        if n is None or not n.get("sci"):
            continue
        by.setdefault(n["sci"].lower(), []).append(p)
    marked = 0
    for group in by.values():
        for enc in encounters(group):
            if any(p.get("label") in ("Yellow", "Red") or p.get("jpg") for p in enc):
                continue
            cands = [p for p in enc if p.get("verdict") == "keep" and p.get("box")]
            if not cands:
                continue
            cands = [p for p in cands if not cut_off(p["box"])] or cands
            sure = max(p["name"].get("prob") or 0.0 for p in cands)
            cands = [p for p in cands
                     if (p["name"].get("prob") or 0.0) * 100 >= sure * 100 - SURE_BAND]
            top = max((p.get("sharp_pct") or 0.0) for p in cands)
            cands = [p for p in cands if (p.get("sharp_pct") or 0.0) >= top - SHARP_BAND]
            max(cands, key=lambda p: (p.get("px") or 0, p.get("sharp_pct") or 0.0))["best"] = True
            marked += 1
    return marked


def summary(pics: list[dict], groups: list[list[dict]]) -> dict:
    """The day in numbers, and the species found: {name: {poses, pictures, best}}."""
    why = Counter(p["why"] for p in pics if p.get("verdict") == "purple")
    species: dict[str, dict] = {}
    key_of: dict[str, str] = {}        # scientific name -> its row: one species, one row
    not_sure = no_animal = too_small = 0
    runs = []                          # a pose with two animals counts as two
    for g in groups:
        by_run: dict[int, list[dict]] = {}
        for p in g:
            by_run.setdefault(p.get("run", 0), []).append(p)
        runs += by_run.values()
    for g in runs:
        p0 = g[0]
        if (not p0.get("has_animal_pose") and not p0.get("plant_pose")
                and p0.get("name") is None):      # named by you: counts as a species
            no_animal += 1
            continue
        if p0.get("name") is None:
            if p0.get("small_pose"):
                too_small += 1
            else:
                not_sure += 1
            continue
        n = p0["name"]
        # Your picture can carry another word for it than the AI's ("tapirus
        # terrestris", "lowland tapir"): still the same species (2027-01-01).
        word = n.get("name") or n.get("sci")
        key = key_of.setdefault((n.get("sci") or word).lower(), word)
        e = species.setdefault(key, {"sci": n.get("sci"), "how": n.get("how", ""),
                                     "poses": 0, "pictures": 0, "best": 0.0,
                                     "first": None, "keys": [], "kept": 0})
        e["poses"] += 1
        e["pictures"] += len(g)
        e["keys"] += [p.get("key") for p in g]
        e["kept"] += sum(1 for p in g if not going(p))
        e["best"] = max(e["best"], n["prob"])
        if e["first"] is None:
            e["first"] = g[0].get("key")
    return {
        "pictures": len(pics), "poses": len(groups),
        "purple": sum(1 for p in pics if p.get("verdict") == "purple"),
        "keep": sum(1 for p in pics if p.get("verdict") == "keep"),
        "yours": sum(1 for p in pics if p.get("verdict") is None),
        "marked": sum(1 for p in pics if p.get("verdict") is None and going(p)),
        "marked_bytes": sum(p.get("bytes", 0) for p in pics
                            if p.get("verdict") is None and going(p)),
        "bytes": sum(p.get("bytes", 0) for p in pics if p.get("verdict") == "purple"),
        "why": dict(why), "species": species,
        "not_sure_poses": not_sure, "no_animal_poses": no_animal,
        "too_small_poses": too_small,
    }
