"""Does PhotoLab on the Mac notice a crop written into a .dop? Watch and time it. READ-ONLY.

ONE JOB: for every .dop in one folder, report when its crop changed, who wrote it, and
when PhotoLab took that crop into its own database. The screen cannot say this: a crop
that shows late, or only after another click, looks the same as one never read.

INVARIANT: nothing in the picture folder or in PhotoLab's database is written. The
database is opened read-only; the evidence (a log, and a copy of every version of each
.dop, for DxO's support desk) goes to a folder of its own, outside the pictures.

    python tools/svr_photolab_watch.py "<folder with the pictures>"

Type a note and press Enter at any time ("T3 start", "pressed Import"): it goes into the
log with the time. Ctrl-C stops and prints the summary. macOS only.
"""

from __future__ import annotations

import argparse
import json
import re
import select
import shutil
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "speciesviewer"))

from engine.crop_geometry import KEYS, same          # noqa: E402
from engine.sidecarlib import read_dop_overrides     # noqa: E402

_MAC_EPOCH = 978307200          # Core Data counts seconds from 1 Jan 2001
_LATE_S = 30                    # not taken by then: said once, and watched further
# Our writer puts its keys at the start of the line; PhotoLab indents them with tabs.
_OURS = re.compile(r"^CropAuto = false,", re.M)

_SQL = """
select s.ZNAME, h.ZCREATIONDATE, h.ZOVERRIDESDATA
from ZDOPSOURCE s
join ZDOPFOLDER f on f.Z_PK = s.ZPARENT
join ZDOPINPUTITEM i on i.ZSOURCE = s.Z_PK
join ZDOPHISTORYPOINT h on h.Z_PK = i.ZCURRENTSTATE
where f.ZNAME = ?"""


def find_database() -> Path | None:
    """The database of the newest PhotoLab on this Mac."""
    found = (Path.home() / "Library").glob("DxO PhotoLab v*/DOPDatabaseV*.dopdata")
    return max(found, key=lambda p: int(re.findall(r"\d+", p.stem)[-1]), default=None)


def photolab_crops(db: Path, folder_name: str) -> dict:
    """{picture name: [(time, crop or None), ...]}: what PhotoLab has now. More than one
    entry for a virtual copy, or for another folder of the same name."""
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=2)
    try:
        rows = con.execute(_SQL, (folder_name,)).fetchall()
    finally:
        con.close()
    out: dict = {}
    for name, when, data in rows:
        over = json.loads(data) if data else {}
        rect = over.get("CropRect")
        crop = dict(zip(KEYS, rect)) if rect and over.get("CropActive", True) else None
        if crop and over.get("KeystoningHorizonActive") and over.get("KeystoningHorizon"):
            crop["angle"] = over["KeystoningHorizon"]
        out.setdefault(name, []).append(((when or 0) + _MAC_EPOCH, crop))
    return out


def short(crop) -> str:
    return " ".join(f"{crop[k]:.3f}" for k in KEYS) if crop else "no crop"


def clock(t: float) -> str:
    return datetime.fromtimestamp(t).strftime("%H:%M:%S")


class Watch:
    def __init__(self, folder: Path, db: Path, evidence: Path):
        self.folder, self.db, self.evidence = folder, db, evidence
        self.seen: dict = {}        # .dop name -> mtime_ns
        self.crops: dict = {}       # .dop name -> crop in the file
        self.waiting: dict = {}     # .dop name -> its open entry in self.results
        self.results: list = []
        self.log = open(evidence / "watch.log", "a", encoding="utf-8")

    def say(self, text: str, when: float | None = None):
        line = f"{clock(when or time.time())}  {text}"
        print(line, flush=True)
        self.log.write(line + "\n")
        self.log.flush()

    def look_at_files(self, first=False):
        for dop in sorted(self.folder.glob("*.dop")):
            if dop.name.startswith("._"):
                continue
            try:
                stamp = dop.stat().st_mtime_ns
                if self.seen.get(dop.name) == stamp:
                    continue
                text = dop.read_text(encoding="utf-8")
                crop = read_dop_overrides(str(dop))["crop"]
            except (OSError, ValueError) as e:
                if first:
                    self.say(f"{dop.name}: cannot be read, left out ({e})")
                    self.seen[dop.name] = stamp
                continue            # half written: the next look has it
            self.seen[dop.name] = stamp
            t = stamp / 1e9
            shutil.copy2(dop, self.evidence / f"{datetime.fromtimestamp(t):%H%M%S}_{dop.name}")
            before, self.crops[dop.name] = self.crops.get(dop.name), crop
            pic = dop.name[:-4]
            if first:
                self.say(f"{pic}: .dop has {short(crop)}")
                continue
            who = "SpeciesViewer" if _OURS.search(text) else "PhotoLab"
            if same(before, crop):
                self.say(f"{pic}: .dop written by {who}, same crop", t)
                continue
            self.say(f"{pic}: .dop written by {who}: {short(crop)}", t)
            old = self.waiting.pop(dop.name, None)
            if old:
                old["end"] = "never taken, replaced by the next crop"
            if who == "SpeciesViewer" and crop:
                entry = {"pic": pic, "t": t, "crop": crop, "end": "", "late": False}
                self.results.append(entry)
                self.waiting[dop.name] = entry

    def look_at_photolab(self):
        if not self.waiting:
            return
        try:
            now = photolab_crops(self.db, self.folder.name)
        except sqlite3.Error:
            return                  # busy: the next look has it
        for name, entry in list(self.waiting.items()):
            hit = next((t for t, crop in now.get(entry["pic"], [])
                        if same(crop, entry["crop"])), None)
            if hit is not None:
                entry["end"] = f"taken after {max(0.0, hit - entry['t']):.0f} s"
                self.say(f"{entry['pic']}: PhotoLab HAS the crop, {entry['end']}", hit)
                del self.waiting[name]
            elif not entry["late"] and time.time() - entry["t"] > _LATE_S:
                entry["late"] = True
                self.say(f"{entry['pic']}: PhotoLab does NOT have it after {_LATE_S} s")

    def summary(self):
        self.say("---- summary: crops written by SpeciesViewer ----")
        for e in self.results:
            self.say(f"{e['pic']}: written {clock(e['t'])}, {e['end'] or 'not taken'}")
        if not self.results:
            self.say("none")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--evidence", type=Path, default=None,
                    help="where the log and the .dop copies go (default: a new folder on the desktop)")
    args = ap.parse_args()
    folder = args.folder.expanduser().resolve()
    if not folder.is_dir():
        print(f"No such folder: {folder}")
        return 2
    db = find_database()
    if db is None:
        print("No PhotoLab database found on this computer (macOS only).")
        return 2
    evidence = (args.evidence or
                Path.home() / "Desktop" / f"photolab-test-{datetime.now():%Y%m%d-%H%M%S}")
    if evidence.expanduser().resolve().is_relative_to(folder):
        print("Choose an evidence folder outside the picture folder.")
        return 2
    evidence = evidence.expanduser()
    evidence.mkdir(parents=True, exist_ok=True)

    w = Watch(folder, db, evidence)
    w.say(f"Watching {folder}")
    w.say(f"PhotoLab's database: {db}")
    w.look_at_files(first=True)
    print("Ready. Type a note + Enter at any time; Ctrl-C stops.", flush=True)
    notes = True
    try:
        while True:
            if notes and select.select([sys.stdin], [], [], 0.5)[0]:
                line = sys.stdin.readline()
                notes = bool(line)              # "" = no keyboard attached
                if line.strip():
                    w.say(f"NOTE  {line.strip()}")
            elif not notes:
                time.sleep(0.5)
            w.look_at_files()
            w.look_at_photolab()
    except KeyboardInterrupt:
        print()
        w.look_at_files()
        w.look_at_photolab()
        w.summary()
        print(f"Evidence: {evidence}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
