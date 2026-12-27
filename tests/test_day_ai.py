"""engine.day_ai: the AI's suggestion for one day (made-up measurements)."""
from __future__ import annotations

from datetime import datetime, timedelta

from engine import day_ai
from engine.day_ai import DaySettings

T0 = datetime(2026, 11, 23, 13, 0, 0)


def pic(i, sec, *, sharp=80.0, px=600, box=True, name=("Buteo buteo", 0.98),
        stars=0, label=""):
    return {"key": f"k{i:02d}", "upn": f"k{i:02d}", "time": T0 + timedelta(seconds=sec),
            "dhash": "0" * 16, "stars": stars, "label": label, "jpg": False,
            "bytes": 20_000_000, "box": (0.4, 0.4, 0.5, 0.5) if box else None,
            "sharp_pct": sharp if box else 0.0, "px": px if box else 0,
            "names": [{"sci": name[0], "name": name[0], "prob": name[1], "how": "exact"}]
            if box else []}


def test_a_burst_keeps_the_sharpest_two():
    pics = [pic(i, i, sharp=s) for i, s in enumerate([50, 90, 70, 85, 60])]
    groups = day_ai.decide(pics, DaySettings(thin=True, per_pose=2))
    assert len(groups) == 1
    keep = {p["key"] for p in pics if p["verdict"] == "keep"}
    assert keep == {"k01", "k03"}
    assert all(p["why"] == day_ai.TOO_MANY for p in pics if p["verdict"] == "purple")
    assert all(p["name"]["sci"] == "Buteo buteo" for p in pics)


def test_out_of_focus_goes_and_no_animal_is_never_purple():
    pics = [pic(0, 0, sharp=5), pic(1, 1, box=False), pic(2, 2, sharp=60)]
    day_ai.decide(pics, DaySettings(thin=True, per_pose=3, sharp_cut=15))
    by = {p["key"]: (p["verdict"], p["why"]) for p in pics}
    assert by["k00"] == ("purple", day_ai.OUT_OF_FOCUS)
    assert by["k01"] == (None, "")
    assert by["k02"] == ("keep", "")


def test_a_first_look_keeps_every_sharp_picture():
    """Thinning off (the default): a burst of sharp frames all stay, and a
    species the master has on 200 days is not thinned either; only the
    out-of-focus frame goes."""
    pics = [pic(i, i, sharp=s) for i, s in enumerate([50, 90, 70, 85, 60, 5])]
    day_ai.decide(pics, DaySettings(), master_days={"buteo buteo": 200})
    by = {p["key"]: (p["verdict"], p["why"]) for p in pics}
    assert [v for v, _ in by.values()].count("keep") == 5
    assert by["k05"] == ("purple", day_ai.OUT_OF_FOCUS)


def test_no_animal_is_left_to_you_by_default():
    """A flower, a landscape, an insect the detector missed: no colour unless
    "Purple where no animal was found" is ticked."""
    pics = [pic(0, 0, box=False), pic(1, 1, box=False)]
    day_ai.decide(pics, DaySettings())
    assert [(p["verdict"], p["why"]) for p in pics] == [(None, ""), (None, "")]


def test_your_keepers_count_and_are_never_marked():
    pics = [pic(0, 0, sharp=40, stars=3), pic(1, 1, sharp=90), pic(2, 2, sharp=80),
            pic(3, 3, sharp=70, label="Yellow")]
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2))
    by = {p["key"]: p["verdict"] for p in pics}
    assert by["k00"] is None and by["k03"] is None        # yours
    assert by["k01"] == "purple" and by["k02"] == "purple"   # two kept already


def test_a_weak_name_is_not_sure_and_poses_split_on_time():
    pics = [pic(0, 0, name=("Anser caerulescens", 0.22)), pic(1, 200)]
    groups = day_ai.decide(pics, DaySettings(threshold=45))
    assert len(groups) == 2
    assert pics[0]["name"] is None and pics[0]["sure"] is False
    assert pics[1]["name"]["sci"] == "Buteo buteo"
    st = day_ai.summary(pics, groups)
    assert st["not_sure_poses"] == 1 and st["species"]["Buteo buteo"]["poses"] == 1


def test_small_could_go_and_is_not_named():
    pics = [pic(0, 0, px=300, sharp=95), pic(1, 1, px=900, sharp=60)]
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2, small_px=500))
    by = {p["key"]: (p["verdict"], p["why"]) for p in pics}
    assert by["k00"] == ("purple", day_ai.SMALL) and by["k01"] == ("keep", "")
    # A pose that is small all through: could go, and no name — "too small".
    alone = [pic(0, 0, px=138, name=("Larus cachinnans", 0.88))]
    groups = day_ai.decide(alone, DaySettings(small_px=250))
    assert alone[0]["verdict"] == "purple" and alone[0]["why"] == day_ai.SMALL
    assert alone[0]["name"] is None and alone[0]["small_pose"] is True
    st = day_ai.summary(alone, groups)
    assert st["too_small_poses"] == 1 and st["not_sure_poses"] == 0
    # The same pictures with the setting lowered in the same session: named again.
    day_ai.decide(alone, DaySettings(small_px=100))
    assert alone[0]["name"]["sci"] == "Larus cachinnans" and alone[0]["verdict"] == "keep"
    # 0 = off.
    day_ai.decide(alone, DaySettings(small_px=0))
    assert alone[0]["name"] is not None and alone[0]["verdict"] == "keep"


def test_card_name_tag():
    from PyQt6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])   # noqa: F841
    from gui.rating_editor import _FramedPhoto
    ph = _FramedPhoto()
    ph.resize(300, 200)
    ph.set_name_tag("common buzzard 98%", True)
    assert ph._name_tag.text() == "common buzzard 98%" and not ph._name_tag.isHidden()
    ph.set_name_tag("")
    assert ph._name_tag.isHidden()


def test_common_species_thinned_by_the_master():
    # 10 poses of a buzzard, each 2 frames kept by the pose rule
    pics = [pic(i, i * 100 + (i % 2), sharp=50 + i) for i in range(20)]
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2), master_days={"buteo buteo": 200})
    kept = [p for p in pics if p["verdict"] == "keep"]
    assert len(kept) == day_ai.day_limit(200) == 4
    assert all(p["why"] in (day_ai.PLENTY, day_ai.TOO_MANY)
               for p in pics if p["verdict"] == "purple")
    assert min(p["sharp_pct"] for p in kept) > max(
        p["sharp_pct"] for p in pics if p["why"] == day_ai.PLENTY)   # the sharpest stay
    # a species the master never had keeps up to 12
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2), master_days={})
    assert sum(p["verdict"] == "keep" for p in pics) == 12
    # switched off: only the pose rule
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2, use_master=False),
                  master_days={"buteo buteo": 200})
    assert sum(p["verdict"] == "keep" for p in pics) == 20


def test_the_master_rule_counts_per_calendar_day():
    """A card read of many days opened at once: the limit holds per day, not
    over all of it (one Egyptian goose in two months, 2026-11-26)."""
    pics = [pic(i, (i // 10) * 86400 + (i % 10) * 100, sharp=50 + i) for i in range(30)]
    day_ai.decide(pics, DaySettings(thin=True, per_pose=2), master_days={"buteo buteo": 200})
    per_day = {}
    for p in pics:
        per_day[p["time"].date()] = per_day.get(p["time"].date(), 0) + (p["verdict"] == "keep")
    assert sorted(per_day.values()) == [4, 4, 4]          # day_limit(200) on each day


def test_cut_off_by_the_edge_goes_when_the_pose_has_a_whole_one():
    a, b = pic(0, 0, sharp=95), pic(1, 1, sharp=60)
    a["box"] = (0.7, 0.3, 1.0, 0.6)                      # half outside on the right
    assert day_ai.cut_off(a["box"]) and not day_ai.cut_off(b["box"])
    day_ai.decide([a, b], DaySettings(thin=True, per_pose=2))
    assert (a["verdict"], a["why"]) == ("purple", day_ai.CUT_OFF)
    assert b["verdict"] == "keep"
    # only cut-off frames: they are all there is, so the sharpest stay
    c = pic(0, 0, sharp=95)
    c["box"] = (0.0, 0.3, 0.3, 0.6)
    day_ai.decide([c], DaySettings())
    assert c["verdict"] == "keep"


def test_kept_leaves_out_what_is_marked_to_go():
    pics = [pic(0, 0, label="Purple"), pic(1, 1, label="Green"), pic(2, 2, label="Blue")]
    groups = day_ai.decide(pics, DaySettings(thin=True, per_pose=3))
    st = day_ai.summary(pics, groups)
    assert st["species"]["Buteo buteo"]["kept"] == 1
    assert st["marked"] == 2


def test_only_each_poses_leader_needs_a_name():
    """The day dialog names only pose_leaders(); decide() must then give every
    frame of the pose that leader's name — the same as naming every frame."""
    pics = ([pic(i, i, sharp=s) for i, s in enumerate([50, 90, 70])]       # pose 1
            + [pic(3, 60, box=False), pic(4, 61, sharp=40, px=300)])       # pose 2
    leaders = day_ai.pose_leaders(pics)
    assert [p["key"] for p in leaders] == ["k01", "k04"]
    for p in pics:
        if p not in leaders:
            p["names"] = []                       # as the dialog leaves them
    day_ai.decide(pics, DaySettings())
    assert all(p["name"]["sci"] == "Buteo buteo" for p in pics if p["key"] != "k03")
    assert day_ai.pose_leaders([pic(5, 0, box=False)]) == []


class _FakeCache:
    def __init__(self):
        self.f = {}

    def boxes(self, src):
        return None

    def followed(self, src):
        return self.f.get(src)

    def put_followed(self, src, box):
        self.f[src] = box


def _frame(x, seed=1):
    """A noisy 400x300 picture with a dark textured 'bird' at x (pixels), or none."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(seed)
    a = rng.integers(120, 200, (300, 400), dtype=np.uint8)
    if x is not None:
        bird = np.random.default_rng(7).integers(0, 80, (40, 60), dtype=np.uint8)
        a[130:170, x:x + 60] = bird
    return Image.fromarray(a).convert("RGB")


def test_the_animal_is_followed_through_a_burst_and_detected_when_it_leaves():
    xs = [100, 106, 112, 118, None]                   # the bird flies off in frame 5
    frames = {f"k{i}": _frame(x, seed=i) for i, x in enumerate(xs)}
    pics = [dict(pic(i, i), src=f"k{i}") for i in range(5)]
    detected = []

    def measure_one(p, im, box):
        if box is None:                               # "the detector"
            detected.append(p["src"])
            x = xs[int(p["src"][1:])]
            box = None if x is None else (x / 400, 130 / 300, (x + 60) / 400, 170 / 300)
        p["box"] = box

    cache = _FakeCache()
    done = day_ai.find_animals(pics, measure_one, lambda s: frames[s], cache)
    assert detected == ["k0", "k4"]                   # first frame, and where it left
    assert done == {"detected": 2, "followed": 3, "cached": 0}
    for i in (1, 2, 3):
        assert abs(pics[i]["box"][0] * 400 - xs[i]) <= 3
    assert pics[4]["box"] is None
    # a second run takes what was followed from the cache, without decoding
    again = [dict(pic(i, i), src=f"k{i}") for i in range(1, 4)]
    done = day_ai.find_animals(again, measure_one, lambda s: 1 / 0, cache)
    assert done["cached"] == 3


def test_prefetch_gives_each_picture_in_order_and_holds_few():
    import threading
    import time as _t
    busy, most = [0], [0]
    lock = threading.Lock()

    def load(k):
        with lock:
            busy[0] += 1
            most[0] = max(most[0], busy[0])
        _t.sleep(0.01)
        with lock:
            busy[0] -= 1
        return k * 10
    ahead = day_ai.Prefetch(list(range(8)), load, ahead=2)
    assert [ahead.get(k) for k in range(8)] == [k * 10 for k in range(8)]
    assert ahead.get(99) == 990                     # not announced: loaded right away
    ahead.close()
    assert most[0] <= 2


def test_poses_showing_the_same_animal_share_one_name():
    xs = [100, 104, 108, 112, 300]
    frames = {f"k{i}": _frame(x, seed=i) for i, x in enumerate(xs)}
    frames["k4"] = _frame(300, seed=4).rotate(90)      # another scene altogether
    pics = [dict(pic(i, i), src=f"k{i}") for i in range(5)]
    pics[2]["dhash"] = pics[3]["dhash"] = "f" * 16      # the picture changed: pose 2
    pics[4]["dhash"] = "0f" * 8                         # and again: pose 3

    def measure_one(p, im, box):
        if box is None:
            x = xs[int(p["src"][1:])]
            box = (x / 400, 130 / 300, (x + 60) / 400, 170 / 300)
        p["box"] = box
    day_ai.find_animals(pics, measure_one, lambda s: frames[s], _FakeCache())
    assert [p["followed"] for p in pics] == [False, True, False, True, False]   # off: per pose
    assert len(day_ai.name_series(pics)) == 3
    day_ai.find_animals(pics, measure_one, lambda s: frames[s], _FakeCache(), join=True)
    assert [p["followed"] for p in pics] == [False, True, True, True, False]
    series = day_ai.name_series(pics)
    assert [len(x) for x in series] == [2, 1]          # poses 1+2 one animal; pose 3 alone
    assert series[1][0]["src"] == "k4"


def test_stopwatch_adds_up_per_part():
    from engine.day_ai import Stopwatch
    c = Stopwatch()
    c.add("detector", 0.5)
    c.add("detector", 0.3)
    with c.part("following"):
        pass
    assert c.count["detector"] == 2 and abs(c.secs["detector"] - 0.8) < 1e-9
    assert c.line().startswith("detector 0.8 s (2×, 400 ms each); following")


def test_groups_split_could_go_by_cause_and_find_new_and_nothing():
    pics = [
        {"key": "a", "verdict": "purple", "why": day_ai.TOO_MANY,
         "name": {"sci": "Anas", "how": "exact"}, "has_animal_pose": True},
        {"key": "b", "verdict": "purple", "why": day_ai.PLENTY,
         "name": {"sci": "Anas", "how": "exact"}, "has_animal_pose": True},
        {"key": "c", "verdict": "purple", "why": day_ai.OUT_OF_FOCUS,
         "name": None, "has_animal_pose": True},
        {"key": "d", "verdict": "keep", "name": {"sci": "Novus", "how": ""},
         "has_animal_pose": True},
        {"key": "e", "verdict": None, "name": None, "has_animal_pose": False},
        {"key": "f", "verdict": "keep", "name": {"sci": "Rosa", "how": "exact"},
         "has_animal_pose": False, "plant_pose": True},
    ]
    g = day_ai.groups_of(pics)
    assert g == {"keep": ["d", "f"], "best": [], "redundant": ["a", "b"], "faulty": ["c"],
                 "new": ["d"], "nothing": ["e"]}


def test_a_sitting_takes_one_name_by_vote():
    """Three look-alike poses a minute apart: two say A (sure), one says B →
    all A. A fourth pose that looks different keeps its own name."""
    t0 = datetime(2024, 6, 25, 8, 0, 0)
    def lead(i, sci, prob):
        return {"time": t0 + timedelta(seconds=60 * i),
                "names": [{"sci": sci, "name": sci, "prob": prob, "how": "exact"}]}
    leaders = [lead(0, "A a", 0.9), lead(1, "B b", 0.6), lead(2, "A a", 0.8),
               lead(3, "C c", 0.7)]
    same, other = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    changed = day_ai.vote_sittings(leaders, [same, same, same, other])
    assert changed == 1
    assert [l["names"][0]["sci"] for l in leaders] == ["A a", "A a", "A a", "C c"]
    assert leaders[1]["names"][1]["sci"] == "B b"      # its own guess kept below


def test_a_sure_name_is_never_outvoted():
    """Polder 2026-11-23: two 98 % buzzards, then two 99 % herons and a 99 %
    lapwing, all looking alike (far-off birds on one field). Each keeps its own
    name; an unsure pose beside the herons still follows them."""
    t0 = datetime(2026, 11, 23, 13, 26, 0)
    def lead(i, sci, prob):
        return {"time": t0 + timedelta(seconds=20 * i),
                "names": [{"sci": sci, "name": sci, "prob": prob, "how": "exact"}]}
    leaders = [lead(0, "Buteo buteo", 0.981), lead(1, "Buteo buteo", 0.986),
               lead(2, "Ardea cinerea", 0.994), lead(3, "Ardea cinerea", 0.996),
               lead(4, "Ardea alba", 0.40), lead(5, "Vanellus vanellus", 0.994)]
    v = [1.0, 0.0]
    changed = day_ai.vote_sittings(leaders, [v] * 6)
    assert [l["names"][0]["sci"] for l in leaders] == [
        "Buteo buteo", "Buteo buteo", "Ardea cinerea", "Ardea cinerea", "Ardea cinerea",
        "Vanellus vanellus"]
    assert changed == 1


def test_no_vote_across_a_long_gap():
    t0 = datetime(2024, 6, 25, 8, 0, 0)
    a = {"time": t0, "names": [{"sci": "A a", "prob": 0.9}]}
    b = {"time": t0 + timedelta(minutes=10), "names": [{"sci": "B b", "prob": 0.5}]}
    assert day_ai.vote_sittings([a, b], [[1, 0], [1, 0]]) == 0
    assert b["names"][0]["sci"] == "B b"


def test_best_per_species_is_sharp_then_big():
    """Among the sharpest (within 10 points) the biggest animal; a much
    blurrier big one does not win."""
    pics = [pic(0, 0, sharp=90, px=800), pic(1, 100, sharp=85, px=1500),
            pic(2, 200, sharp=40, px=3000)]
    day_ai.decide(pics, DaySettings())
    assert [p["key"] for p in pics if p["best"]] == ["k01"]
    assert day_ai.groups_of(pics)["best"] == ["k01"]


def test_no_best_when_you_chose_already():
    pics = [pic(0, 0, sharp=90, px=800), pic(1, 100, sharp=85, px=1500, label="Yellow")]
    day_ai.decide(pics, DaySettings())
    assert not any(p["best"] for p in pics)


def test_one_best_per_species_per_encounter():
    """Two species, and the buzzard again 2 hours later and the next day:
    four encounters, four best pictures; 30 minutes later is the same one."""
    pics = [pic(0, 0, sharp=90), pic(1, 100, sharp=80, name=("Anas platyrhynchos", 0.9)),
            pic(2, 1800, sharp=50), pic(3, 7200 + 1800, sharp=70),
            pic(4, 86400 + 100, sharp=70)]
    day_ai.decide(pics, DaySettings())
    assert sorted(p["key"] for p in pics if p["best"]) == ["k00", "k01", "k03", "k04"]


def test_a_much_less_sure_name_does_not_win():
    """The biggest, sharpest frame named at 76 % loses to one named at 99 %."""
    pics = [pic(0, 0, sharp=90, px=2000, name=("Buteo buteo", 0.76)),
            pic(1, 100, sharp=85, px=900, name=("Buteo buteo", 0.99))]
    day_ai.decide(pics, DaySettings())
    assert [p["key"] for p in pics if p["best"]] == ["k01"]


def test_name_runs_cut_where_the_animal_changes():
    """A pose is named per animal: a big jump in size, or a box of another shape
    (a duck is wide, a heron tall), starts a new name run (GH 2026-12-08)."""
    from engine.day_ai import name_runs

    def f(px, w, h):
        return {"px": px, "box": [0.4, 0.4, 0.4 + w, 0.4 + h]}
    duck, duck2 = f(185, 0.04, 0.03), f(190, 0.04, 0.03)
    heron = f(230, 0.04, 0.06)                     # about the same size, but tall
    cormorant, gadwall = f(1137, 0.22, 0.21), f(464, 0.09, 0.11)
    bare = {"px": 0, "box": None}
    assert [len(r) for r in name_runs([duck, duck2, heron])] == [2, 1]
    assert [len(r) for r in name_runs([cormorant, cormorant, gadwall])] == [2, 1]
    assert [len(r) for r in name_runs([bare, duck, bare, duck2])] == [4]   # one animal
    assert name_runs([]) == [[]]


def test_a_picture_that_cannot_be_read_is_shown_empty_but_never_saved():
    # A damaged RAW (master run 2026-12-26): the day goes on, the picture shows
    # without an animal, but it is not saved as "no animal" (3 points).
    from engine.ai_saved import row_of
    frames = {"k0": _frame(100, seed=0)}
    pics = [dict(pic(i, i), src=f"k{i}") for i in range(2)]

    def load(s):
        if s not in frames:
            raise OSError("Input/output error")
        return frames[s]

    def measure_one(p, im, box):
        p["box"] = (0.25, 0.4, 0.4, 0.6)

    day_ai.find_animals(pics, measure_one, load, _FakeCache())
    assert pics[1]["box"] is None and pics[1]["ai_failed"]
    assert row_of(pics[1], "MDV5A/4") is None
    assert row_of(pics[0], "MDV5A/4") is not None
