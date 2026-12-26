"""The AI during a card read — it looks at each day as soon as it is copied.

ONE JOB: take batches of copied pictures (a day folder's files, handed over by
the copy thread through add()) and measure them for the AI, one batch at a
time, on this thread (engine.day_measure, names=False) — while the card copies
the next day. AI… on that day then finds everything measured and opens at once.

INVARIANTS
- Writes nothing next to the pictures: only the app-data caches.
- Never slows or stops the copy: add() only queues; an error in a batch is
  logged and the next batch goes on.
- A batch is a day, or a part of a long day (about 250 pictures, handed over
  while the rest of the day still copies: batch.sv0ReadSDCard.DAY_PART) —
  engine.day_measure takes either. A day counts once, at its last batch.
"""
from __future__ import annotations

import logging
import queue
import time

from PyQt6.QtCore import QThread, pyqtSignal

logger = logging.getLogger("speciesviewer")


def overall_line(done: int, expected: int, busy: float, copy_done: bool) -> str:
    """The whole read in one line: "AI: 1750 of 2180 pictures looked at —
    about 3 min left". The time left only once the copy is over (before that
    the AI waits for the card, so no estimate means anything), from the AI's
    own seconds per picture so far — so it fits the laptop as well as BigBoy."""
    known = expected > 0                  # no scan of the days: no count to show
    expected = max(expected, done)
    line = f"AI: {done} of {expected} pictures looked at" if known else \
           f"AI: {done} pictures looked at"
    if not copy_done:
        return line + " — the card is still copying"
    if done and expected > done and busy > 0:
        left = (expected - done) * busy / done
        if left < 60:
            line += " — less than a minute left"
        else:
            line += f" — about {round(left / 60)} min left"
    return line


class CardAiWorker(QThread):
    state = pyqtSignal(str, str)       # day, what to show in the day table
    overall = pyqtSignal(str)          # the whole read: overall_line()
    all_done = pyqtSignal(dict)        # {"days", "pictures", "animals", "seconds", "stopped"}

    def __init__(self, master_root: str, aggressive: bool = False, parent=None,
                 expected: dict | None = None):
        super().__init__(parent)
        self._master_root = master_root
        self._aggressive = aggressive
        self._queue: queue.Queue = queue.Queue()
        self._stop = False
        self._parts: dict[str, int] = {}          # day → batches queued so far
        # day → pictures the copy will bring (the day table's count); 0 = unknown
        self._expected: dict[str, int] = dict(expected or {})
        self._copy_done = False
        self._done = 0                            # pictures looked at, all days
        self._busy = 0.0                          # seconds spent looking (not waiting)

    # ── called from other threads ────────────────────────────────────────────
    def add(self, day: str, paths, last: bool = True) -> None:
        """Pictures of a day are on disk: a part of it (last=False) or the rest
        of it (called on the COPY thread: only queues)."""
        n = self._parts[day] = self._parts.get(day, 0) + 1
        if n == 1:
            self.state.emit(day, "waiting")
        self._queue.put((day, list(paths), last, n))

    def no_more(self) -> None:
        """The copy is over: finish the queued days, then stop."""
        self._copy_done = True
        self.overall.emit(self._overall())
        self._queue.put(None)

    def _overall(self) -> str:
        return overall_line(self._done, sum(self._expected.values()), self._busy,
                            self._copy_done)

    def _day_count(self, day: str, seen: list) -> str:
        """ "1750 of 2180 · " for the day table while a day is under way;
        "1750 so far · " when the day's count is not known (no scan)."""
        exp = self._expected.get(day, 0)
        if not exp:
            return f"{seen[0]} so far · " if seen[0] else ""
        return f"{seen[0]} of {max(exp, seen[0])} · "

    def stop(self) -> None:
        self._stop = True
        self._queue.put(None)

    # ── this thread ──────────────────────────────────────────────────────────
    def run(self):
        from engine.day_measure import card_batch, measure_day
        t0 = time.time()
        total = {"days": 0, "pictures": 0, "animals": 0, "failed": 0, "stopped": False}
        per_day: dict[str, list] = {}               # day → [pictures, animals]
        failed: set[str] = set()
        while not self._stop:
            item = self._queue.get()
            if item is None:
                break
            day, paths, last_part, part = item
            # Pictures still on their card come as ready-made picture dicts
            # (engine.card_catalogue.ai_pictures): their files are previews.
            ready = bool(paths) and isinstance(paths[0], dict)
            seen = per_day.setdefault(day, [0, 0])
            # "part 2: …" while a long day comes in parts (the copy goes on)
            tag = f"part {part}: " if part > 1 or not last_part else ""
            t_day = time.time()
            try:
                self.state.emit(day, f"{self._day_count(day, seen)}{tag}reading the dates")
                pics = paths if ready else card_batch(paths)
                if not pics:
                    if last_part:
                        self._day_finished(day, seen, total)
                    continue
                shown = [0.0]

                def progress(what, i, n, day=day, tag=tag, seen=seen):
                    now = time.time()
                    if now - shown[0] >= 0.5 or i == n:      # the table, not a flood
                        shown[0] = now
                        self.state.emit(day, self._day_count(day, seen) + tag
                                        + (f"{what.lower()} {i}/{n}" if n
                                           else what[:1].lower() + what[1:]))
                measure_day(pics, "", self._master_root or None, names=False,
                            aggressive=self._aggressive, progress=progress,
                            stopped=lambda: self._stop)
                if self._stop:
                    self.state.emit(day, "stopped")
                    break
                import engine.ai_saved as ai_saved
                ai_saved.save(pics)
                animals = sum(1 for p in pics if p.get("box"))
                seen[0] += len(pics)
                seen[1] += animals
                total["pictures"] += len(pics)
                total["animals"] += animals
                self._done += len(pics)
                self._busy += time.time() - t_day
                self.overall.emit(self._overall())
                logger.info(f"AI during the card read: {day} {tag}— {len(pics)} pictures, "
                            f"{animals} with an animal, {time.time() - t_day:.0f} s")
                if last_part:
                    self._day_finished(day, seen, total, day in failed)
                else:
                    self.state.emit(day, f"{self._day_count(day, seen)}waiting for the "
                                         "next part")
            except Exception as e:
                logger.warning(f"AI during the card read: {day} {tag}failed: {e}",
                               exc_info=True)
                failed.add(day)
                self.state.emit(day, "⚠ failed (see the log)")
        total["failed"] = len(failed)
        total["stopped"] = self._stop
        total["seconds"] = time.time() - t0
        total["started"] = t0
        self.all_done.emit(total)

    def _day_finished(self, day: str, seen: list, total: dict, had_error: bool = False):
        total["days"] += 1
        self.state.emit(day, ("⚠ part failed (see the log); " if had_error else "✓ ")
                        + f"{seen[1]} of {seen[0]} with an animal")
