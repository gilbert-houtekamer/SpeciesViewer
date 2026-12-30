"""SQLite-backed read cache for the master collection (Plan B).

The two big master CSVs (`data_pictures.csv` ~85k rows, `data_files.csv`
~178k rows) are still the canonical store in Dropbox so they stay
human-readable, syncable across machines, and unaffected by SQLite's
internal-consistency invariants. This module mirrors them into a local
per-machine SQLite file (NEVER in Dropbox — Dropbox + SQLite mid-write =
corruption risk) and offers indexed lookups against it.

Architecture:
  - DB lives outside Dropbox under per-OS app-data dirs:
      Windows  %LOCALAPPDATA%/SpeciesViewer/db/master.db
      macOS    ~/Library/Application Support/SpeciesViewer/db/master.db
      Linux    $XDG_DATA_HOME or ~/.local/share/SpeciesViewer/db/master.db
  - `ensure_fresh()` checks the master root + each CSV's mtime against the
    `meta` table; if anything differs the DB is rebuilt from CSV. The
    rebuild is the same ~2s pass `FilePicture.readMaster()` used to do at
    every launch — now you pay it only when the CSVs actually change.
  - Query helpers return dicts shaped exactly like `Pictures.read_pictures`
    and `Files.read_file` produce (Files column parsed to list[str]) so the
    rating provider can keep its existing row-walking code unchanged.

Phase 1 is READ-only; writes still flow through the existing CSV path.
Phase 2 will add DB-first writes + a queued CSV rewriter (see memory
project-master-viewer).
"""

from __future__ import annotations

import csv
import json
import logging
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

from engine.csv_columns import PICTURE_FIELDS, DATA_FILE_FIELDS, SPECIES_FIELDS
from engine.handling import resolve_path
# The master CSVs live in Dropbox, whose sync client briefly opens the
# destination and turns an otherwise-valid os.replace into WinError 5. Seen
# 2026-08-17: the checkpoint worker died with "Access is denied:
# data_pictures.csv.tmp -> data_pictures.csv" mid-Read. Same helper the EXIF
# cache has used for the same reason.
from engine.exifcache import _replace_with_retry

from engine.species_count import counts_as_species

logger = logging.getLogger("speciesviewer")


def _diag(msg: str) -> None:
    """Diagnostic print straight to stderr. Bypasses the speciesviewer logger
    so we still see what happens during splash-time warming, BEFORE
    init_logger() attaches the file handler at t≈2s. Visible in the VS Code
    debug console / terminal. Only when 'Enable debug functionality' is on."""
    try:
        from utils.config import debug_enabled
        if not debug_enabled():
            return
    except Exception:
        return
    print(f"[master_db] {msg}", file=sys.stderr, flush=True)


# Bump this if the schema changes; mismatch triggers a full rebuild.
# v2: added the `species` table (mirrors species.csv) for master add/delete.
# v3: pictures/files tables gained the Municipality / XMP:Municipality columns
#     (they're created from PICTURE_FIELDS / DATA_FILE_FIELDS).
# v4: pictures gained BestJPGPinned — the human's choice of a picture's public JPG.
# v5: pictures.certainty (uncertain IDs phase 2).
SCHEMA_VERSION = 6        # 6: pictures.AIBox / AISharpPct / AIMeasured (AI points)

# Column that's typed as INTEGER (we sort on Rate; rest stay TEXT to mirror CSV).
_INT_COLS_PICTURES = {"Rate"}

# species.csv columns that need special handling in the DB mirror.
_SPEC_NUM_COLS = {
    "currentHighestRating", "iSpeciesThisRunCount", "iSpeciesCollectionCount",
    "iPictureThisRunCount", "iPictureCollectionCount",
    "iPicturesWithJPGsThisRun", "iPicturesWithJPGsCollection",
}
_SPEC_LIST_COLS = {"Leaves", "JPGmap"}  # stored as JSON, written back as ['a', 'b']


class MasterCsvGuard(Exception):
    """A master CSV rewrite was refused because it would have destroyed the file."""


def _guard_not_emptying(target: Path, n_rows: int, what: str) -> None:
    """Refuse to write a master CSV with NO rows over one that currently has some.

    This is the invariant that would have saved species.csv. The DB is a derived
    mirror, so every rewrite trusts it completely — and on 2026-07-14 a checkpoint read
    the species table during a rebuild's DDL window, saw 0 rows, and dutifully wrote a
    species.csv containing only a header. 2718 species destroyed by a write that was
    doing exactly what it was told.

    A master CSV going from many rows to zero is never a legitimate edit. It is always
    a bug upstream, and the only safe response is to refuse the write and shout, so the
    good file on disk survives to be the thing we recover from. [[feedback_qa_as_guardrails]]
    """
    if n_rows > 0 or not target.exists():
        return
    try:                                  # >1 line means it has real rows, not just a header
        with open(target, "r", encoding="utf-8") as fh:
            fh.readline()                 # header
            has_rows = bool(fh.readline().strip())
    except OSError:
        return
    if not has_rows:
        return                            # already empty; nothing to protect
    msg = (f"REFUSING to overwrite {target.name} with 0 {what} rows — the file on disk "
           f"has data and the database does not. This is a bug upstream (the DB was "
           f"read while it was being rebuilt); the CSV has been left untouched.")
    logger.error(msg)
    raise MasterCsvGuard(msg)


def _offer_jpg(best: dict, upn: str, fname: str, size: str,
               pinned: str = "") -> None:
    """Keep the BEST jpg per picture in `best`. ONE rule, used by every derivation —
    the picture's BestJPG, the species' JPGmap, the species/ancestor best-pick — so
    they cannot drift apart about which file is a picture's public face.

    In priority order:

    1. **A HUMAN'S PIN outranks everything.** More pixels is not always better: a
       tighter crop of a warbler in reed can beat a wider frame that shows more reed,
       and which is better is a subjective call no rule can make. Before the pin
       existed, a deliberately tighter re-crop (1096x731) silently LOST to the older,
       wider file (1200x798) it was meant to replace — the code overruled the
       photographer. `BestJPGPinned` is where that judgement lives.
    2. Otherwise the biggest wins.
    3. AT EQUAL SIZE the PROCESSED render wins over the straight camera JPG. The tie
       is real — `2021 mei nl-DS5_5120.jpg` and its `..._DxO.jpg` are both 1200x800 —
       and leaving it to fall out of string ordering is a coin toss dressed up as a
       rule.

    `-small` files are the website's thumbnails and are never a page picture, pinned
    or not.
    """
    if not upn or not fname or "-small" in fname.lower():
        return
    is_pinned = 1 if (pinned and fname.lower() == pinned.lower()) else 0
    key = (is_pinned, _area(size or ""), 1 if "dxo" in fname.lower() else 0, fname)
    cur = best.get(upn)
    if cur is None or key > cur:
        best[upn] = key


# ── DB path resolution ─────────────────────────────────────────────────────────

def _app_data_dir() -> Path:
    """Per-OS user app-data directory (NOT in Dropbox).

    Canonical implementation lives in utils.cache_paths so the caches and the DB
    share one definition; kept here under the historical name for callers.
    """
    from utils.cache_paths import app_data_dir
    return app_data_dir()


def _db_dir() -> Path:
    """The ACTIVE master's db/ folder (utils/masters.py). Per master, because
    the pending-writes log belongs to one master: shared, a switch would
    replay one master's queued writes into another's CSVs."""
    from utils.masters import ACTIVE_DIR
    return ACTIVE_DIR / "db"


def db_path() -> Path:
    return _db_dir() / "master.db"


def wal_jsonl_path() -> Path:
    """Append-only pending-CSV-writes log, sibling of master.db (Phase 2).

    NEVER in Dropbox — it is per-machine pending state tied to the local DB.
    An entry is appended (intent-first, fsync'd) before each master write hits
    SQLite; the checkpoint worker rewrites the affected master CSV from the DB
    and truncates the log once the canonical CSV has caught up."""
    return _db_dir() / "master.wal.jsonl"


def _opt_str(v) -> str | None:
    return None if v is None else str(v)


# ── Phase-2 config knobs (read lazily so master_db stays import-light) ──────────

def _cfg_int(key: str, default: int) -> int:
    try:
        from utils.config import _config
        return _config.getint("masterdb", key, fallback=default)
    except Exception:
        return default


def pending_warn_seconds() -> int:
    return _cfg_int("pending_warn_seconds", 30)


def _checkpoint_debounce_seconds() -> float:
    return float(_cfg_int("checkpoint_debounce_seconds", 2))


# ── DDL helpers ────────────────────────────────────────────────────────────────

def _quoted(name: str) -> str:
    """SQLite identifier quoting — CSV columns contain ':' so we always quote."""
    return '"' + name.replace('"', '""') + '"'


def _col_def(name: str, *, pk: bool = False) -> str:
    typ = "INTEGER" if name in _INT_COLS_PICTURES else "TEXT"
    suffix = " PRIMARY KEY" if pk else ""
    return f"{_quoted(name)} {typ}{suffix}"


def _create_pictures_sql() -> str:
    cols = [_col_def("UniquePictureName", pk=True)] + [
        _col_def(c) for c in PICTURE_FIELDS if c != "UniquePictureName"
    ]
    return f"CREATE TABLE pictures (\n  " + ",\n  ".join(cols) + "\n)"


def _create_files_sql() -> str:
    cols = [_col_def("File:FileName", pk=True)] + [
        _col_def(c) for c in DATA_FILE_FIELDS if c != "File:FileName"
    ]
    return f"CREATE TABLE files (\n  " + ",\n  ".join(cols) + "\n)"


def _spec_col_def(name: str) -> str:
    typ = "INTEGER" if name in _SPEC_NUM_COLS else "TEXT"
    pk = " PRIMARY KEY" if name == "ScientificName" else ""
    return f"{_quoted(name)} {typ}{pk}"


def _create_species_sql() -> str:
    cols = [_spec_col_def("ScientificName")] + [
        _spec_col_def(c) for c in SPECIES_FIELDS if c != "ScientificName"
    ]
    return f"CREATE TABLE species (\n  " + ",\n  ".join(cols) + "\n)"


_PIC_COLS_SQL = ", ".join(_quoted(c) for c in PICTURE_FIELDS)
_PIC_PLACEHOLDERS = ", ".join(["?"] * len(PICTURE_FIELDS))
_FILE_COLS_SQL = ", ".join(_quoted(c) for c in DATA_FILE_FIELDS)
_FILE_PLACEHOLDERS = ", ".join(["?"] * len(DATA_FILE_FIELDS))
_SPEC_COLS_SQL = ", ".join(_quoted(c) for c in SPECIES_FIELDS)
_SPEC_PLACEHOLDERS = ", ".join(["?"] * len(SPECIES_FIELDS))


def _coerce_int(raw) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _area(image_size: str) -> int:
    """Pixel area from an 'ImageSize' string like '6036 4020' or '799x533'.
    Used to decide whether an added crop JPG is the larger/better one. Returns 0
    when it can't be parsed (so anything real beats an empty value)."""
    import re as _re
    nums = _re.findall(r"\d+", image_size or "")
    if len(nums) >= 2:
        return int(nums[0]) * int(nums[1])
    return 0


# ── Files-column codec (matches Pictures.read_pictures' repr-list parsing) ────

def _parse_files_csv(raw: str) -> list[str]:
    """The CSV stores Files as a Python-repr-style list, e.g.
    `['foo.nef', 'foo.jpg']`. Same parse as `Pictures.read_pictures`."""
    if not raw or raw == "[]":
        return []
    try:
        inner = raw[1:-1].replace("'", "")  # strip [] and quote chars
        parts = [v.lstrip() for v in inner.split(",")]
        out: list[str] = []
        for p in parts:
            if p and p not in out:
                out.append(p)
        return out
    except Exception:
        return []


def _coerce_rate(raw) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


# ── MasterDB ──────────────────────────────────────────────────────────────────

class MasterDB:
    """Indexed read cache for the master collection. Rebuilds from the master
    CSVs when their mtime no longer matches what's recorded in the DB's `meta`
    table — at first run, after a master pipeline, or when SCHEMA_VERSION
    changes."""

    # Class-level lock: serialise rebuilds across threads (splash-time warm-up
    # vs Rating Editor lazy-open). Each thread still creates its own MasterDB
    # instance with its own sqlite3 connection — the lock just stops two
    # threads from both seeing "stale" and rebuilding in parallel.
    _build_lock = threading.Lock()
    # Serialises checkpoint() + jsonl truncate across the GUI flush and the
    # background worker (each has its own sqlite connection).
    _checkpoint_lock = threading.Lock()

    def __init__(self, master_root: str | Path, *, cache_name: str | None = None):
        # cache_name lets a NON-master biota repo (e.g. a trip, browsed read-only)
        # get its OWN SQLite cache instead of clobbering the single master.db —
        # the cache is keyed to one root. The real master passes nothing and keeps
        # master.db / master.wal.jsonl exactly as before.
        self.master_root = str(master_root)
        if cache_name:
            base = _db_dir()
            self._db_path = base / f"{cache_name}.db"
            self._jsonl_path = base / f"{cache_name}.wal.jsonl"
        else:
            self._db_path = db_path()
            self._jsonl_path = wal_jsonl_path()
        self._con: sqlite3.Connection | None = None
        self._seq: int | None = None          # next-seq cache (append side)
        self._append_lock = threading.Lock()  # guards _next_seq + append

    # ── lifecycle ──────────────────────────────────────────────────────────
    def _connect(self) -> sqlite3.Connection:
        if self._con is None:
            _diag(f"_connect: mkdir {self._db_path.parent}")
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            _diag(f"_connect: sqlite3.connect({self._db_path})")
            con = sqlite3.connect(self._db_path)
            con.row_factory = sqlite3.Row
            # WAL gives us fast crash-safe writes (Phase 2). Harmless for reads.
            con.execute("PRAGMA journal_mode = WAL")
            con.execute("PRAGMA synchronous = NORMAL")
            self._con = con
            _diag(f"_connect: ok (WAL mode)")
        return self._con

    def close(self) -> None:
        if self._con is not None:
            try:
                self._con.close()
            finally:
                self._con = None

    # ── CSV paths derived from master root ────────────────────────────────
    def _pictures_csv(self) -> Path:
        return Path(self.master_root) / "metadata" / "active" / "data_pictures.csv"

    def _files_csv(self) -> Path:
        return Path(self.master_root) / "metadata" / "active" / "data_files.csv"

    def _species_csv(self) -> Path:
        return Path(self.master_root) / "metadata" / "active" / "species.csv"

    # ── staleness ─────────────────────────────────────────────────────────
    def _meta(self, con: sqlite3.Connection) -> dict[str, str]:
        try:
            rows = con.execute("SELECT key, value FROM meta").fetchall()
        except sqlite3.OperationalError:
            return {}
        return {r["key"]: r["value"] for r in rows}

    def _csv_mtime(self, p: Path) -> str:
        return f"{p.stat().st_mtime:.6f}" if p.exists() else ""

    def is_stale(self) -> bool:
        pics_csv, files_csv = self._pictures_csv(), self._files_csv()
        if not pics_csv.exists() or not files_csv.exists():
            return False  # nothing to (re)build from
        con = self._connect()
        meta = self._meta(con)
        if meta.get("schema_version") != str(SCHEMA_VERSION):
            return True
        if meta.get("master_root") != self.master_root:
            return True
        if meta.get("pictures_csv_mtime") != self._csv_mtime(pics_csv):
            return True
        if meta.get("files_csv_mtime") != self._csv_mtime(files_csv):
            return True
        # species.csv is optional (older masters may predate it); only treat a
        # drift as stale when the file exists.
        spec_csv = self._species_csv()
        if spec_csv.exists() and meta.get("species_csv_mtime") != self._csv_mtime(spec_csv):
            return True
        return False

    def ensure_fresh(self, *, progress_cb: Callable[[str], None] | None = None) -> bool:
        """Build the DB if missing, rebuild if stale, otherwise just open it.
        Returns True iff a rebuild was performed.

        Thread-safe against concurrent rebuilds — the class-level _build_lock
        serialises competing rebuilds (splash-time warm-up racing the
        Rating Editor's lazy open). The double-check inside the lock means
        the loser of the race just returns False instead of rebuilding twice.
        """
        _diag(f"ensure_fresh: master_root={self.master_root!r}")
        pics_csv, files_csv = self._pictures_csv(), self._files_csv()
        _diag(f"ensure_fresh: pics_csv exists={pics_csv.exists()} ({pics_csv})")
        _diag(f"ensure_fresh: files_csv exists={files_csv.exists()} ({files_csv})")
        if not pics_csv.exists() or not files_csv.exists():
            raise FileNotFoundError(
                f"Master CSVs not found under {self.master_root}/metadata/active/")
        stale = self.is_stale()
        _diag(f"ensure_fresh: is_stale={stale}")
        if not stale:
            return False
        with MasterDB._build_lock:
            # Another thread may have rebuilt while we were waiting.
            if not self.is_stale():
                _diag("ensure_fresh: another thread rebuilt while we waited")
                return False
            _diag("ensure_fresh: starting rebuild")
            self.rebuild(progress_cb=progress_cb)
            _diag("ensure_fresh: rebuild complete")
            return True

    # ── rebuild ───────────────────────────────────────────────────────────
    def rebuild(self, *, progress_cb: Callable[[str], None] | None = None) -> None:
        """Drop and repopulate every table from the master CSVs.

        HOLDS THE CHECKPOINT LOCK FOR THE WHOLE REBUILD. This is not belt-and-braces,
        it is the fix for a bug that destroyed species.csv (2026-07-14):

        `with con:` does NOT wrap the DDL below. Python's sqlite3 commits any open
        transaction before a DROP/CREATE and runs it in autocommit — so the instant
        this method drops the tables, EVERY OTHER CONNECTION SEES THEM EMPTY, and goes
        on seeing them empty for the ~13 seconds the reload takes. The checkpoint
        worker is a separate thread with its own connection: it woke up inside that
        window, read `SELECT * FROM species` (0 rows), and wrote a species.csv with a
        header and nothing else. `ensure_fresh` then rebuilt the empty table from the
        empty file — self-sustaining. 2718 species, gone.

        _build_lock only serialised rebuilds against rebuilds; _checkpoint_lock only
        serialised checkpoints against checkpoints. NOTHING serialised a checkpoint
        against a rebuild — the one pair that shares mutable state. Note the lock order
        (build → checkpoint) is safe: checkpoint() never takes _build_lock."""
        import csv

        def note(msg: str, level=logging.DEBUG) -> None:
            # The steps are progress for the wait window; only the result is
            # worth a line in the log (2026-10-21).
            logger.log(level, msg)
            _diag(f"rebuild: {msg}")
            if progress_cb:
                progress_cb(msg)

        con = self._connect()
        t0 = time.time()
        note("Rebuilding master DB from CSVs…")
        with MasterDB._checkpoint_lock, con:
            con.execute("DROP TABLE IF EXISTS pictures")
            con.execute("DROP TABLE IF EXISTS files")
            con.execute("DROP TABLE IF EXISTS species")
            con.execute("DROP TABLE IF EXISTS meta")
            con.execute(_create_pictures_sql())
            con.execute(_create_files_sql())
            con.execute(_create_species_sql())
            con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")

            # Pictures
            pics_csv = self._pictures_csv()
            note(f"  loading {pics_csv.name}…")
            picture_rows = []
            with open(pics_csv, "r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter=";")
                for row in reader:
                    values = []
                    for col in PICTURE_FIELDS:
                        raw = row.get(col, "")
                        if col == "Files":
                            # store as JSON for clean round-trip
                            values.append(json.dumps(_parse_files_csv(raw)))
                        elif col == "Rate":
                            values.append(_coerce_rate(raw))
                        else:
                            values.append(raw)
                    picture_rows.append(values)
            con.executemany(
                f"INSERT OR REPLACE INTO pictures ({_PIC_COLS_SQL}) "
                f"VALUES ({_PIC_PLACEHOLDERS})", picture_rows)

            # Files
            files_csv = self._files_csv()
            note(f"  loading {files_csv.name}…")
            file_rows = []
            with open(files_csv, "r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter=";")
                for row in reader:
                    # Resolve root-relative paths written by the SmallMaster copy tool
                    for col in ("WindowsFileName", "File:Directory"):
                        if col in row:
                            row[col] = resolve_path(row[col], self.master_root)
                    file_rows.append([row.get(c, "") for c in DATA_FILE_FIELDS])
            con.executemany(
                f"INSERT OR REPLACE INTO files ({_FILE_COLS_SQL}) "
                f"VALUES ({_FILE_PLACEHOLDERS})", file_rows)

            # Species (species.csv — optional on very old masters)
            spec_csv = self._species_csv()
            spec_mtime = ""
            if spec_csv.exists():
                note(f"  loading {spec_csv.name}…")
                spec_rows = []
                with open(spec_csv, "r", newline="", encoding="utf-8") as fh:
                    reader = csv.DictReader(fh, delimiter=";")
                    for row in reader:
                        values = []
                        for col in SPECIES_FIELDS:
                            raw = row.get(col, "")
                            if col in _SPEC_LIST_COLS:
                                values.append(json.dumps(_parse_files_csv(raw)))
                            elif col in _SPEC_NUM_COLS:
                                values.append(_coerce_int(raw))
                            else:
                                values.append(raw)
                        spec_rows.append(values)
                con.executemany(
                    f"INSERT OR REPLACE INTO species ({_SPEC_COLS_SQL}) "
                    f"VALUES ({_SPEC_PLACEHOLDERS})", spec_rows)
                spec_mtime = self._csv_mtime(spec_csv)

            # Indexes (created after bulk insert = much faster than per-row)
            note("  indexing…")
            con.execute('CREATE INDEX idx_pic_sci ON pictures("WetSoortNaam")')
            con.execute('CREATE INDEX idx_pic_rate ON pictures("Rate" DESC)')
            con.execute('CREATE INDEX idx_files_upn ON files("UniquePictureName")')
            con.execute('CREATE INDEX idx_spec_up ON species("Up")')

            con.executemany(
                "INSERT INTO meta(key, value) VALUES (?, ?)",
                [("schema_version", str(SCHEMA_VERSION)),
                 ("master_root", self.master_root),
                 ("pictures_csv_mtime", self._csv_mtime(pics_csv)),
                 ("files_csv_mtime", self._csv_mtime(files_csv)),
                 ("species_csv_mtime", spec_mtime),
                 ("built_at", f"{time.time():.0f}")])

        dt = time.time() - t0
        n_pics = con.execute("SELECT COUNT(*) FROM pictures").fetchone()[0]
        n_files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        # The same database serves a trip (trip_<id>.db): say which it is —
        # "Master DB built: 771 pictures" for a trip read as the master.
        what = "Trip" if Path(self._db_path).name.startswith("trip_") else "Master"
        note(f"{what} database built: {n_pics} pictures, {n_files} files in {dt:.1f}s "
             f"({self._db_path})", level=logging.INFO)

    # ── queries (return dicts shaped like the CSV readers do) ─────────────
    def picture_count(self) -> int:
        con = self._connect()
        try:
            return con.execute("SELECT COUNT(*) FROM pictures").fetchone()[0]
        except sqlite3.OperationalError:
            return 0

    def _picture_row_to_dict(self, row: sqlite3.Row) -> dict:
        d = {k: row[k] for k in row.keys()}
        # restore the parsed Files list shape the rating provider expects
        raw = d.get("Files")
        if isinstance(raw, str) and raw:
            try:
                d["Files"] = json.loads(raw)
            except Exception:
                d["Files"] = []
        else:
            d["Files"] = []
        # Rate comes back as int (or None); the rating provider tolerates
        # str/int via _safe_int, but mirror the CSV "" for empty so downstream
        # comparisons stay stable.
        if d.get("Rate") is None:
            d["Rate"] = ""
        else:
            d["Rate"] = str(d["Rate"])
        return d

    def pictures_for_species(self, wet_soort_naam: str) -> list[dict]:
        """All master pictures with this scientific name (case-insensitive)."""
        if not wet_soort_naam:
            return []
        con = self._connect()
        rows = con.execute(
            'SELECT * FROM pictures WHERE LOWER(TRIM("WetSoortNaam")) = ?',
            (wet_soort_naam.strip().lower(),)).fetchall()
        return [self._picture_row_to_dict(r) for r in rows]

    def pictures_for_species_and_subspecies(self, wet_soort_naam: str) -> list[dict]:
        """A species' pictures together with its subspecies' (the Master Species
        Viewer shows them as one, like the website); a subspecies, or a species
        without subspecies, gets just its own (ch.6, 2026-10-18)."""
        from engine.subspecies import read_subspecies
        sci = (wet_soort_naam or "").strip().lower()
        subs = read_subspecies(Path(self.master_root) / "metadata" / "active" / "speciescollection.csv")
        if not sci or sci in subs:
            return self.pictures_for_species(sci)
        pics = list(self.pictures_for_species(sci))
        for name, row in subs.items():
            if row["SubspeciesOf"] == sci:
                pics += self.pictures_for_species(name)
        return pics

    def days_per_species(self, names) -> dict[str, int]:
        """{lower-case scientific name: days with a master picture of it}, its
        subspecies' days included as in pictures_for_species_and_subspecies —
        for many names in ONE pass (AI…: one name per species found; asking
        per species re-read the species list and scanned every picture each
        time, 25 s for a 41-day read). A day = a valid DateTimeOriginal's date."""
        from datetime import datetime
        from engine.subspecies import read_subspecies
        want = {(n or "").strip().lower() for n in names} - {""}
        if not want:
            return {}
        subs = read_subspecies(Path(self.master_root) / "metadata" / "active" / "speciescollection.csv")
        # which asked-for names a picture's name counts for
        counts_for: dict[str, set] = {n: {n} for n in want}
        for sub, row in subs.items():
            if row["SubspeciesOf"] in want and row["SubspeciesOf"] not in subs:
                counts_for.setdefault(sub, set()).add(row["SubspeciesOf"])
        keys = sorted(counts_for)
        days: dict[str, set] = {n: set() for n in want}
        con = self._connect()
        for i in range(0, len(keys), 500):               # SQLite's variable limit
            part = keys[i:i + 500]
            rows = con.execute(
                'SELECT LOWER(TRIM("WetSoortNaam")), "DateTimeOriginal" FROM pictures '
                f'WHERE LOWER(TRIM("WetSoortNaam")) IN ({",".join("?" * len(part))})',
                part).fetchall()
            for name, dto in rows:
                try:
                    day = datetime.strptime((dto or "")[:19], "%Y:%m:%d %H:%M:%S").date()
                except ValueError:
                    continue
                for n in counts_for.get(name, ()):
                    days[n].add(day)
        return {n: len(d) for n, d in days.items()}

    @staticmethod
    def _day_key(d) -> str:
        """Coerce a date / 'YYYY-MM-DD' / 'YYYY:MM:DD' into the DateTimeOriginal
        prefix form 'YYYY:MM:DD' used for the range compare. DateTimeOriginal is
        stored fixed-width ('2014:06:23 18:31:08'), so substr(...,1,10) is a
        lexicographically-sortable date and a plain string BETWEEN is chronological."""
        s = str(d)[:10]
        return s.replace("-", ":")

    def pictures_in_daterange(self, from_date, to_date) -> dict[str, list[dict]]:
        """An ALBUM's core query: every master picture whose camera timestamp
        (`DateTimeOriginal`, the UPN-level truth) falls in [from_date, to_date],
        grouped by day. Returns {"YYYY-MM-DD": [picture_dict, …]} — day labels shaped
        like the old review/<day>/ folder names so downstream day-numbering is
        unchanged; picture dicts shaped exactly like `pictures_for_species` (and the
        CSV readers) so the callers' row-walking code is untouched.

        This REPLACES the per-day CSV snapshot (svv2ExtractDays): an album is a window
        ON the master, not a copy of it, so its picture list is a live query and there
        is exactly one copy of the truth. A picture removed from the master since the
        album was created simply stops appearing — the stale-extract class is gone.

        Ghost filter: pictures with no TargetPath were never filed under biota/ (no
        species → no folder) and cannot be shown; they are excluded, mirroring
        svv2's on-disk guardrail without a per-file stat. On-disk verification of the
        surviving rows is a display concern the viewer already handles."""
        con = self._connect()
        lo, hi = self._day_key(from_date), self._day_key(to_date)
        rows = con.execute(
            'SELECT * FROM pictures '
            'WHERE substr("DateTimeOriginal", 1, 10) BETWEEN ? AND ? '
            '  AND TRIM(COALESCE("TargetPath", "")) <> "" '
            'ORDER BY "DateTimeOriginal", "UniquePictureName"',
            (lo, hi)).fetchall()
        by_day: dict[str, list[dict]] = {}
        for r in rows:
            day = (r["DateTimeOriginal"] or "")[:10].replace(":", "-")
            by_day.setdefault(day, []).append(self._picture_row_to_dict(r))
        return by_day

    def uncertain_pictures(self) -> dict[str, dict]:
        """{UPN: {"sci", "family"}} of every master picture whose identification is
        still open — a group ("oplurus sp"), a probable / possible ID or a
        "? name" (engine/species_count.is_uncertain_id). For the Master Species
        Viewer's "Uncertain only" review and the master health count."""
        from engine.species_count import is_uncertain_id
        con = self._connect()
        try:
            rows = con.execute(
                'SELECT "UniquePictureName" AS upn, TRIM("WetSoortNaam") AS sci, '
                '"subject" AS subject, "certainty" AS certainty, '
                '"TargetPath" AS path FROM pictures '
                'WHERE "TargetPath" NOT LIKE "topics/%"').fetchall()
        except sqlite3.OperationalError:
            return {}
        out = {}
        for r in rows:
            if (r["certainty"] or "").strip().lower() in ("probable", "possible")                     or is_uncertain_id(r["subject"] or "", r["sci"] or ""):
                # the species folder's parent is its family: .../opluridae/oplurus sp/
                parts = [p for p in (r["path"] or "").replace("\\", "/").split("/") if p]
                out[r["upn"]] = {"sci": r["sci"] or "",
                                 "family": parts[-2] if len(parts) >= 2 else ""}
        return out

    def species_picker_rows(self) -> list[dict]:
        """Distinct species that actually have master pictures, for the Master
        Species Viewer's selector. Derived from the pictures table (always
        present, so every listed species has viewable content) rather than the
        optional species.csv mirror — and it is the master's own list, not a
        trip's SpeciesCollection. Returns
        [{"sci":.., "nl":.., "en":.., "n":..}] sorted by scientific name; nl/en
        are a representative (MAX) value per species so a blank on one picture
        doesn't win over a filled one."""
        con = self._connect()
        try:
            rows = con.execute(
                'SELECT TRIM("WetSoortNaam") AS sci, '
                '       MAX("NLSoortNaam")  AS nl, '
                '       MAX("EngSoortNaam") AS en, '
                '       COUNT(*)            AS n '
                'FROM pictures '
                'WHERE TRIM("WetSoortNaam") <> "" '
                # Topic pictures (landscapes) carry a topics/ leaf as WetSoortNaam
                # so the master can file them, but they are not species: keep them
                # out of the Master Species Viewer selector. See engine/topics.py.
                'AND "TargetPath" NOT LIKE "topics/%" '
                'GROUP BY LOWER(TRIM("WetSoortNaam")) '
                'ORDER BY sci COLLATE NOCASE').fetchall()
        except sqlite3.OperationalError:
            return []
        return [{"sci": r["sci"], "nl": r["nl"] or "", "en": r["en"] or "",
                 "n": r["n"]} for r in rows]

    def all_species_rows(self) -> list[dict]:
        """Every SPECIES-level taxon in the master species table (the species.csv
        mirror) — the Move-to-species target universe: any species ever seen, not
        only those that currently have pictures (that's species_picker_rows()).
        Returns [{"sci","nl","en","target_path"}] sorted by scientific name."""
        con = self._connect()
        try:
            rows = con.execute(
                'SELECT "ScientificName" AS sci, "DutchName" AS nl, '
                '"EnglishName" AS en, "TargetPath" AS target_path '
                'FROM species WHERE "Level" = ? AND TRIM("ScientificName") <> "" '
                # Topic leaves (topics/<topic>/<leaf>) are Level.SPECIES too, but
                # they are not taxa: exclude them from the move-to-species universe.
                # See engine/topics.py (is_topic_node / TOPICS_ROOT).
                'AND "TargetPath" NOT LIKE "topics/%" '
                'ORDER BY sci COLLATE NOCASE', ("Level.SPECIES",)).fetchall()
        except sqlite3.OperationalError:
            return []
        return [{"sci": r["sci"], "nl": r["nl"] or "", "en": r["en"] or "",
                 "target_path": r["target_path"] or ""} for r in rows]

    def gps_points_for_species(self, sci: str) -> list[dict]:
        """Signed-decimal GPS points for a species' master pictures, for the map
        distribution view. Returns [{"lat","lon","upn","place","country"}] — one per
        picture that has a parseable GPSPosition (DMS strings decoded via engine.geo).
        Pictures without GPS are simply absent (~40% of the master has none).
        "country" is the stored text; "place" falls back to it in the GUI language."""
        from engine.geo import parse_gps_dms
        from engine.countries import country_name, gui_language
        lang = gui_language()
        con = self._connect()
        rows = con.execute(
            'SELECT "UniquePictureName" AS upn, "GPSPosition" AS gps, '
            '       COALESCE(NULLIF(TRIM("Location"),""), '
            '                NULLIF(TRIM("City"),"")) AS place, '
            '       TRIM(COALESCE("Country","")) AS country '
            'FROM pictures '
            'WHERE LOWER(TRIM("WetSoortNaam")) = ? '
            '  AND TRIM(COALESCE("GPSPosition","")) <> ""',
            ((sci or "").strip().lower(),)).fetchall()
        out = []
        for r in rows:
            ll = parse_gps_dms(r["gps"])
            if ll:
                out.append({"lat": ll[0], "lon": ll[1], "upn": r["upn"],
                            "place": r["place"] or country_name(r["country"], lang),
                            "country": r["country"]})
        return out

    def jpg_picture_upns(self, sci: str) -> set[str]:
        """The species' pictures that have a real JPG (thumbnails don't count) —
        the pictures its website page can show."""
        con = self._connect()
        rows = con.execute(
            'SELECT DISTINCT p."UniquePictureName" AS upn'
            '  FROM pictures p JOIN files f'
            '    ON f."UniquePictureName" = p."UniquePictureName"'
            ' WHERE LOWER(TRIM(p."WetSoortNaam")) = ?'
            '   AND LOWER(f."WindowsExtension") IN ("jpg","jpeg")'
            "   AND LOWER(f.\"File:FileName\") NOT LIKE '%-small%'",
            ((sci or "").strip().lower(),)).fetchall()
        return {r["upn"] for r in rows}

    def species_row(self, sci: str) -> dict | None:
        """Resolve one species (case-insensitive scientific name) to
        {"sci","nl","en","target_path"} — used to look up a Move-to-species
        target's folder + canonical names."""
        con = self._connect()
        row = con.execute(
            'SELECT "ScientificName" AS sci, "DutchName" AS nl, '
            '"EnglishName" AS en, "TargetPath" AS target_path '
            'FROM species WHERE LOWER("ScientificName") = ?',
            ((sci or "").strip().lower(),)).fetchone()
        if row is None:
            return None
        return {"sci": row["sci"], "nl": row["nl"] or "", "en": row["en"] or "",
                "target_path": row["target_path"] or ""}

    def taxa_rows(self) -> list[dict]:
        """Every row of the biota tree table — all ranks, not just SPECIES — with
        the fields the Biota Browser needs to walk it: Level / names / Up / Leaves,
        the representative cover pointer (BestJPG under BestJPGPathName, falling
        back to TargetPath), and TargetPath itself (it embeds the taxonomic sort
        prefix, e.g. 'biota/animalia/chordata/aves/040 passeriformes/…', so sorting
        children by it reproduces the website's order rather than plain alphabetics).

        Leaves is stored as JSON in the DB → returned as a list. Topic nodes
        (topics/…) are excluded: they are not taxa. Returns [] on a master with no
        species table (very old masters)."""
        con = self._connect()
        try:
            rows = con.execute(
                'SELECT "Level" AS level, "ScientificName" AS sci, '
                '"DutchName" AS nl, "EnglishName" AS en, "Up" AS up, '
                '"Leaves" AS leaves, "BestJPG" AS best_jpg, '
                '"BestJPGPathName" AS best_dir, "TargetPath" AS target_path, '
                '"currentHighestRating" AS rate '
                'FROM species '
                'WHERE TRIM("ScientificName") <> "" '
                'AND "TargetPath" NOT LIKE "topics/%"').fetchall()
        except sqlite3.OperationalError:
            return []
        out = []
        for r in rows:
            raw = r["leaves"]
            try:
                leaves = json.loads(raw) if raw else []
            except Exception:
                leaves = []
            out.append({
                "level": r["level"] or "",
                "sci": r["sci"],
                "nl": r["nl"] or "",
                "en": r["en"] or "",
                "up": (r["up"] or "").strip(),
                "leaves": leaves,
                "best_jpg": (r["best_jpg"] or "").strip(),
                "best_dir": (r["best_dir"] or r["target_path"] or "").strip(),
                "target_path": (r["target_path"] or "").strip(),
                "rate": r["rate"] or 0,
            })
        return out

    def picture(self, upn: str) -> dict | None:
        con = self._connect()
        row = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName" = ?',
            (upn,)).fetchone()
        return self._picture_row_to_dict(row) if row else None

    def files_for_upns(self, upns: Iterable[str]) -> dict[str, dict]:
        """{File:FileName: row_dict} for every file row whose UPN is in `upns`."""
        upns = list(upns)
        if not upns:
            return {}
        con = self._connect()
        out: dict[str, dict] = {}
        # SQLite has a 999-default param limit; chunk to be safe.
        CHUNK = 500
        for i in range(0, len(upns), CHUNK):
            chunk = upns[i:i + CHUNK]
            placeholders = ", ".join(["?"] * len(chunk))
            rows = con.execute(
                f'SELECT * FROM files WHERE "UniquePictureName" IN ({placeholders})',
                chunk).fetchall()
            for r in rows:
                d = {k: r[k] for k in r.keys()}
                out[d["File:FileName"]] = d
        return out

    # ── Phase 2: DB-first writes + WAL-jsonl queue ────────────────────────────
    #
    # Write path (called on the GUI thread by the Rating Editor):
    #   apply_rating() appends a jsonl entry (intent-first, fsync), applies the
    #   field UPDATEs to SQLite, then nudges the background checkpoint worker.
    # The worker (own connection, see MasterCheckpointWorker) debounces, then
    # checkpoint()s: rewrite the affected master CSV(s) from the DB and truncate
    # the log. Crash recovery (recover_if_needed) replays the log on launch.

    def _read_jsonl(self) -> list[dict]:
        p = self._jsonl_path
        if not p.exists():
            return []
        out: list[dict] = []
        with open(p, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except Exception:
                    logger.warning("master checkpoint: skipping corrupt jsonl line")
        return out

    def _next_seq(self) -> int:
        if self._seq is None:
            self._seq = max((e.get("seq", 0) for e in self._read_jsonl()), default=0)
        self._seq += 1
        return self._seq

    def _append_jsonl(self, entry: dict) -> None:
        self._jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._jsonl_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    @staticmethod
    def _replay_picture(con: sqlite3.Connection, upn: str, fields: dict) -> None:
        sets, vals = [], []
        for col in ("Rating", "Label", "Rate"):
            if fields.get(col) is None:
                continue
            sets.append(f"{_quoted(col)}=?")
            vals.append(_coerce_rate(fields[col]) if col == "Rate" else fields[col])
        if not sets:
            return
        vals.append(upn)
        con.execute(
            f'UPDATE pictures SET {", ".join(sets)} WHERE "UniquePictureName"=?', vals)

    @staticmethod
    def _replay_file(con: sqlite3.Connection, fname: str, fields: dict) -> None:
        sets, vals = [], []
        for col in ("XMP:Rating", "XMP:Label"):
            if fields.get(col) is None:
                continue
            sets.append(f"{_quoted(col)}=?")
            vals.append(fields[col])
        if not sets:
            return
        vals.append(fname)
        con.execute(
            f'UPDATE files SET {", ".join(sets)} WHERE "File:FileName"=?', vals)

    def apply_rating(self, upn: str, *, rating=None, label=None, rate=None,
                     file_updates: dict | None = None) -> None:
        """Durably record a master re-rating. Order matters (WAL discipline):
        jsonl intent first (fsync), then the SQLite UPDATE, then nudge the
        checkpoint worker that rewrites the canonical CSV. file_updates maps
        File:FileName -> {"XMP:Rating": str|None, "XMP:Label": str|None}."""
        file_updates = file_updates or {}
        entry = {
            "ts": time.time(),
            "upn": upn,
            "pictures": {"Rating": _opt_str(rating), "Label": _opt_str(label),
                         "Rate": _opt_str(rate)},
            "files": {fn: {"XMP:Rating": _opt_str(v.get("XMP:Rating")),
                           "XMP:Label": _opt_str(v.get("XMP:Label"))}
                      for fn, v in file_updates.items()},
        }
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        con = self._connect()
        with con:
            self._replay_picture(con, upn, entry["pictures"])
            for fn, fields in entry["files"].items():
                self._replay_file(con, fn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()

    # ── generic row mutators (used by add/delete ops) ─────────────────────────
    @staticmethod
    def _set_picture_fields(con: sqlite3.Connection, upn: str, fields: dict) -> None:
        sets, vals = [], []
        for col, v in fields.items():
            sets.append(f"{_quoted(col)}=?")
            if col == "Files":
                vals.append(v if isinstance(v, str) else json.dumps(v or []))
            elif col == "Rate":
                vals.append(_coerce_rate(v))
            else:
                vals.append(v)
        if not sets:
            return
        vals.append(upn)
        con.execute(
            f'UPDATE pictures SET {", ".join(sets)} WHERE "UniquePictureName"=?', vals)

    @staticmethod
    def _set_file_fields(con: sqlite3.Connection, fname: str, fields: dict) -> None:
        sets, vals = [], []
        for col, v in fields.items():
            sets.append(f"{_quoted(col)}=?")
            vals.append(v)
        if not sets:
            return
        vals.append(fname)
        con.execute(
            f'UPDATE files SET {", ".join(sets)} WHERE "File:FileName"=?', vals)

    @staticmethod
    def _insert_file_row(con: sqlite3.Connection, row: dict) -> None:
        vals = [row.get(c, "") for c in DATA_FILE_FIELDS]
        con.execute(
            f'INSERT OR REPLACE INTO files ({_FILE_COLS_SQL}) '
            f'VALUES ({_FILE_PLACEHOLDERS})', vals)

    @staticmethod
    def _insert_species_row(con: sqlite3.Connection, row: dict) -> None:
        vals = []
        for c in SPECIES_FIELDS:
            v = row.get(c, "")
            if c in _SPEC_LIST_COLS:
                vals.append(v if isinstance(v, str) else json.dumps(v or []))
            elif c in _SPEC_NUM_COLS:
                vals.append(_coerce_int(v))
            else:
                vals.append(v)
        con.execute(
            f'INSERT OR REPLACE INTO species ({_SPEC_COLS_SQL}) '
            f'VALUES ({_SPEC_PLACEHOLDERS})', vals)

    @staticmethod
    def _drop_empty_row(con: sqlite3.Connection, name: str, updates: dict,
                        deleted: list) -> None:
        """Fold "remove species row `name` if it is left without pictures" into a
        pending (updates, deleted) pair: the row goes, and so does its entry in
        its parent's Leaves. Judged on the counts AFTER `updates`, so a caller
        dropping bottom-up (species, then its family) sees each level empty."""
        if name in deleted:
            return
        row = con.execute('SELECT * FROM species WHERE "ScientificName"=?',
                          (name,)).fetchone()
        if row is None:
            return
        n = updates.get(name, {}).get("iPictureCollectionCount",
                                      _coerce_int(row["iPictureCollectionCount"]))
        if _coerce_int(n) > 0:
            return
        deleted.append(name)
        updates.pop(name, None)
        parent = row["Up"] or ""
        prow = con.execute('SELECT "Leaves" FROM species WHERE "ScientificName"=?',
                           (parent,)).fetchone()
        if prow is None:
            return
        leaves = updates.get(parent, {}).get("Leaves")
        if leaves is None:
            leaves = json.loads(prow["Leaves"]) if prow["Leaves"] else []
        updates.setdefault(parent, {})["Leaves"] = [x for x in leaves if x != name]

    @staticmethod
    def _insert_picture_row(con: sqlite3.Connection, row: dict) -> None:
        vals = []
        for c in PICTURE_FIELDS:
            v = row.get(c, "")
            if c == "Files":
                vals.append(v if isinstance(v, str) else json.dumps(v or []))
            elif c == "Rate":
                vals.append(_coerce_rate(v))
            else:
                vals.append(v)
        con.execute(
            f'INSERT OR REPLACE INTO pictures ({_PIC_COLS_SQL}) '
            f'VALUES ({_PIC_PLACEHOLDERS})', vals)

    @staticmethod
    def _delete_pictures(con: sqlite3.Connection, upns) -> None:
        for u in upns:
            con.execute('DELETE FROM pictures WHERE "UniquePictureName"=?', (u,))

    @staticmethod
    def _delete_files(con: sqlite3.Connection, fnames) -> None:
        for f in fnames:
            con.execute('DELETE FROM files WHERE "File:FileName"=?', (f,))

    @staticmethod
    def _set_species_fields(con: sqlite3.Connection, sci: str, fields: dict) -> None:
        sets, vals = [], []
        for col, v in fields.items():
            sets.append(f"{_quoted(col)}=?")
            if col in _SPEC_LIST_COLS:
                vals.append(v if isinstance(v, str) else json.dumps(v or []))
            elif col in _SPEC_NUM_COLS:
                vals.append(_coerce_int(v))
            else:
                vals.append(v)
        if not sets:
            return
        vals.append(sci)
        con.execute(
            f'UPDATE species SET {", ".join(sets)} WHERE "ScientificName"=?', vals)

    @staticmethod
    def _delete_species(con: sqlite3.Connection, scinames) -> None:
        for s in scinames:
            con.execute('DELETE FROM species WHERE "ScientificName"=?', (s,))

    def _upn_has_jpg(self, con: sqlite3.Connection, upn: str) -> bool:
        row = con.execute(
            'SELECT 1 FROM files WHERE "UniquePictureName"=? AND '
            'LOWER("WindowsExtension") IN ("jpg","jpeg") LIMIT 1', (upn,)).fetchone()
        return row is not None

    # ── species groups: a species and its subspecies count once ──────────────
    def _species_group(self, sci: str) -> list[str]:
        """The lower-cased names that count as the same species as `sci`: its
        species and all that species' subspecies (engine/subspecies.py). Read
        from the species list once per MasterDB; [sci] when there are none."""
        groups = getattr(self, "_groups", None)
        if groups is None:
            from engine.subspecies import read_subspecies
            groups = {}
            subs = read_subspecies(Path(self.master_root) / "metadata" / "active" / "speciescollection.csv")
            for name, row in subs.items():
                g = groups.setdefault(row["SubspeciesOf"], {row["SubspeciesOf"]})
                g.add(name)
                groups[name] = g
            self._groups = groups
        sci = (sci or "").strip().lower()
        return sorted(groups.get(sci, {sci}))

    def _counting_pictures(self, con: sqlite3.Connection, names) -> int:
        """How many pictures of `names` count as a species: a certain picture of a
        real species (engine/species_count.py). A group's never do."""
        names = [n.strip().lower() for n in names if counts_as_species(n)]
        if not names:
            return 0
        marks = ",".join("?" * len(names))
        return con.execute(
            f'SELECT COUNT(*) FROM pictures WHERE LOWER(TRIM("WetSoortNaam")) IN ({marks})'
            + " AND LOWER(TRIM(COALESCE(\"certainty\", ''))) NOT IN ('probable', 'possible')",
            names).fetchone()[0]

    def _group_picture_count(self, con: sqlite3.Connection, sci: str) -> int:
        """Counting pictures of `sci`'s species group (species + its subspecies)."""
        return self._counting_pictures(con, self._species_group(sci))

    @staticmethod
    def _picture_counts(prow) -> bool:
        """Does this picture row count as a species?"""
        if prow is None:
            return False
        keys = prow.keys() if hasattr(prow, "keys") else ()
        cert = prow["certainty"] if "certainty" in keys else ""
        return counts_as_species(prow["WetSoortNaam"] or "", cert or "")

    @staticmethod
    def _picture_is_certain(prow) -> bool:
        keys = prow.keys() if prow is not None and hasattr(prow, "keys") else ()
        c = ((prow["certainty"] if "certainty" in keys else "") or "").strip().lower()
        return c not in ("probable", "possible")

    def _count_change_updates(self, con: sqlite3.Connection, sci: str, delta: int) -> dict:
        """Species-count changes when `sci` gains (+1) or loses (-1) ONE picture that
        counts, from the snapshot BEFORE the change. The row's own count is 1 while it
        has a counting picture; every ancestor moves by one when the species group
        (species + subspecies) starts or stops counting. {} when nothing changes."""
        updates: dict[str, dict] = {}
        chain = self._species_chain(con, sci)
        if not chain or not counts_as_species(sci):
            return updates
        own_before = self._counting_pictures(con, [sci]) > 0
        own_after = self._counting_pictures(con, [sci]) + delta > 0
        if own_before != own_after:
            updates[chain[0]["ScientificName"]] = {"iSpeciesCollectionCount": int(own_after)}
        grp = self._group_picture_count(con, sci)
        if (grp > 0) != (grp + delta > 0):
            step = 1 if delta > 0 else -1
            for a in chain[1:]:
                updates[a["ScientificName"]] = {
                    "iSpeciesCollectionCount": _coerce_int(a["iSpeciesCollectionCount"]) + step}
        return updates

    # ── species count maintenance for a no-JPG delete ─────────────────────────
    def _species_delete_updates(self, con: sqlite3.Connection, sci: str,
                                counts: bool = True):
        """Compute the species-table changes for removing ONE no-JPG picture of
        `sci`, from the pre-delete snapshot. Returns (updates, deleted) where
        updates is {ScientificName: {col: value}} and deleted is [ScientificName].

        Because no JPG is ever deleted, BestJPG / BestUPN / currentHighestRating /
        ...WithJPGs... are invariant; only iPictureCollectionCount changes on the
        species + ancestors, plus iSpeciesCollectionCount when the species empties
        (and the species row + its parent's Leaves entry are removed)."""
        updates: dict[str, dict] = {}
        deleted: list[str] = []
        sci = (sci or "").strip()
        if not sci:
            return updates, deleted
        row = con.execute(
            'SELECT * FROM species WHERE LOWER("ScientificName")=?',
            (sci.lower(),)).fetchone()
        if row is None:
            return updates, deleted   # species not tracked → just drop the rows
        sciname = row["ScientificName"]
        n_before = con.execute(
            'SELECT COUNT(*) FROM pictures WHERE LOWER(TRIM("WetSoortNaam"))=?',
            (sciname.lower(),)).fetchone()[0]
        n_left = max(n_before - 1, 0)
        emptied = (n_left == 0)
        # the species COUNT drops only when the whole group (species + its
        # subspecies) is left without pictures
        # `counts`: whether the deleted picture counts as a species. Only then
        # can the species (or, for the ancestors, its group) stop counting — and
        # it can while other, uncertain pictures stay (engine/species_count.py).
        count_updates = (self._count_change_updates(con, sciname, -1)
                         if counts else {})
        group_emptied = any(n != sciname for n in count_updates)

        # ancestor chain (pre-delete snapshot)
        chain = []
        up = row["Up"]
        seen = set()
        while up and up not in seen:
            seen.add(up)
            arow = con.execute(
                'SELECT * FROM species WHERE "ScientificName"=?', (up,)).fetchone()
            if arow is None:
                break
            chain.append(arow)
            up = arow["Up"]

        if emptied:
            deleted.append(sciname)
            parent = row["Up"]
            prow = next((a for a in chain if a["ScientificName"] == parent), None)
            if prow is not None:
                leaves = json.loads(prow["Leaves"]) if prow["Leaves"] else []
                updates.setdefault(parent, {})["Leaves"] = [
                    x for x in leaves if x != sciname]
        else:
            updates.setdefault(sciname, {})["iPictureCollectionCount"] = n_left
            if sciname in count_updates:
                updates[sciname].update(count_updates[sciname])

        for a in chain:
            u = updates.setdefault(a["ScientificName"], {})
            u["iPictureCollectionCount"] = _coerce_int(a["iPictureCollectionCount"]) - 1
            if group_emptied:
                u["iSpeciesCollectionCount"] = _coerce_int(a["iSpeciesCollectionCount"]) - 1
        return updates, deleted

    def _species_addjpg_updates(self, con: sqlite3.Connection, sci: str,
                                upn: str, fname: str, rel: str, pic_rate: int):
        """Species-table changes when a picture that had NO JPG gains its first
        one (add of a crop). Symmetric to _species_delete_updates: increment
        iPicturesWithJPGsCollection on the species + ancestors, and bump the
        best-pick (BestJPG/BestUPN/BestJPGPathName/currentHighestRating) on any
        node the new picture's rating now leads. Returns {ScientificName: {...}}."""
        updates: dict[str, dict] = {}
        sci = (sci or "").strip()
        if not sci:
            return updates
        row = con.execute(
            'SELECT * FROM species WHERE LOWER("ScientificName")=?',
            (sci.lower(),)).fetchone()
        if row is None:
            return updates
        chain = [row]
        up = row["Up"]
        seen = set()
        while up and up not in seen:
            seen.add(up)
            arow = con.execute(
                'SELECT * FROM species WHERE "ScientificName"=?', (up,)).fetchone()
            if arow is None:
                break
            chain.append(arow)
            up = arow["Up"]
        for a in chain:
            u = updates.setdefault(a["ScientificName"], {})
            u["iPicturesWithJPGsCollection"] = \
                _coerce_int(a["iPicturesWithJPGsCollection"]) + 1
            cur_best = _coerce_int(a["currentHighestRating"])
            if pic_rate > cur_best or not (a["BestJPG"] or ""):
                u["BestJPG"] = fname
                u["BestUPN"] = upn
                u["BestJPGPathName"] = rel
                u["currentHighestRating"] = pic_rate
        return updates

    def _species_chain(self, con: sqlite3.Connection, sci: str):
        """[species row, …ancestor rows to the root] for a scientific name, or []
        when the species isn't in the table. Shared shape with the delete/add
        count helpers."""
        sci = (sci or "").strip()
        if not sci:
            return []
        row = con.execute(
            'SELECT * FROM species WHERE LOWER("ScientificName")=?',
            (sci.lower(),)).fetchone()
        if row is None:
            return []
        chain = [row]
        up = row["Up"]
        seen = {row["ScientificName"]}
        while up and up not in seen:
            seen.add(up)
            arow = con.execute(
                'SELECT * FROM species WHERE "ScientificName"=?', (up,)).fetchone()
            if arow is None:
                break
            chain.append(arow)
            up = arow["Up"]
        return chain

    def _species_subtree(self, con: sqlite3.Connection, sciname: str) -> list[str]:
        """[sciname, …every descendant] via the Leaves adjacency list. The best-pick
        of a non-leaf node is the best of everything BELOW it, so a recompute has to
        see the whole subtree, not just the node's own pictures."""
        out: list[str] = []
        stack, seen = [sciname], {sciname}
        while stack:
            cur = stack.pop()
            out.append(cur)
            row = con.execute(
                'SELECT "Leaves" FROM species WHERE "ScientificName"=?',
                (cur,)).fetchone()
            if row is None:
                continue
            try:
                leaves = json.loads(row["Leaves"]) if row["Leaves"] else []
            except (ValueError, TypeError):
                leaves = []
            for lf in leaves:
                if lf and lf not in seen:
                    seen.add(lf)
                    stack.append(lf)
        return out

    def _recompute_best_pick(self, con: sqlite3.Connection, sciname: str, *,
                             exclude_upns=(), exclude_files=(),
                             prefer_upn: str = "") -> dict | None:
        """A species node's best-pick, recomputed across its whole subtree.

        Mirrors specieslib's bubble-up definition (specieslib.py:305-310):
        currentHighestRating is the best Rate among pictures that HAVE a JPG, and
        BestJPG/BestUPN/BestJPGPathName name that picture. Note specieslib only ever
        ratchets the value UP — `if BestJPG == "" or new > current` — so nothing in
        the engine can LOWER it when a JPG goes away. That is exactly what a delete
        does, which is why the delete path has to recompute rather than adjust.

        `prefer_upn` keeps the recompute STABLE. Top ratings tie (both 'aves' and
        'animalia' have several pictures at their maximum), and specieslib's ratchet
        breaks the tie by bubble-up ORDER, which a from-scratch max cannot reproduce.
        Without this, recomputing a node would swap its representative picture for a
        different, equally-rated one — a silent change to the site for no reason. So
        the incumbent wins any tie it is still part of; the pick moves only when it
        has to.

        Returns the four fields, or None when nothing under the node has a JPG left."""
        names = [n.lower() for n in self._species_subtree(con, sciname)]
        if not names:
            return None
        ex_upns = {(u or "").lower() for u in exclude_upns}
        ex_files = {(f or "").lower() for f in exclude_files}
        best: dict = {}      # upn -> _offer_jpg sort key (…, filename)
        meta: dict = {}      # upn -> (rate, relative species folder)
        CHUNK = 400          # an ancestor like 'aves' spans thousands of species
        for i in range(0, len(names), CHUNK):
            part = names[i:i + CHUNK]
            qs = ",".join("?" * len(part))
            rows = con.execute(
                'SELECT p."UniquePictureName" AS upn, p."Rate" AS rate,'
                '       p."TargetPath" AS rel, p."BestJPGPinned" AS pinned,'
                '       f."File:FileName" AS fname, f."ImageSize" AS size'
                '  FROM pictures p JOIN files f'
                '    ON f."UniquePictureName" = p."UniquePictureName"'
                f' WHERE LOWER(TRIM(p."WetSoortNaam")) IN ({qs})'
                '   AND LOWER(f."WindowsExtension") IN ("jpg","jpeg")', part).fetchall()
            for r in rows:
                upn = r["upn"] or ""
                if upn.lower() in ex_upns or (r["fname"] or "").lower() in ex_files:
                    continue
                _offer_jpg(best, upn, r["fname"], r["size"] or "", r["pinned"] or "")
                meta[upn] = (_coerce_rate(r["rate"]) or 0, r["rel"] or "")
        if not best:
            return None
        top = max(meta[u][0] for u in best)
        if prefer_upn in best and meta[prefer_upn][0] == top:
            winner = prefer_upn                  # incumbent still ties at the top
        else:
            winner = max((u for u in best if meta[u][0] == top), key=str)
        return {"BestJPG": best[winner][-1], "BestUPN": winner,
                "BestJPGPathName": meta[winner][1],
                "currentHighestRating": top}

    def _species_dropjpg_updates(self, con: sqlite3.Connection, sci: str, upn: str,
                                 fnames, *, lost_last_jpg: bool, upn_gone: bool,
                                 new_best_fname: str = "") -> dict:
        """Species rollups when a picture LOSES JPGs — the exact reverse of
        _species_addjpg_updates, and a thing the master never needed until now,
        because a JPG was never deleted.

        Two shapes, and they are genuinely different:

        * The picture KEEPS a real JPG (a redundant render was dropped). The best
          PICTURE of every node is unchanged and so is its rating — only the best
          FILE NAME needs re-pointing. No counter moves.
        * The picture loses its LAST JPG, or goes entirely. Now
          iPicturesWithJPGsCollection drops on the species and every ancestor, and
          any node whose best-pick named this picture has to find a new one.

        Only nodes that actually POINT at this picture are recomputed. An ancestor's
        currentHighestRating is the max over its subtree, so removing one picture can
        only disturb it when that picture WAS the max — and then the node names it."""
        updates: dict[str, dict] = {}
        fset = {(f or "").lower() for f in fnames}
        for a in self._species_chain(con, sci):
            name = a["ScientificName"]
            u: dict = {}
            if lost_last_jpg:
                u["iPicturesWithJPGsCollection"] = max(
                    _coerce_int(a["iPicturesWithJPGsCollection"]) - 1, 0)
            points_here = ((a["BestUPN"] or "") == upn
                           or (a["BestJPG"] or "").lower() in fset)
            if points_here:
                if not lost_last_jpg and new_best_fname:
                    u["BestJPG"] = new_best_fname     # same picture, same rating
                else:
                    pick = self._recompute_best_pick(
                        con, name,
                        exclude_upns={upn} if (upn_gone or lost_last_jpg) else (),
                        exclude_files=fset,
                        prefer_upn=(a["BestUPN"] or ""))
                    u.update(pick or {"BestJPG": "", "BestUPN": "",
                                      "BestJPGPathName": "",
                                      "currentHighestRating": 0})
            if u:
                updates[name] = u
        return updates

    def _species_move_updates(self, con: sqlite3.Connection,
                              source_sci: str, target_sci: str, counts: bool = True):
        """Species-table changes for moving ONE no-JPG picture from `source_sci`
        to `target_sci`. Returns (updates {ScientificName: {col: value}},
        deleted [ScientificName]) as ABSOLUTE values so they're safe to replay.

        Both taxonomy chains are diffed against the SAME pre-move snapshot and the
        per-node deltas summed, so any ancestor the two chains share nets to zero
        (the total picture count under, say, Aves doesn't change when a picture
        moves between two birds). This half covers the picture counts only:
        iPictureCollectionCount (all nodes) and, on a species emptying/
        un-emptying, iSpeciesCollectionCount + the parent's Leaves. When the
        picture has a JPG, _species_move_jpg_updates adds the JPG half.

        MUST be called BEFORE the picture row is reassigned (it counts pictures
        under each species to detect emptying)."""
        source_sci = (source_sci or "").strip()
        target_sci = (target_sci or "").strip()
        updates: dict[str, dict] = {}
        deleted: list[str] = []
        tgt_chain = self._species_chain(con, target_sci)
        if not tgt_chain:
            return updates, deleted   # target not tracked → nothing to roll up
        src_chain = self._species_chain(con, source_sci)

        rows_by_name = {r["ScientificName"]: r for r in src_chain + tgt_chain}

        # iPictureCollectionCount: −1 along the source chain, +1 along the target
        # chain (shared ancestors cancel).
        pic_delta: dict[str, int] = {}
        for r in src_chain:
            pic_delta[r["ScientificName"]] = pic_delta.get(r["ScientificName"], 0) - 1
        for r in tgt_chain:
            pic_delta[r["ScientificName"]] = pic_delta.get(r["ScientificName"], 0) + 1

        def _pic_count(sci: str) -> int:
            return con.execute(
                'SELECT COUNT(*) FROM pictures WHERE LOWER(TRIM("WetSoortNaam"))=?',
                (sci.lower(),)).fetchone()[0]

        source_empties = bool(src_chain) and (_pic_count(source_sci) - 1 <= 0)
        target_was_empty = (_pic_count(target_sci) == 0)
        # The species COUNT (engine/species_count.py): only a picture that counts
        # (certain, of a real species) can change it. Each row's own count is 1
        # while it has a counting picture; an ancestor moves by one when a species
        # group (species + subspecies) starts or stops counting — so a move inside
        # one group (carrion crow -> hooded crow) leaves the ancestors alone.
        spec_delta: dict[str, int] = {}
        own: dict[str, int] = {}
        if counts:
            same_group = self._species_group(source_sci) == self._species_group(target_sci)
            if src_chain and counts_as_species(source_sci):
                sname = src_chain[0]["ScientificName"]
                if self._counting_pictures(con, [source_sci]) - 1 <= 0:
                    own[sname] = 0
                if not same_group and self._group_picture_count(con, source_sci) - 1 <= 0:
                    for r in src_chain[1:]:
                        spec_delta[r["ScientificName"]] = spec_delta.get(r["ScientificName"], 0) - 1
            if counts_as_species(target_sci):
                tname = tgt_chain[0]["ScientificName"]
                if self._counting_pictures(con, [target_sci]) == 0:
                    own[tname] = 1
                if not same_group and self._group_picture_count(con, target_sci) == 0:
                    for r in tgt_chain[1:]:
                        spec_delta[r["ScientificName"]] = spec_delta.get(r["ScientificName"], 0) + 1

        for name, d in pic_delta.items():
            if d:
                cur = _coerce_int(rows_by_name[name]["iPictureCollectionCount"])
                updates.setdefault(name, {})["iPictureCollectionCount"] = cur + d
        for name, d in spec_delta.items():
            if d:
                cur = _coerce_int(rows_by_name[name]["iSpeciesCollectionCount"])
                updates.setdefault(name, {})["iSpeciesCollectionCount"] = cur + d
        for name, v in own.items():
            if name in spec_delta:       # a row that is both (a species above its subspecies)
                continue
            updates.setdefault(name, {})["iSpeciesCollectionCount"] = v

        # Parent Leaves: drop the emptied source, add the un-emptied target. Build
        # incrementally so a shared parent (moving between two species of one
        # genus) sees both edits.
        def _parent_leaves(parent_name: str) -> list:
            if parent_name in updates and "Leaves" in updates[parent_name]:
                return list(updates[parent_name]["Leaves"])
            praw = rows_by_name.get(parent_name)
            return json.loads(praw["Leaves"]) if praw and praw["Leaves"] else []

        if source_empties and len(src_chain) >= 2:
            parent = src_chain[1]["ScientificName"]
            leaves = [x for x in _parent_leaves(parent)
                      if x != src_chain[0]["ScientificName"]]
            updates.setdefault(parent, {})["Leaves"] = leaves
        if target_was_empty and len(tgt_chain) >= 2:
            parent = tgt_chain[1]["ScientificName"]
            leaves = _parent_leaves(parent)
            tname = tgt_chain[0]["ScientificName"]
            if tname not in leaves:
                leaves = leaves + [tname]
            updates.setdefault(parent, {})["Leaves"] = leaves

        # Mirror delete: an emptied source species row is removed (it re-creates on
        # a future add). Don't also emit field updates for a row we delete.
        if source_empties:
            sname = src_chain[0]["ScientificName"]
            deleted.append(sname)
            updates.pop(sname, None)

        return updates, deleted

    def _species_move_jpg_updates(self, con: sqlite3.Connection, prow,
                                  target_sci: str, target_rel: str, *,
                                  prefer_moved: bool = False) -> dict:
        """The JPG half of a move: what changes in the species table when a
        picture WITH a JPG goes from its species to `target_sci`. Computed from
        the pre-move snapshot, like _species_move_updates, and merged into it.

        Three kinds of node, because the two taxonomy chains share their top:

        * Only above the SOURCE: the picture leaves. iPicturesWithJPGsCollection
          drops, and a node whose best-pick IS this picture recomputes without it
          (the _species_dropjpg_updates rule).
        * Only above the TARGET: the picture arrives. The counter rises, and the
          picture takes the best-pick where its rating leads (the
          _species_addjpg_updates rule — a tie keeps the incumbent, unless
          `prefer_moved`, which undo uses to win its old place back).
        * SHARED (the genus, family, … both species sit under): the picture stays
          in the subtree, so nothing counts differently. Only its folder moved — a
          best-pick naming it gets the new BestJPGPathName.

        Plus both species' JPGmaps, which the species pages render from: the
        source's without this picture, the target's with its best JPG."""
        upn = prow["UniquePictureName"]
        source_sci = (prow["WetSoortNaam"] or "").strip()
        src_chain = self._species_chain(con, source_sci)
        tgt_chain = self._species_chain(con, target_sci)
        if not tgt_chain:
            return {}                    # same rule as _species_move_updates
        src_names = {r["ScientificName"] for r in src_chain}
        tgt_names = {r["ScientificName"] for r in tgt_chain}

        # The picture's public face, by the ONE rule (honours a human's pin).
        rows = con.execute(
            'SELECT "File:FileName" AS fname, "ImageSize" AS size FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,)).fetchall()
        pick: dict = {}
        sizes: dict = {}
        for r in rows:
            _offer_jpg(pick, upn, r["fname"], r["size"] or "", prow["BestJPGPinned"] or "")
            sizes[r["fname"]] = r["size"] or ""
        best_fname = pick[upn][-1] if upn in pick else ""
        rate = _coerce_rate(prow["Rate"]) or 0

        updates: dict[str, dict] = {}
        for a in src_chain:
            name = a["ScientificName"]
            points_here = (a["BestUPN"] or "") == upn
            if name in tgt_names:
                if points_here:
                    updates[name] = {"BestJPGPathName": target_rel}
                continue
            u = {"iPicturesWithJPGsCollection": max(
                _coerce_int(a["iPicturesWithJPGsCollection"]) - 1, 0)}
            if points_here:
                new_pick = self._recompute_best_pick(con, name, exclude_upns={upn})
                u.update(new_pick or {"BestJPG": "", "BestUPN": "",
                                      "BestJPGPathName": "",
                                      "currentHighestRating": 0})
            updates[name] = u
        for a in tgt_chain:
            name = a["ScientificName"]
            if name in src_names:
                continue
            u = {"iPicturesWithJPGsCollection":
                 _coerce_int(a["iPicturesWithJPGsCollection"]) + 1}
            if best_fname:
                cur = _coerce_int(a["currentHighestRating"])
                if (rate > cur or not (a["BestJPG"] or "")
                        or (prefer_moved and rate == cur)):
                    u.update({"BestJPG": best_fname, "BestUPN": upn,
                              "BestJPGPathName": target_rel,
                              "currentHighestRating": rate})
            updates[name] = u

        if src_chain:
            updates.setdefault(src_chain[0]["ScientificName"], {})["JPGmap"] = \
                self._species_jpgmap(con, source_sci, exclude={upn})
        if best_fname:
            updates.setdefault(tgt_chain[0]["ScientificName"], {})["JPGmap"] = \
                self._species_jpgmap(con, target_sci,
                                     override={upn: (best_fname, sizes.get(best_fname, ""))})
        return updates

    @staticmethod
    def _species_jpgmap(con: sqlite3.Connection, sci: str, *,
                        override: dict | None = None,
                        exclude: set | None = None,
                        exclude_files: set | None = None,
                        pin_override: dict | None = None,
                        size_override: dict | None = None) -> list:
        """DERIVE a species' JPGmap: ONE entry per picture — its LARGEST real JPG.

        NOT the picture's BestJPG, which is what I first used and which the user
        caught: 87 pictures carry a BestJPG that is not their biggest JPG, and 23 of
        those point at the 600x450 THUMBNAIL. Deriving from BestJPG faithfully
        propagated that error into JPGmap — it dropped 52 good _DxO renders (up to
        3000x2250) and left the page pointing at a thumbnail. The files table is the
        ground truth about what a picture actually has; BestJPG is a cached opinion
        about it, and a stale one. Derive from the truth.

        `-small` files are excluded: they are the website's thumbnails, never a page
        picture.

        The species page renders from this list, and until now it was only ever
        APPENDED to, by exactly one code path (the full pipeline read,
        projectlib.py:872). So a JPG added any other way — "Add new files for this
        picture", a fresh DxO render — became the picture's BestJPG and then never
        appeared on the page, because nothing put it in this list. Four such JPGs were
        invisible in the master. An append that fires from only one path is a fact
        waiting to go stale; deriving it cannot.

        ONE ENTRY PER PICTURE, deliberately. The old list held every JPG a picture
        had, so a picture with both an 800px original and a 2000px re-render offered
        the page two entries for the SAME photo — which is how you end up publishing
        the same bird twice, and how the pictures-with-JPGs counters get inflated. The
        page wants the best render of each picture, which is exactly BestJPG.

        Costs one query — no folder scan: the DB already knows every picture of the
        species and which of its JPGs is best.

        `override` (upn -> (filename, ImageSize)) / `exclude` (whole pictures) /
        `exclude_files` (individual filenames) let a caller derive the list for the
        state it is ABOUT to write: the journal entry is built before the DB is
        touched (crash safety), so a plain read cannot see a file still being
        inserted, or a picture — or a JPG — on its way out.

        `exclude_files` matters for a JPG delete specifically: dropping the picture
        would be wrong (it may keep other JPGs, and one of them becomes the page's
        entry), so the file has to leave the derivation on its own."""
        rows = con.execute(
            'SELECT f."UniquePictureName" AS upn, f."File:FileName" AS fname,'
            '       f."ImageSize" AS size, p."BestJPGPinned" AS pinned'
            '  FROM files f JOIN pictures p'
            '    ON p."UniquePictureName" = f."UniquePictureName"'
            ' WHERE LOWER(TRIM(p."WetSoortNaam"))=?'
            '   AND LOWER(f."WindowsExtension") IN ("jpg","jpeg")',
            ((sci or "").strip().lower(),)).fetchall()

        exf = {(f or "").lower() for f in (exclude_files or ())}
        pino = pin_override or {}
        # A JPG re-exported over its own name has a NEW pixel size that the row does
        # not carry yet (the journal entry is built before the write lands). Correcting
        # the SIZE and re-deriving beats handing in a pre-picked winner: the rule stays
        # the only thing that decides, so it still honours the pin and still compares
        # against the picture's other renders.
        szo = {(k or "").lower(): v for k, v in (size_override or {}).items()}
        best: dict = {}          # upn -> sort key + filename
        for r in rows:
            fname_r = r["fname"] or ""
            if fname_r.lower() in exf:
                continue
            upn_r = r["upn"]
            pin = pino[upn_r] if upn_r in pino else (r["pinned"] or "")
            size = szo.get(fname_r.lower(), r["size"])
            _offer_jpg(best, upn_r, fname_r, size, pin)
        for upn, (fname, size) in (override or {}).items():
            _offer_jpg(best, upn, fname, size)
        for upn in (exclude or ()):
            best.pop(upn, None)
        return sorted({v[-1] for v in best.values() if v[-1]})

    def _jpgmap_update(self, con: sqlite3.Connection, sci: str, **kw) -> dict:
        """{sci: {"JPGmap": [...]}} for the journal, or {} when there is nothing to
        say. Folded into whichever write is already happening, so the CSV follows."""
        sci = (sci or "").strip()
        if not sci:
            return {}
        return {sci: {"JPGmap": self._species_jpgmap(con, sci, **kw)}}

    def redistil_best_jpg(self, upn: str) -> tuple[str, str] | None:
        """Re-point a picture's BestJPG / JPGSize at its LARGEST real JPG.

        BestJPG is a cached opinion, and for 87 pictures it had gone stale — 23 of
        them naming the 600x450 THUMBNAIL as the picture's best image. Anything that
        trusts it (the website best-pick, the Species Viewer's rating sort, the
        "upgrade the best JPG" worklist) was being lied to. Returns (fname, size) when
        it changed, else None."""
        con = self._connect()
        prow = con.execute(
            'SELECT "BestJPG" b, "JPGSize" j, "BestJPGPinned" p FROM pictures'
            ' WHERE "UniquePictureName"=?', (upn,)).fetchone()
        pinned = (prow["p"] or "") if prow else ""
        rows = con.execute(
            'SELECT "File:FileName" AS fname, "ImageSize" AS size FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,)).fetchall()
        # The SAME rule the JPGmap derivation uses, so the two can never disagree
        # about which file is a picture's best — including which one a human pinned.
        pick: dict = {}
        sizes: dict = {}
        for r in rows:
            _offer_jpg(pick, upn, r["fname"], r["size"] or "", pinned)
            sizes[r["fname"]] = r["size"] or ""
        # No real JPG left → the picture HAS no best JPG, and saying so is the whole job.
        # Returning None here (the old behaviour) left a stale BestJPG naming a file that
        # no longer exists anywhere — "nothing to pick" is not the same as "nothing to do".
        fname = pick[upn][-1] if upn in pick else ""
        size = sizes.get(fname, "")
        if prow is None or ((prow["b"] or "") == fname and (prow["j"] or "") == size):
            return None
        fields = {"BestJPG": fname, "JPGSize": size}
        entry = {"op": "redistil_bestjpg", "ts": time.time(), "upn": upn,
                 "pictures": {upn: fields}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return fname, size

    def rebuild_species_jpgmap(self, sci: str) -> list:
        """Re-derive one species' JPGmap and persist it. Standalone entry point —
        used to heal the species whose list drifted before this was derived."""
        con = self._connect()
        jpgmap = self._species_jpgmap(con, sci)
        entry = {"op": "jpgmap", "ts": time.time(), "upn": "",
                 "species": {sci: {"JPGmap": jpgmap}}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_species_fields(con, sci, {"JPGmap": jpgmap})
        MasterCheckpointWorker.get(self.master_root).notify()
        return jpgmap

    def apply_jpg_replaced(self, upn: str, fname: str, image_size: str) -> bool:
        """A tracked JPG was replaced on disk, under its own name, with a DIFFERENT
        number of pixels.

        This used to assume the replacement was always BIGGER — the crop upgrade's
        case, "same picture, better render" — and concluded there was no JPGmap to edit
        and no best-pick to re-distil. That assumption is dead: PhotoLab re-exports a
        TIGHTER crop over the same name, and a JPG that shrinks may no longer be its
        picture's best one. So the size change is re-derived through the same single
        rule as everything else (`_offer_jpg`, pin included): the picture's
        BestJPG/JPGSize, the species' JPGmap, and the BestJPG filename of any
        species/ancestor whose best-pick IS this picture. The rating never moves —
        it is the same photograph.

        Journalled like every other master write, so the CSVs follow."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        sci = (prow["WetSoortNaam"] or "").strip()
        pinned = (prow["BestJPGPinned"] or "")

        # Re-distil from what the files table will hold once this write lands (the
        # journal entry is built before the row is updated, so a plain read still sees
        # the OLD size — the same reason the delete path needs its overrides).
        rows = con.execute(
            'SELECT "File:FileName" AS f, "ImageSize" AS s FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,)).fetchall()
        pick, sizes = {}, {}
        for r in rows:
            size = image_size if r["f"] == fname else (r["s"] or "")
            sizes[r["f"]] = size
            _offer_jpg(pick, upn, r["f"], size, pinned)
        new_best = pick[upn][-1] if upn in pick else (prow["BestJPG"] or "")

        pic_fields = {"BestJPG": new_best, "JPGSize": sizes.get(new_best, "")}
        spec_updates = self._jpgmap_update(
            con, sci, size_override={fname: image_size})
        for a in self._species_chain(con, sci):
            if (a["BestUPN"] or "") == upn and (a["BestJPG"] or "") != new_best:
                spec_updates.setdefault(a["ScientificName"], {})["BestJPG"] = new_best

        entry = {"op": "jpg_replaced", "ts": time.time(), "upn": upn,
                 "files": {fname: {"ImageSize": image_size}},
                 "pictures": {upn: pic_fields},
                 "species": spec_updates}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_file_fields(con, fname, {"ImageSize": image_size})
            self._set_picture_fields(con, upn, pic_fields)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    LOCATION_COLUMNS = ("Location", "City", "Municipality", "State", "Country")

    def apply_location_fields(self, updates: dict) -> int:
        """Set the place-name columns on MANY pictures at once: {upn: {field: val}}.

        Used by the reverse-geocode backfill, which fills in the pictures that have
        a coordinate but no place text at all. The sidecar is still the truth — the
        caller writes the XMP first — but the website, the maps and the viewers all
        read the master index, so without this the names would not appear anywhere
        until a full master re-read.

        ONE journal entry for the whole batch, deliberately: 2,415 separate entries
        would rewrite data_pictures.csv 2,415 times. Only the five location columns
        are writable here, so a caller cannot smuggle in a species or a rating."""
        clean = {}
        for upn, fields in (updates or {}).items():
            keep = {k: v for k, v in (fields or {}).items()
                    if k in self.LOCATION_COLUMNS}
            if keep:
                clean[upn] = keep
        if not clean:
            return 0
        con = self._connect()
        # Only UPNs the master actually holds — same filter apply_provenance uses.
        # A card Read geocodes pictures that are NOT in the master yet (they reach
        # it later, via Add to Master), so every one of those 352 updates matched
        # no row: the journal entry, the replay and a 44 MB data_pictures.csv
        # rewrite all ran to change nothing. That pointless rewrite is what hit
        # the Dropbox lock on 2026-08-17.
        present = {}
        for upn, fields in clean.items():
            if con.execute('SELECT 1 FROM pictures WHERE "UniquePictureName"=?',
                           (upn,)).fetchone() is not None:
                present[upn] = fields
        if not present:
            return 0
        clean = present
        entry = {"op": "set_location", "ts": time.time(), "pictures": clean}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in clean.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        # DEBUG, not INFO: internal bookkeeping of one batch out of many. The
        # caller reports the user-facing total ("Get location: wrote 352/352"),
        # and eight of these buried it in the log panel.
        logger.debug(f"master: set place names on {len(clean)} picture(s).")
        return len(clean)

    AI_COLUMNS = ("AIBox", "AISharpPct", "AIMeasured", "Rate")

    def apply_ai_measurement(self, updates: dict) -> int:
        """Set what the AI measured on MANY pictures at once: {upn: {field: val}},
        with the picture's Rate recomputed from it (engine/ai_points.py). Used by
        tools/svr_ai_measure_master.py. ONE journal entry per call, as
        apply_location_fields; only these four columns are writable, and UPNs the
        master lacks are skipped."""
        con = self._connect()
        present = {}
        for upn, fields in (updates or {}).items():
            keep = {k: v for k, v in (fields or {}).items() if k in self.AI_COLUMNS}
            if keep and con.execute('SELECT 1 FROM pictures WHERE "UniquePictureName"=?',
                                    (upn,)).fetchone() is not None:
                present[upn] = keep
        if not present:
            return 0
        entry = {"op": "set_ai", "ts": time.time(), "pictures": present}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in present.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        logger.debug(f"master: set the AI measurement on {len(present)} picture(s).")
        return len(present)

    def apply_provenance(self, prov_by_upn: dict) -> int:
        """Set pictures.GPSProcessingMethod — the provenance flag that grants the map
        permission to MOVE a hand-placed coordinate. {upn: method}. Journaled as ONE
        entry; UPNs the master lacks are skipped. Used by the place-sync backfill to
        reflect a sidecar's MANUAL into the master index, so a coordinate placed in an
        earlier session (mirrored coordinate-only) stays movable."""
        clean = {u: str(m).strip() for u, m in (prov_by_upn or {}).items()
                 if u and str(m or "").strip()}
        if not clean:
            return 0
        con = self._connect()
        present = {}
        for upn, method in clean.items():
            row = con.execute(
                'SELECT 1 FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
            if row is not None:
                present[upn] = {"GPSProcessingMethod": method}
        if not present:
            return 0
        entry = {"op": "provenance", "ts": time.time(), "pictures": present}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in present.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        # DEBUG for the same reason as set_location above: per-batch bookkeeping,
        # not a result. The place-sync caller reports the user-facing total.
        logger.debug(f"master: set provenance on {len(present)} picture(s).")
        return len(present)

    PICTURE_NAME_COLUMNS = ("NLSoortNaam", "EngSoortNaam")
    SPECIES_NAME_COLUMNS = ("DutchName", "EnglishName")

    def apply_species_names(self, pictures: dict, species: dict) -> tuple[int, int]:
        """Set the COPIES of the Dutch and English species names: on picture rows
        {upn: {NLSoortNaam/EngSoortNaam: name}} and species rows {sci:
        {DutchName/EnglishName: name}}. The species list (speciescollection.csv)
        is the truth; these copies are what the pages read, and a name edited in
        the list never reached them (2026-11-30: 2,065 pictures in 83 species —
        engine/species_name_copies.py works out which).

        ONE journal entry for the whole batch. Only these four name columns are
        writable here, so a caller cannot change a species or a counter; rows the
        master lacks are skipped. Returns (pictures, species) set."""
        pics = {u: {k: v for k, v in (f or {}).items() if k in self.PICTURE_NAME_COLUMNS}
                for u, f in (pictures or {}).items()}
        pics = {u: f for u, f in pics.items() if u and f}
        spec = {s: {k: v for k, v in (f or {}).items() if k in self.SPECIES_NAME_COLUMNS}
                for s, f in (species or {}).items()}
        spec = {s: f for s, f in spec.items() if s and f}
        con = self._connect()
        pics = {u: f for u, f in pics.items() if con.execute(
            'SELECT 1 FROM pictures WHERE "UniquePictureName"=?', (u,)).fetchone()}
        try:
            spec = {s: f for s, f in spec.items() if con.execute(
                'SELECT 1 FROM species WHERE "ScientificName"=?', (s,)).fetchone()}
        except sqlite3.OperationalError:      # a master without species.csv
            spec = {}
        if not pics and not spec:
            return 0, 0
        entry = {"op": "species_names", "ts": time.time()}
        if pics:
            entry["pictures"] = pics
        if spec:
            entry["species"] = spec
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in pics.items():
                self._set_picture_fields(con, upn, fields)
            for sci, fields in spec.items():
                self._set_species_fields(con, sci, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        logger.debug(f"master: species names on {len(pics)} picture(s), "
                     f"{len(spec)} species.")
        return len(pics), len(spec)

    def pictures_missing_place_or_provenance(self, from_date=None,
                                             to_date=None) -> list[dict]:
        """Master pictures carrying a coordinate whose place name OR provenance flag
        is not yet in the index: {upn, need_place, need_prov}. These are the pictures
        a coordinate-only geotag left half-mirrored — the place-sync backfill reads
        their sidecars and fills in whatever the sidecar already holds.

        Optionally restricted to a camera-timestamp range (an album's fromdate..todate),
        which is the sane scope: the provenance column is empty for almost every GPS
        picture in the master (cameras rarely record GPSProcessingMethod), so a
        master-wide run would read tens of thousands of camera sidecars to change the
        handful a person placed. Scoping to the album a user is fixing keeps it fast."""
        con = self._connect()
        # "No place name" = ALL five place columns empty. Location alone is the
        # sub-location, empty on most named pictures ("Texel, Netherlands" has a
        # City and a Country but no Location) — testing only it counted 14,240
        # pictures that already show a name on their card (backlog 1.17).
        no_place = "(" + " AND ".join(
            f'TRIM(COALESCE("{c}","")) = ""' for c in self.LOCATION_COLUMNS) + ")"
        where = ['TRIM(COALESCE("GPSPosition","")) <> ""',
                 f'({no_place} OR TRIM(COALESCE("GPSProcessingMethod","")) = "")']
        params: list = []
        if from_date and to_date:
            where.append('substr("DateTimeOriginal", 1, 10) BETWEEN ? AND ?')
            params += [self._day_key(from_date), self._day_key(to_date)]
        rows = con.execute(
            'SELECT "UniquePictureName" AS upn, '
            f'       {no_place} AS need_place, '
            '       (TRIM(COALESCE("GPSProcessingMethod","")) = "") AS need_prov '
            '  FROM pictures WHERE ' + ' AND '.join(where), params).fetchall()
        return [{"upn": r["upn"], "need_place": bool(r["need_place"]),
                 "need_prov": bool(r["need_prov"])}
                for r in rows if r["upn"]]

    # ── master add/delete operations (durable; mirror apply_rating's discipline)
    def taxon_lineage(self, sci: str) -> dict:
        """{'kingdom': 'animalia', 'phylum': 'chordata', …} for a master species.

        Walks the Up chain — the number of steps from a species to its kingdom VARIES
        (some taxa carry an order, some don't), so this cannot be a fixed number of hops.
        Higher taxa in the master carry a sequence prefix ('040 passeriformes'), but
        kingdom and phylum do not, and the Level column says what each rung is."""
        out: dict[str, str] = {}
        con = self._connect()
        cur, seen = (sci or "").strip(), set()
        while cur and cur not in seen:
            seen.add(cur)
            row = con.execute(
                'SELECT "Level" l, "ScientificName" s, "Up" u FROM species'
                ' WHERE LOWER("ScientificName")=?', (cur.lower(),)).fetchone()
            if row is None:
                break
            lvl = str(row["l"] or "").rsplit(".", 1)[-1].lower()   # Level.PHYLUM -> phylum
            if lvl and lvl not in out:
                out[lvl] = str(row["s"] or "").lower()
            cur = row["u"] or ""
        return out

    QUALIFIER_COLUMNS = ("subject", "malefemale", "ageintext", "summerwinter")

    def apply_description(self, upn: str, description: str,
                          file_updates: dict | None = None) -> bool:
        """Set a master picture's website description (the 'story').

        Writes the Description picture column and XMP:Description on its files,
        journalled like every other master write. The species page reads
        Description at render time, so this changes what is published but keeps no
        rollup to re-derive here. Only the Description column is writable through
        this door — a caller cannot smuggle another field in."""
        con = self._connect()
        prow = con.execute(
            'SELECT 1 FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        fields = {"Description": description}
        entry = {"op": "description", "ts": time.time(), "upn": upn,
                 "pictures": {upn: fields},
                 "files": dict(file_updates or {})}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_picture_fields(con, upn, fields)
            for fname, upd in (file_updates or {}).items():
                self._set_file_fields(con, fname, upd)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_qualifiers(self, upn: str, *, subject: str, malefemale: str,
                         ageintext: str, summerwinter: str,
                         file_updates: dict | None = None) -> bool:
        """Set a master picture's sex / age / plumage.

        The qualifier is a property of the PHOTOGRAPH, not of the determination — it is
        how the website shows the different forms of a species (a juvenile gull beside an
        adult). It moves the picture between the page's age/sex/plumage groups, and the
        page publishes one best photo per group, so this genuinely changes what is
        published — but it re-derives nothing here: the grouping is computed at render
        time, so there is no rollup to keep in step.

        Only the qualifier columns are writable, so a caller cannot smuggle a species
        change in through this door.

        Certainty (probable / possible) is read from the same keyword and IS counted:
        only a certain picture counts as a species (engine/species_count.py), so
        setting it can make the species start or stop counting. Those count changes
        go into the same journal entry — but no file moves: certainty is not a move."""
        from engine.species_count import certainty_of
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        certainty = certainty_of(subject)
        fields = {"subject": subject, "malefemale": malefemale,
                  "ageintext": ageintext, "summerwinter": summerwinter,
                  "certainty": certainty}
        counted_before = self._picture_counts(prow)
        counted_after = counts_as_species(prow["WetSoortNaam"] or "", certainty)
        spec_updates = {}
        if counted_before != counted_after:
            spec_updates = self._count_change_updates(
                con, (prow["WetSoortNaam"] or "").strip(), 1 if counted_after else -1)
        entry = {"op": "qualifiers", "ts": time.time(), "upn": upn,
                 "pictures": {upn: fields},
                 "files": dict(file_updates or {})}
        if spec_updates:
            entry["species"] = spec_updates
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_picture_fields(con, upn, fields)
            for fname, upd in (file_updates or {}).items():
                self._set_file_fields(con, fname, upd)
            for name, upd in spec_updates.items():
                self._set_species_fields(con, name, upd)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_gps(self, gps_by_upn: dict, *, method: str | None = None) -> int:
        """Mirror placed GPS into the master's pictures.GPSPosition — the same field
        the map and the No-GPS count read — so a geotag no longer lives ONLY in the
        sidecar (which is why the album overview had to re-read every sidecar to be
        current). `gps_by_upn` maps UPN -> (lat, lon); stored as decimal "lat, lon"
        (parse_gps_dms reads both DMS and decimal). Journaled as ONE entry, so a whole
        place-a-day action is a single quiescent write — no checkpoint race. Returns
        the number of pictures updated (UPNs not in the master are skipped).

        `method` also stamps pictures.GPSProcessingMethod (MANUAL for a human-placed
        fix). Provenance is what grants permission to MOVE a picture on the map; the
        map reads it from this master row, so without it a placed picture read as a
        camera fix on the next session and refused to move."""
        if not gps_by_upn:
            return 0
        con = self._connect()
        pics: dict = {}
        for upn, latlon in gps_by_upn.items():
            if not upn or not latlon:
                continue
            lat, lon = latlon
            if lat is None or lon is None:
                continue
            row = con.execute(
                'SELECT 1 FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
            if row is None:
                continue
            fields = {"GPSPosition": f"{lat}, {lon}"}
            if method:
                fields["GPSProcessingMethod"] = method
            pics[upn] = fields
        if not pics:
            return 0
        entry = {"op": "gps", "ts": time.time(), "pictures": pics, "files": {}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in pics.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return len(pics)

    def clear_gps(self, upns) -> int:
        """Undo of apply_gps + apply_location_fields: empty the coordinate, its
        provenance, the altitude and the place-name columns on these pictures —
        the master mirror of the viewer's "Remove GPS + place". The caller only
        passes pictures whose GPS was placed by hand (a camera fix is never
        removed). ONE journal entry; UPNs the master lacks are skipped."""
        con = self._connect()
        blank = {"GPSPosition": "", "GPSProcessingMethod": "", "GPSAltitude": ""}
        blank.update({c: "" for c in self.LOCATION_COLUMNS})
        pics = {}
        for upn in upns or ():
            if upn and con.execute('SELECT 1 FROM pictures WHERE "UniquePictureName"=?',
                                   (upn,)).fetchone() is not None:
                pics[upn] = dict(blank)
        if not pics:
            return 0
        entry = {"op": "gps", "ts": time.time(), "pictures": pics, "files": {}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in pics.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return len(pics)

    def apply_altitude(self, alt_by_upn: dict) -> int:
        """Mirror a placed altitude into the master's pictures.GPSAltitude —
        sibling to apply_gps, same shape. `alt_by_upn` maps UPN -> signed
        altitude in metres (negative = below sea level, e.g. a NAP polder
        shot); stored as a plain signed decimal. Journaled as ONE entry.
        Returns the number of pictures updated (UPNs not in the master are
        skipped)."""
        if not alt_by_upn:
            return 0
        con = self._connect()
        pics: dict = {}
        for upn, alt in alt_by_upn.items():
            if not upn or alt is None:
                continue
            row = con.execute(
                'SELECT 1 FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
            if row is None:
                continue
            pics[upn] = {"GPSAltitude": str(alt)}
        if not pics:
            return 0
        entry = {"op": "altitude", "ts": time.time(), "pictures": pics, "files": {}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in pics.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return len(pics)

    def consolidate_picture_gps(self, *, apply: bool = False) -> dict:
        """Backfill pictures.GPSPosition from the file rows' CAMERA coordinate, for every
        picture whose picture row is empty but whose files carry one.

        The master pipeline does not always copy a camera's fix up from the file EXIF to
        the picture level, so the picture row can read empty while the RAW/JPG holds a
        coordinate. Everything that reads pictures.GPSPosition — the species distribution
        map (gps_points_for_species) and the album No-GPS counts — then goes blind to that
        camera GPS. This copies it up so the picture table tells the whole truth.

        GPSProcessingMethod is left empty on purpose: these are CAMERA fixes, not places
        we set by hand, so they must stay un-draggable (empty = camera). apply=False just
        counts; True journals ONE entry, writes, and nudges the checkpoint so the master
        CSV catches up. Returns {"candidates": n, "applied": m}."""
        con = self._connect()
        empty = [r[0] for r in con.execute(
            'SELECT "UniquePictureName" FROM pictures '
            'WHERE TRIM(COALESCE("GPSPosition","")) = ""').fetchall()]
        updates: dict = {}
        CHUNK = 500
        for i in range(0, len(empty), CHUNK):
            chunk = empty[i:i + CHUNK]
            ph = ",".join("?" * len(chunk))
            rows = con.execute(
                f'SELECT "UniquePictureName" AS u, "Composite:GPSPosition" AS g '
                f'FROM files WHERE "UniquePictureName" IN ({ph}) '
                f'  AND TRIM(COALESCE("Composite:GPSPosition","")) <> ""', chunk).fetchall()
            for r in rows:
                u, g = r["u"], (r["g"] or "").strip()
                if u and g and u not in updates:
                    updates[u] = {"GPSPosition": g}
        if not apply or not updates:
            return {"candidates": len(updates), "applied": 0}
        entry = {"op": "gps", "ts": time.time(), "pictures": updates, "files": {}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for upn, fields in updates.items():
                self._set_picture_fields(con, upn, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return {"candidates": len(updates), "applied": len(updates)}

    def upns_with_camera_fix(self, upns) -> set:
        """Of these UPNs, the set whose RAW or JPG (not a sidecar) carries its own
        camera coordinate. Such a picture's position came from the camera, so it
        never gets the MANUAL (movable) flag — the place sync need not read its
        sidecar for that. One indexed query, chunked."""
        upns = [u for u in upns if u]
        out: set = set()
        if not upns:
            return out
        con = self._connect()
        CHUNK = 500
        for i in range(0, len(upns), CHUNK):
            chunk = upns[i:i + CHUNK]
            ph = ", ".join(["?"] * len(chunk))
            rows = con.execute(
                f'SELECT DISTINCT "UniquePictureName" AS upn FROM files '
                f'WHERE "UniquePictureName" IN ({ph}) '
                f'  AND LOWER(COALESCE("WindowsExtension","")) NOT IN ("xmp", "dop") '
                f'  AND TRIM(COALESCE("Composite:GPSPosition","")) <> ""', chunk).fetchall()
            out.update(r["upn"] for r in rows)
        return out

    def upns_with_gps(self, upns) -> set:
        """Of these UPNs, the set that has a non-empty GPSPosition in the master.
        One indexed query (chunked) — the fast replacement for re-reading each
        picture's sidecar to answer 'did we place a coordinate here?'."""
        upns = [u for u in upns if u]
        if not upns:
            return set()
        con = self._connect()
        out: set = set()
        CHUNK = 500
        for i in range(0, len(upns), CHUNK):
            chunk = upns[i:i + CHUNK]
            ph = ", ".join(["?"] * len(chunk))
            rows = con.execute(
                f'SELECT "UniquePictureName" AS upn FROM pictures '
                f'WHERE "UniquePictureName" IN ({ph}) '
                f'  AND TRIM(COALESCE("GPSPosition","")) <> ""', chunk).fetchall()
            out.update(r["upn"] for r in rows)
        return out

    def empty_taxa(self) -> list[str]:
        """Taxon rows with NO leaves and NO pictures anywhere beneath them.

        Deleting the last picture of a species removes the species row, but not the
        family that existed only to hold it — so `? phacelia` left behind an aphididae
        with no aphids in it, still claiming a picture count of 1. Residue like that is
        what turns up in a report months later and costs an evening."""
        con = self._connect()
        out = []
        for r in con.execute('SELECT "ScientificName" s, "Leaves" l FROM species'):
            try:
                leaves = json.loads(r["l"]) if r["l"] else []
            except (ValueError, TypeError):
                leaves = []
            if leaves:
                continue
            name = r["s"]
            n = con.execute(
                'SELECT COUNT(*) FROM pictures WHERE LOWER(TRIM("WetSoortNaam"))=?',
                (name.lower(),)).fetchone()[0]
            if n == 0:
                out.append(name)
        return out

    def prune_empty_taxon(self, sciname: str) -> bool:
        """Remove a taxon that holds nothing, and unhook it from its parent's Leaves.

        REFUSES if it has any leaf or any picture — a node that still holds something is
        not empty, and this is not a delete operator. Counts on the ancestors are left
        alone: they already carry pre-existing drift, and adjusting them here would be
        guessing at which of the two wrongs to correct."""
        con = self._connect()
        row = con.execute(
            'SELECT * FROM species WHERE "ScientificName"=?', (sciname,)).fetchone()
        if row is None:
            return False
        try:
            leaves = json.loads(row["Leaves"]) if row["Leaves"] else []
        except (ValueError, TypeError):
            leaves = []
        n = con.execute(
            'SELECT COUNT(*) FROM pictures WHERE LOWER(TRIM("WetSoortNaam"))=?',
            (sciname.lower(),)).fetchone()[0]
        if leaves or n:
            logger.warning(f"prune_empty_taxon: {sciname!r} is NOT empty "
                           f"({len(leaves)} leaf/leaves, {n} picture(s)) — refused.")
            return False

        spec_updates: dict = {}
        parent = row["Up"]
        if parent:
            prow = con.execute(
                'SELECT "Leaves" l FROM species WHERE "ScientificName"=?',
                (parent,)).fetchone()
            if prow is not None:
                try:
                    plv = json.loads(prow["l"]) if prow["l"] else []
                except (ValueError, TypeError):
                    plv = []
                if sciname in plv:
                    spec_updates[parent] = {
                        "Leaves": [x for x in plv if x != sciname]}

        entry = {"op": "prune_taxon", "ts": time.time(), "upn": "",
                 "species": spec_updates, "species_delete": [sciname]}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
            self._delete_species(con, [sciname])
        MasterCheckpointWorker.get(self.master_root).notify()
        logger.info(f"prune_empty_taxon: removed {sciname!r} (empty) and unhooked it "
                    f"from {parent!r}.")
        return True

    def apply_delete_upn(self, upn: str) -> list[str] | None:
        """Delete a whole picture (UPN) + its file rows from the master, and
        decrement species counts. Caller MUST have verified the UPN has no JPG
        and trashed/handles the physical files. Returns the deleted file names."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return None
        sci = prow["WetSoortNaam"] or ""
        fnames = [r["File:FileName"] for r in con.execute(
            'SELECT "File:FileName" FROM files WHERE "UniquePictureName"=?', (upn,))]
        had_jpg = self._upn_has_jpg(con, upn)     # snapshot BEFORE the rows go
        spec_updates, spec_deleted = self._species_delete_updates(
            con, sci, counts=self._picture_counts(prow))
        # The deleted picture's BestJPG must leave the species' JPGmap, or the page
        # keeps trying to render a file that is gone. Derived for the post-delete
        # state (exclude), and skipped when the species row itself is being removed.
        if sci and sci not in spec_deleted:
            # _species_delete_updates deliberately moves only iPictureCollectionCount,
            # because it was written when "a JPG is never deleted" made every other
            # rollup invariant. A JPG-bearing picture CAN now be deleted (a banner
            # export whose only file is the JPG), and then the JPG counters and the
            # best-pick move too. Different columns, so the two merge cleanly.
            if had_jpg:
                for s, fields in self._species_dropjpg_updates(
                        con, sci, upn, fnames,
                        lost_last_jpg=True, upn_gone=True).items():
                    spec_updates.setdefault(s, {}).update(fields)
            for s, fields in self._jpgmap_update(
                    con, sci, exclude={upn}).items():
                spec_updates.setdefault(s, {}).update(fields)
        entry = {"op": "delete_upn", "ts": time.time(), "upn": upn,
                 "pictures_delete": [upn], "files_delete": fnames,
                 "species": spec_updates, "species_delete": spec_deleted}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._delete_pictures(con, [upn])
            self._delete_files(con, fnames)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
            self._delete_species(con, spec_deleted)
        MasterCheckpointWorker.get(self.master_root).notify()
        return fnames

    def jpgs_for_upn(self, upn: str) -> list[dict]:
        """The picture's real JPGs (thumbnails excluded), biggest first, each flagged
        `best` (what publishes today) and `pinned` (what a human chose). What the
        'use this JPG' picker shows."""
        con = self._connect()
        prow = con.execute(
            'SELECT "BestJPG" b, "BestJPGPinned" p FROM pictures'
            ' WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return []
        best, pinned = (prow["b"] or ""), (prow["p"] or "")
        out = []
        for r in con.execute(
                'SELECT "File:FileName" AS fname, "ImageSize" AS size FROM files'
                ' WHERE "UniquePictureName"=?'
                '   AND LOWER("WindowsExtension") IN ("jpg","jpeg")', (upn,)):
            fn = r["fname"] or ""
            if "-small" in fn.lower():
                continue
            out.append({"fname": fn, "size": r["size"] or "",
                        "area": _area(r["size"] or ""),
                        "best": fn == best, "pinned": fn.lower() == pinned.lower()})
        out.sort(key=lambda d: -d["area"])
        return out

    def apply_pin_jpg(self, upn: str, fname: str) -> bool:
        """Pin (or, with fname="", un-pin) the JPG a human chose as this picture's
        public face.

        The pin is the ONLY thing a human writes here. BestJPG stays derived — from
        the pin when set, from area when not — so there is still exactly one rule
        (`_offer_jpg`) and no second opinion to go stale. Everything the choice can
        move is re-derived in the same durable write: the picture's BestJPG/JPGSize,
        the species' JPGmap (the page renders from it), and the BestJPG filename of
        any species/ancestor whose best-pick IS this picture — same picture, same
        rating, different file, so the rating never moves."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        sci = (prow["WetSoortNaam"] or "").strip()

        rows = con.execute(
            'SELECT "File:FileName" AS fname, "ImageSize" AS size FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,)).fetchall()
        names = {(r["fname"] or "").lower(): r for r in rows}
        if fname and fname.lower() not in names:
            logger.warning(f"apply_pin_jpg: {fname!r} is not a file of {upn!r}.")
            return False

        pick: dict = {}
        sizes: dict = {}
        for r in rows:
            _offer_jpg(pick, upn, r["fname"], r["size"] or "", fname)
            sizes[r["fname"]] = r["size"] or ""
        new_best = pick[upn][-1] if upn in pick else ""

        pic_updates = {"BestJPGPinned": fname, "BestJPG": new_best,
                       "JPGSize": sizes.get(new_best, "")}
        # pin_override, because the journal entry is built BEFORE the pin is written —
        # a plain read here would derive the page from the pin we are replacing.
        spec_updates = self._jpgmap_update(con, sci, pin_override={upn: fname})
        for a in self._species_chain(con, sci):
            if (a["BestUPN"] or "") == upn and (a["BestJPG"] or "") != new_best:
                spec_updates.setdefault(a["ScientificName"], {})["BestJPG"] = new_best

        entry = {"op": "pin_jpg", "ts": time.time(), "upn": upn,
                 "pictures": {upn: pic_updates}, "species": spec_updates}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._set_picture_fields(con, upn, pic_updates)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_delete_jpg(self, upn: str, fnames: list[str]) -> bool:
        """Delete one or more JPGs from a picture that SURVIVES the delete.

        NOT apply_delete_file, which was written for the no-JPG case and touches
        neither the picture's BestJPG, nor the species' JPGmap, nor the species
        counters — none of which a RAW delete can move, and every one of which a JPG
        delete does. Doing only some of them is how a species page ends up rendering
        a file that is no longer on disk.

        So all four move together, in one journal entry:
          * the picture's Files, BestJPG and JPGSize (re-distilled from what remains);
          * the species' JPGmap (re-derived, the deleted files excluded by name);
          * iPicturesWithJPGsCollection, when this was the picture's last JPG;
          * the best-pick of any species/ancestor that named the departing file."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        sci = (prow["WetSoortNaam"] or "").strip()
        gone = {(f or "").lower() for f in fnames}

        cur = json.loads(prow["Files"]) if prow["Files"] else []
        new_files = [f for f in cur if (f or "").lower() not in gone]

        # Deleting the very file a human pinned RELEASES the pin — otherwise the
        # picture keeps naming a file that is no longer there, and every derivation
        # would quietly fall back to area anyway while the CSV still claimed a choice.
        pinned = (prow["BestJPGPinned"] or "")
        if pinned.lower() in gone:
            pinned = ""

        rows = con.execute(
            'SELECT "File:FileName" AS fname, "ImageSize" AS size FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,)).fetchall()
        keep: dict = {}
        sizes: dict = {}
        any_jpg_left = False
        for r in rows:
            if (r["fname"] or "").lower() in gone:
                continue
            any_jpg_left = True                       # counts -small too, so that
            sizes[r["fname"]] = r["size"] or ""       # iPicturesWithJPGs* stays the
            _offer_jpg(keep, upn, r["fname"], r["size"] or "", pinned)  # mirror add
        new_best = keep[upn][-1] if upn in keep else ""
        lost_last = not any_jpg_left

        pic_updates = {"Files": new_files, "BestJPG": new_best,
                       "JPGSize": sizes.get(new_best, ""),
                       "BestJPGPinned": pinned}
        spec_updates = self._species_dropjpg_updates(
            con, sci, upn, fnames, lost_last_jpg=lost_last, upn_gone=False,
            new_best_fname=new_best)
        for s, fields in self._jpgmap_update(
                con, sci, exclude_files=gone,
                pin_override={upn: pinned}).items():   # the pin may have been released
            spec_updates.setdefault(s, {}).update(fields)
        if not rows:                 # its JPG rows were gone already, and so counted
            for fields in spec_updates.values():
                fields.pop("iPicturesWithJPGsCollection", None)

        entry = {"op": "delete_jpg", "ts": time.time(), "upn": upn,
                 "files_delete": list(fnames),
                 "pictures": {upn: pic_updates},
                 "species": spec_updates}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._delete_files(con, list(fnames))
            self._set_picture_fields(con, upn, pic_updates)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_delete_file(self, upn: str, fname: str) -> bool:
        """Delete ONE non-JPG file from a UPN that survives (keeps other files).
        Caller verifies non-JPG and that it isn't the last file."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        cur = json.loads(prow["Files"]) if prow["Files"] else []
        new_files = [f for f in cur if f != fname]
        entry = {"op": "delete_file", "ts": time.time(), "upn": upn,
                 "files_delete": [fname],
                 "pictures": {upn: {"Files": new_files}}}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._delete_files(con, [fname])
            self._set_picture_fields(con, upn, {"Files": new_files})
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_add_file(self, upn: str, file_row: dict) -> bool:
        """Attach one new file (a crop JPG) to an existing UPN. Picture-level
        distillation (Files, JPGSize/BestJPG when the new JPG is larger) is done
        here; species-level rollups (WithJPGs counts, best-pick bubbling) are the
        genuinely hard part and are left to the Recount backstop — callers should
        flag master rollups dirty after an add."""
        con = self._connect()
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?', (upn,)).fetchone()
        if prow is None:
            return False
        fname = file_row.get("File:FileName", "")
        if not fname:
            return False
        file_row = {**file_row, "UniquePictureName": upn}
        cur = json.loads(prow["Files"]) if prow["Files"] else []
        new_files = cur + [fname] if fname not in cur else cur
        pic_updates: dict = {"Files": new_files}
        is_jpg = file_row.get("WindowsExtension", "").lower() in ("jpg", "jpeg")
        had_jpg = self._upn_has_jpg(con, upn)   # pre-insert snapshot
        pinned = (prow["BestJPGPinned"] or "")
        if is_jpg and not pinned:
            # A pinned picture keeps the JPG the human chose — a newly ingested render
            # being BIGGER is exactly the case the pin exists to overrule.
            new_size = file_row.get("ImageSize", "")
            if _area(new_size) >= _area(prow["JPGSize"] or ""):
                pic_updates["JPGSize"] = new_size
                pic_updates["BestJPG"] = fname
        spec_updates = {}
        if is_jpg and not had_jpg:
            rel = (prow["TargetPath"] or prow["BestJPGPathName"] or "").strip()
            spec_updates = self._species_addjpg_updates(
                con, prow["WetSoortNaam"] or "", upn, fname, rel,
                _coerce_rate(prow["Rate"]) or 0)
        if is_jpg:
            # THE PAGE RENDERS FROM JPGmap, and nothing but the full pipeline read
            # ever appended to it — so a JPG added here became the picture's BestJPG
            # and was then never shown. Re-derive the species' list from what the DB
            # will hold once this write lands (hence the override: the journal entry
            # is built before the row is updated). This is the whole "upgrade the best
            # JPG" loop, which was quietly half-broken.
            sci = prow["WetSoortNaam"] or ""
            for s, fields in self._jpgmap_update(
                    con, sci,
                    override={upn: (fname, file_row.get("ImageSize", ""))}).items():
                spec_updates.setdefault(s, {}).update(fields)
        entry = {"op": "add_file", "ts": time.time(), "upn": upn,
                 "files_insert": {fname: file_row},
                 "pictures": {upn: pic_updates},
                 "species": spec_updates}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._insert_file_row(con, file_row)
            self._set_picture_fields(con, upn, pic_updates)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
        MasterCheckpointWorker.get(self.master_root).notify()
        return True

    def apply_move_species(self, upn: str, *, picture_fields: dict,
                           file_updates: dict | None = None,
                           prefer_moved: bool = False,
                           new_species: list[dict] | None = None,
                           drop_if_empty: list[str] | None = None) -> None:
        """Durably reassign a master picture to another species. This is a plain
        generic field update — the picture's species names + TargetPath, and each
        file's path fields — so the generic _replay_sections handles crash
        recovery (no new replay op). The picture counts of both taxonomy chains
        roll in the same write (_species_move_updates); when the picture has a
        JPG, so do the JPG counters, best-picks and JPGmaps
        (_species_move_jpg_updates). jsonl intent first (fsync), then SQLite,
        then nudge the checkpoint worker.

        `new_species`: species-table rows (top group first) for a target the
        master has never had — inserted in the SAME journal entry, so a crash
        leaves either the whole move or none of it. The topmost row joins its
        (existing) parent's Leaves.

        `prefer_moved` and `drop_if_empty` are for UNDO: on a rating tie the
        moved picture wins its old best-pick back, and rows the move created
        (`drop_if_empty`, bottom first) go again once they hold no picture — so
        a move followed by its undo leaves the species table as it was."""
        file_updates = file_updates or {}
        new_species = new_species or []
        con = self._connect()
        # Roll the species counts BEFORE the picture row is reassigned (the count
        # helper detects a species emptying/un-emptying by counting its pictures).
        prow = con.execute(
            'SELECT * FROM pictures WHERE "UniquePictureName"=?',
            (upn,)).fetchone()
        source_sci = (prow["WetSoortNaam"] if prow else "") or ""
        target_sci = picture_fields.get("WetSoortNaam", "") or ""

        def _rollups():
            # a move keeps the picture's certainty; each side's NAME is checked
            # inside (a group on either side never counts)
            updates, deleted = self._species_move_updates(
                con, source_sci, target_sci, counts=self._picture_is_certain(prow))
            if prow is not None and self._upn_has_jpg(con, upn):
                jpg_updates = self._species_move_jpg_updates(
                    con, prow, target_sci,
                    picture_fields.get("TargetPath", "") or "",
                    prefer_moved=prefer_moved)
                for name, fields in jpg_updates.items():
                    if name not in deleted:
                        updates.setdefault(name, {}).update(fields)
            if new_species:
                top = new_species[0]
                parent = top.get("Up", "")
                prow_p = con.execute('SELECT "Leaves" FROM species WHERE "ScientificName"=?',
                                     (parent,)).fetchone()
                leaves = updates.get(parent, {}).get("Leaves")
                if leaves is None:
                    leaves = json.loads(prow_p["Leaves"]) if prow_p and prow_p["Leaves"] else []
                if top["ScientificName"] not in leaves:
                    updates.setdefault(parent, {})["Leaves"] = list(leaves) + [top["ScientificName"]]
            for name in drop_if_empty or []:
                self._drop_empty_row(con, name, updates, deleted)
            return updates, deleted

        if new_species:
            # The rollups read the species chains from the database, so the new
            # rows have to be there while they are worked out — inserted inside a
            # transaction that is then rolled back. The real insert follows, after
            # the journal entry (intent first, as everywhere).
            box: dict = {}

            class _DryRun(Exception):
                pass
            try:
                with con:
                    for r in new_species:
                        self._insert_species_row(con, r)
                    box["r"] = _rollups()
                    raise _DryRun
            except _DryRun:
                pass
            spec_updates, spec_deleted = box["r"]
        else:
            spec_updates, spec_deleted = _rollups()

        entry = {"op": "move_species", "ts": time.time(), "upn": upn,
                 "pictures": {upn: picture_fields},
                 "files": file_updates,
                 "species_insert": {r["ScientificName"]: r for r in new_species},
                 "species": spec_updates,
                 "species_delete": spec_deleted}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        try:
            with con:
                for r in new_species:
                    self._insert_species_row(con, r)
                self._set_picture_fields(con, upn, picture_fields)
                for fn, fields in file_updates.items():
                    self._set_file_fields(con, fn, fields)
                for sci, fields in spec_updates.items():
                    self._set_species_fields(con, sci, fields)
                self._delete_species(con, spec_deleted)
        except Exception:
            # The SQLite write was rolled back (with con) but the jsonl intent is
            # still on disk — and every checkpoint replays the whole log in one
            # transaction, so a single bad entry would block ALL future
            # checkpoints. Drop it before re-raising so a failed move stays
            # local and recoverable.
            self._drop_jsonl_seq(entry["seq"])
            raise
        MasterCheckpointWorker.get(self.master_root).notify()

    def apply_restore(self, picture: dict, files: list[dict]) -> None:
        """Undo support: re-insert a previously-deleted picture row + its file
        rows (shaped like the query API returns).

        The species rollups the delete moved come back in the SAME journal entry —
        the exact inverse of apply_delete_upn: the picture count on the species and
        its groups, the species count when the group starts counting again, and,
        for a picture with a JPG, the JPG counter, the best-pick (when it leads)
        and the species' JPGmap. Without the JPGmap a restored photo is back in
        the viewer but never on its page — the page renders from that list.

        Exception: a delete that EMPTIED its species removed the species row; there
        is no row to put numbers in, so that case is still left to Count Species."""
        upn = picture.get("UniquePictureName", "")
        con = self._connect()
        picture = self._restored_picture(con, picture, files)
        spec_updates = self._species_restore_updates(con, picture, files)
        entry = {"op": "restore", "ts": time.time(), "upn": upn,
                 "pictures_insert": {upn: picture},
                 "files_insert": {fr.get("File:FileName", ""): fr for fr in files},
                 "species": spec_updates}
        with self._append_lock:
            entry["seq"] = self._next_seq()
            self._append_jsonl(entry)
        with con:
            self._insert_picture_row(con, picture)
            for fr in files:
                self._insert_file_row(con, fr)
            for s, fields in spec_updates.items():
                self._set_species_fields(con, s, fields)
        MasterCheckpointWorker.get(self.master_root).notify()

    def _restored_picture(self, con: sqlite3.Connection, snapshot: dict,
                          files: list[dict]) -> dict:
        """The picture row a restore writes. A picture that was deleted comes back
        as it was. A picture still in the master (one of its files was deleted)
        keeps its row as it is NOW, and only gains the returning files: writing the
        old row back undid every star, colour and move made since, and listed files
        that were deleted later and are still in the trash (2026-12-29)."""
        upn = snapshot.get("UniquePictureName", "")
        row = con.execute('SELECT * FROM pictures WHERE "UniquePictureName"=?',
                          (upn,)).fetchone()
        if row is None:
            return snapshot
        now = self._picture_row_to_dict(row)
        back = {fr.get("File:FileName", ""): fr for fr in files}
        have = list(now["Files"])
        now["Files"] = have + [f for f in back if f not in have]
        # A pin released because its file was deleted comes back with that file.
        pin = snapshot.get("BestJPGPinned", "") or ""
        if not now.get("BestJPGPinned") and pin.lower() in {f.lower() for f in back}:
            now["BestJPGPinned"] = pin
        sizes = {r["f"]: r["s"] or "" for r in con.execute(
            'SELECT "File:FileName" AS f, "ImageSize" AS s FROM files'
            ' WHERE "UniquePictureName"=? AND LOWER("WindowsExtension") IN ("jpg","jpeg")',
            (upn,))}
        sizes.update({f: fr.get("ImageSize", "") or "" for f, fr in back.items()
                      if (fr.get("WindowsExtension") or "").lower() in ("jpg", "jpeg")})
        pick: dict = {}
        for f, size in sizes.items():
            _offer_jpg(pick, upn, f, size, now.get("BestJPGPinned", "") or "")
        if upn in pick:
            now["BestJPG"] = pick[upn][-1]
            now["JPGSize"] = sizes[now["BestJPG"]]
            now["BestJPGPathName"] = (now.get("BestJPGPathName") or now.get("TargetPath")
                                      or snapshot.get("BestJPGPathName", ""))
        return now

    def _species_restore_updates(self, con: sqlite3.Connection, picture: dict,
                                 files: list[dict]) -> dict:
        """Species-table changes for putting ONE deleted picture back, from the
        pre-insert snapshot (the journal entry is written before the rows land).

        Two shapes: the whole picture comes back (it was deleted), or only some of
        its files do (Delete JPG / Delete file — the picture row still exists).
        {} when the picture's species is not in the table."""
        upn = picture.get("UniquePictureName", "")
        sci = (picture.get("WetSoortNaam") or "").strip()
        chain = self._species_chain(con, sci)
        if not chain:
            return {}
        whole = con.execute('SELECT 1 FROM pictures WHERE "UniquePictureName"=?',
                            (upn,)).fetchone() is None
        updates: dict[str, dict] = {}
        if whole:
            for a in chain:
                updates[a["ScientificName"]] = {
                    "iPictureCollectionCount": _coerce_int(a["iPictureCollectionCount"]) + 1}
            if counts_as_species(sci, picture.get("certainty", "") or ""):
                for s, fields in self._count_change_updates(con, sci, +1).items():
                    updates.setdefault(s, {}).update(fields)

        def _jpg(fr) -> bool:
            return (fr.get("WindowsExtension") or "").lower() in ("jpg", "jpeg")

        back = [fr for fr in files if _jpg(fr)]
        if not back:
            return updates
        # The picture's JPGs once the restore lands: what it still has + what returns.
        have = [] if whole else [dict(r) for r in con.execute(
            'SELECT "File:FileName", "ImageSize" FROM files WHERE "UniquePictureName"=?'
            ' AND LOWER("WindowsExtension") IN ("jpg","jpeg")', (upn,))]
        pinned = picture.get("BestJPGPinned", "") or ""
        pick: dict = {}
        sizes: dict = {}
        for fr in have + back:
            fn = fr.get("File:FileName", "")
            sizes[fn] = fr.get("ImageSize", "") or ""
            _offer_jpg(pick, upn, fn, sizes[fn], pinned)
        best = pick[upn][-1] if upn in pick else ""
        if not best:
            return updates
        if not have:              # the picture regains its first JPG
            rel = (picture.get("TargetPath") or picture.get("BestJPGPathName") or "").strip()
            for s, fields in self._species_addjpg_updates(
                    con, sci, upn, best, rel,
                    _coerce_rate(picture.get("Rate")) or 0).items():
                updates.setdefault(s, {}).update(fields)
        else:                     # another of its JPGs may stand for it again
            for a in chain:
                if (a["BestUPN"] or "") == upn and (a["BestJPG"] or "") != best:
                    updates.setdefault(a["ScientificName"], {})["BestJPG"] = best
        for s, fields in self._jpgmap_update(
                con, sci, override={upn: (best, sizes[best])},
                exclude_files=[fr.get("File:FileName", "") for fr in have]).items():
            updates.setdefault(s, {}).update(fields)
        return updates

    # ── checkpoint (CSV catch-up) ─────────────────────────────────────────────
    def _rewrite_pictures_csv(self, con: sqlite3.Connection, target: Path) -> None:
        from engine.picturecsv import Pictures
        p = Pictures(None)
        for r in con.execute("SELECT * FROM pictures ORDER BY rowid"):
            d = self._picture_row_to_dict(r)
            p.UniquePictureName_dict[d["UniquePictureName"]] = d
        # Same guard as species. Pictures/files survived 2026-07-14 only because their
        # inserts happened to have committed before the checkpoint read them — they were
        # one thread-scheduling accident away from the identical fate.
        _guard_not_emptying(target, len(p.UniquePictureName_dict), "picture")
        tmp = target.with_suffix(target.suffix + ".tmp")
        p.picturefile = str(tmp)
        p.write_project_summary()
        _replace_with_retry(tmp, target)

    def _rewrite_files_csv(self, con: sqlite3.Connection, target: Path) -> None:
        from engine.filecsv import Files
        from engine.handling import file_list_is_relative
        from utils.paths import relative_to_root
        # The cache holds full paths (resolved on load). Write them back in the
        # form the file is in — relative stays relative (it used to come back
        # full after any master edit), full stays full until the conversion tool.
        relative = file_list_is_relative(target, self.master_root)
        f = Files(None)
        for r in con.execute("SELECT * FROM files ORDER BY rowid"):
            d = {k: r[k] for k in r.keys()}
            if relative:
                for col in ("WindowsFileName", "File:Directory"):
                    d[col] = relative_to_root(d.get(col) or "", self.master_root)
            f.files_dict[d["File:FileName"]] = d
        _guard_not_emptying(target, len(f.files_dict), "file")
        tmp = target.with_suffix(target.suffix + ".tmp")
        f.filename = str(tmp)
        f.write_project_files()
        _replace_with_retry(tmp, target)

    def _species_row_to_dict(self, row: sqlite3.Row) -> dict:
        """Shape a species DB row for the CSV writer: Leaves/JPGmap JSON → list
        (DictWriter renders ['a', 'b']); Level stays the 'Level.SPECIES' string;
        counts stay ints. Reproduces the pipeline's writeSpeciesInfo format."""
        d = {}
        for col in SPECIES_FIELDS:
            v = row[col]
            if col in _SPEC_LIST_COLS:
                try:
                    d[col] = json.loads(v) if v else []
                except Exception:
                    d[col] = []
            else:
                d[col] = v
        return d

    def _rewrite_species_csv(self, con: sqlite3.Connection, target: Path) -> None:
        import csv
        rows = con.execute("SELECT * FROM species ORDER BY rowid").fetchall()
        _guard_not_emptying(target, len(rows), "species")
        tmp = target.with_suffix(target.suffix + ".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=SPECIES_FIELDS, quoting=csv.QUOTE_MINIMAL, delimiter=";")
            writer.writeheader()
            for r in rows:
                writer.writerow(self._species_row_to_dict(r))
        _replace_with_retry(tmp, target)

    @staticmethod
    def _entry_is_stale(e: dict, pics_mtime: float, files_mtime: float,
                        spec_mtime: float) -> bool:
        """True when ANY section of this entry targets a CSV that has been rewritten
        past it. The entry is one logical write, so one stale section voids all of it —
        applying the rest is what leaves a picture naming a file that does not exist."""
        ts = e.get("ts", 0.0)
        if (e.get("pictures") or e.get("pictures_insert") or e.get("pictures_delete")) \
                and ts <= pics_mtime:
            return True
        if (e.get("files") or e.get("files_insert") or e.get("files_delete")) \
                and ts <= files_mtime:
            return True
        if (e.get("species") or e.get("species_insert") or e.get("species_delete")) \
                and ts <= spec_mtime:
            return True
        return False

    def _replay_sections(self, con: sqlite3.Connection, e: dict,
                         pics_mtime: float, files_mtime: float,
                         spec_mtime: float) -> tuple[bool, bool, bool]:
        """Apply a generic add/delete entry's sections, each gated by its target
        CSV's mtime (Phase 2 stale-drop). Returns (dirty_pics, dirty_files,
        dirty_species)."""
        ts = e.get("ts", 0.0)
        dp = df = ds = False

        pics = e.get("pictures") or {}
        pins = e.get("pictures_insert") or {}
        pdel = e.get("pictures_delete") or []
        if pics or pins or pdel:
            if ts > pics_mtime:
                for upn, row in pins.items():
                    self._insert_picture_row(con, row)
                for upn, fields in pics.items():
                    self._set_picture_fields(con, upn, fields)
                self._delete_pictures(con, pdel)
                dp = True
            else:
                logger.warning(f"master checkpoint: dropping stale pictures op "
                               f"{e.get('op')} for {e.get('upn')}")

        fset = e.get("files") or {}
        fins = e.get("files_insert") or {}
        fdel = e.get("files_delete") or []
        if fset or fins or fdel:
            if ts > files_mtime:
                for fn, fields in fset.items():
                    self._set_file_fields(con, fn, fields)
                for fn, row in fins.items():
                    self._insert_file_row(con, row)
                self._delete_files(con, fdel)
                df = True
            else:
                logger.warning(f"master checkpoint: dropping stale files op "
                               f"{e.get('op')} for {e.get('upn')}")

        sins = e.get("species_insert") or {}
        sset = e.get("species") or {}
        sdel = e.get("species_delete") or []
        if sins or sset or sdel:
            if ts > spec_mtime:
                for sci, row in sins.items():      # first: the updates may name them
                    self._insert_species_row(con, row)
                for sci, fields in sset.items():
                    self._set_species_fields(con, sci, fields)
                self._delete_species(con, sdel)
                ds = True
            else:
                logger.warning(f"master checkpoint: dropping stale species op "
                               f"{e.get('op')} for {e.get('upn')}")
        return dp, df, ds

    def _drop_jsonl_seq(self, seq: int) -> None:
        """Remove one entry (by seq) from the pending-writes log — used to undo a
        jsonl intent whose SQLite write failed, so a bad entry can't poison every
        future checkpoint."""
        keep = [e for e in self._read_jsonl() if e.get("seq") != seq]
        tmp = self._jsonl_path.with_suffix(self._jsonl_path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for e in keep:
                fh.write(json.dumps(e) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        from utils.atomic_replace import replace_with_retry
        replace_with_retry(tmp, self._jsonl_path)

    def _truncate_jsonl(self, processed_max_seq: int) -> None:
        """Drop entries up to processed_max_seq, preserving any appended during
        the checkpoint (seq strictly greater)."""
        keep = [e for e in self._read_jsonl()
                if e.get("seq", 0) > processed_max_seq]
        tmp = self._jsonl_path.with_suffix(self._jsonl_path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for e in keep:
                fh.write(json.dumps(e) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        from utils.atomic_replace import replace_with_retry
        replace_with_retry(tmp, self._jsonl_path)

    def checkpoint(self) -> int:
        """Replay pending entries into the DB (those newer than the affected CSV
        mtime; older ones are stale conflicts → dropped) and atomically rewrite
        the dirty master CSV(s) from the DB. Returns the number of entries
        processed. Thread-safe via the class-level checkpoint lock."""
        with MasterDB._checkpoint_lock:
            entries = self._read_jsonl()
            if not entries:
                return 0
            con = self._connect()
            pics_csv, files_csv = self._pictures_csv(), self._files_csv()
            spec_csv = self._species_csv()

            # The stale gate must fire for a FOREIGN rewrite of a master CSV only.
            # Our own checkpoint rewrite is not one: it regenerates the CSV *from
            # the DB*, so a journalled write is either already in that file or
            # still pending in the DB, and replaying it is idempotent either way.
            # Without this, a batch journalled WHILE the previous checkpoint was
            # writing the 44 MB data_pictures.csv came back with a ts older than
            # the CSV we ourselves had just produced, and was voided wholesale
            # (2026-08-17, geocode backfill: 2 of 7 entries dropped).
            #
            # _written_mtime is stamped ONLY by the rewrite below, so it means
            # "this exact file came out of a checkpoint". rebuild() DROPs the meta
            # table, so after a rebuild-from-CSV the key is gone and the gate is
            # strict again — an imported CSV is authoritative and must still void
            # older entries.
            meta = self._meta(con)

            def _gate_mtime(csv_path: Path, key: str) -> float:
                if not csv_path.exists():
                    return 0.0
                on_disk = self._csv_mtime(csv_path)
                if on_disk and meta.get(f"{key}_written_mtime") == on_disk:
                    return 0.0  # we wrote this file — nothing foreign happened
                return csv_path.stat().st_mtime

            pics_mtime = _gate_mtime(pics_csv, "pictures_csv")
            files_mtime = _gate_mtime(files_csv, "files_csv")
            spec_mtime = _gate_mtime(spec_csv, "species_csv")
            max_seq = max(e.get("seq", 0) for e in entries)
            dirty_pics = dirty_files = dirty_species = False
            with con:
                for e in entries:
                    ts = e.get("ts", 0.0)
                    if e.get("op", "rate") == "rate":
                        # Phase-2 re-rating entry (flat pictures + files{fname})
                        pic = e.get("pictures")
                        if pic and any(v is not None for v in pic.values()):
                            if ts > pics_mtime:
                                self._replay_picture(con, e["upn"], pic)
                                dirty_pics = True
                            else:
                                logger.warning(
                                    f"master checkpoint: dropping stale pictures entry "
                                    f"for {e.get('upn')} (older than {pics_csv.name})")
                        fls = e.get("files") or {}
                        if fls:
                            if ts > files_mtime:
                                for fname, fields in fls.items():
                                    self._replay_file(con, fname, fields)
                                dirty_files = True
                            else:
                                logger.warning(
                                    f"master checkpoint: dropping stale files entry "
                                    f"for {e.get('upn')} (older than {files_csv.name})")
                    else:
                        # add/delete op (generic, keyed sections). ALL-OR-NOTHING:
                        # an entry is ONE logical write, and the per-section stale
                        # gate used to drop its sections independently. On 2026-07-14
                        # that dropped the files_insert of an ingested DxO render while
                        # applying the picture update that named it — leaving BestJPG
                        # pointing at a file with no row anywhere. If any part of an
                        # entry is stale, the whole write is void.
                        if self._entry_is_stale(e, pics_mtime, files_mtime, spec_mtime):
                            logger.warning(
                                f"master checkpoint: dropping the WHOLE stale entry "
                                f"{e.get('op')} for {e.get('upn')} (a CSV was rewritten "
                                f"past it) — a partial replay would corrupt the master.")
                            continue
                        dp, df, ds = self._replay_sections(
                            con, e, pics_mtime, files_mtime, spec_mtime)
                        dirty_pics |= dp
                        dirty_files |= df
                        dirty_species |= ds
            if dirty_pics:
                self._rewrite_pictures_csv(con, pics_csv)
            if dirty_files:
                self._rewrite_files_csv(con, files_csv)
            if dirty_species and spec_csv.exists():
                self._rewrite_species_csv(con, spec_csv)
            # Refresh stored mtimes for whatever we rewrote so the next
            # is_stale() check doesn't see our own write as an external change.
            # _written_mtime records the SAME string, marking the file as ours so
            # the gate above can tell our rewrite from a foreign one next time.
            updates = []
            if dirty_pics:
                m = self._csv_mtime(pics_csv)
                updates += [("pictures_csv_mtime", m), ("pictures_csv_written_mtime", m)]
            if dirty_files:
                m = self._csv_mtime(files_csv)
                updates += [("files_csv_mtime", m), ("files_csv_written_mtime", m)]
            if dirty_species and spec_csv.exists():
                m = self._csv_mtime(spec_csv)
                updates += [("species_csv_mtime", m), ("species_csv_written_mtime", m)]
            if updates:
                with con:
                    con.executemany(
                        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                        updates)
            self._truncate_jsonl(max_seq)
            n = len(entries)
            # DEBUG: the checkpoint worker is debounced and lands SECONDS after the
            # action that triggered it, so at INFO it arrived after the "✅ …
            # complete" line and read like unfinished work. Failures still warn.
            logger.debug(f"master checkpoint: {n} pending write(s) flushed to CSV.")
            return n

    def recover_if_needed(self) -> int:
        """On launch: if the pending-writes log is non-empty, flush it. Safe to
        call after ensure_fresh() on the warm thread."""
        if self.pending_count() > 0:
            logger.info("master: pending CSV writes found at launch — checkpointing.")
            return self.checkpoint()
        return 0

    # ── stats (for the Database settings dialog) ──────────────────────────────
    def pending_count(self) -> int:
        return len(self._read_jsonl())

    def pending_oldest_ts(self) -> float | None:
        tss = [e.get("ts") for e in self._read_jsonl() if e.get("ts")]
        return min(tss) if tss else None

    def meta_value(self, key: str) -> str | None:
        try:
            con = self._connect()
            row = con.execute(
                "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row["value"] if row else None
        except sqlite3.OperationalError:
            return None

    def file_count(self) -> int:
        con = self._connect()
        try:
            return con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        except sqlite3.OperationalError:
            return 0


# ── background checkpoint worker ────────────────────────────────────────────────

class MasterCheckpointWorker:
    """One daemon thread per master root that debounces master writes into a
    single CSV rewrite. It owns its own MasterDB (sqlite connections are
    thread-affine), so the GUI thread never blocks on the ~85k/178k-row CSV
    rewrite. notify() coalesces rapid star-clicks; flush() runs a synchronous
    checkpoint (Database dialog's "Flush now" / shutdown)."""

    _instances: dict[str, "MasterCheckpointWorker"] = {}
    _registry_lock = threading.Lock()

    @classmethod
    def get(cls, master_root) -> "MasterCheckpointWorker":
        key = str(master_root)
        with cls._registry_lock:
            w = cls._instances.get(key)
            if w is None:
                w = cls(master_root)
                cls._instances[key] = w
            return w

    def __init__(self, master_root):
        self.master_root = str(master_root)
        self._wake = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="MasterCheckpoint", daemon=True)
        self._thread.start()

    def notify(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        db = MasterDB(self.master_root)   # own connection, created in-thread
        while True:
            self._wake.wait()
            # Debounce: keep waiting until writes go quiet for the interval.
            debounce = _checkpoint_debounce_seconds()
            while True:
                self._wake.clear()
                if self._wake.wait(timeout=debounce):
                    continue
                break
            try:
                db.checkpoint()
            except Exception as e:
                logger.error(f"master checkpoint worker failed: {e}", exc_info=True)

    def flush(self) -> int:
        """Synchronous checkpoint on the caller's thread (fresh connection)."""
        return MasterDB(self.master_root).checkpoint()
