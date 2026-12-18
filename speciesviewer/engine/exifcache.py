# Global EXIF read cache for Read Directory (bin/sv2ReadDirExif.py).
#
# Why: exiftool's cost is per-FILE overhead (~15-35 ms), not bytes — measured
# 2026-05-23, size-independent. A full-trip scan (e.g. Kreta: ~3000 readable
# files) is ~50-70 s, and the folder is re-scanned many times during editing.
# Caching exiftool's per-file output makes a re-scan re-read only the handful of
# files that actually changed.
#
# Two buckets, keyed differently on purpose:
#   immutable (RAW + HEIC) — bytes never change in this workflow, so key by
#     filename+size. A byte-identical copy in another folder (trip vs master,
#     day folder vs whole-trip scan) reuses the same entry.
#   mutable (xmp, jpg, png, mov, aae, ...) — edited in place, so key by
#     path+size+mtime. An edit re-reads; an untouched file is a hit.
#
# What is cached is exiftool's RAW per-file dict (minus location/time-specific
# keys), NOT the processed CSV row — the row-building in sv2ReadDirExif stays the
# single source of truth and runs fresh every time. On a hit the current file's
# path keys are injected before processing.
#
# Stored in SQLite under the per-machine cache dir (see "storage" below): a
# day's read costs its own files, never the size of everything read before.

import configparser
import hashlib
import json
import os
import sqlite3
import time
import zlib
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from utils.exiftool_path import exe as exiftool_exe

logger = logging.getLogger("speciesviewer")

CACHE_VERSION = 1
CACHE_BACKUPS = 3     # only to find and remove the old JSON cache's .bak ring

# LRU retention for the day/trip cache: an entry not seen (hit OR re-written)
# within this many days is evicted on the next scan. Because the mutable bucket
# is keyed by path (updated in place, never version-churned), the only thing
# that grows is the set of distinct paths ever scanned — old trips' files, plus
# deleted ones — so a last-seen sweep keeps the cache trip-sized. 90 days is a
# deliberately generous net: comfortably longer than a trip stays open, and the
# only cost of a wrong eviction is one re-read (the cache is a pure optimization
# with a size/mtime/fingerprint guard, so it can never serve a stale value).
# Applied to the day/trip cache only; the master cache is rebuilt wholesale by
# Rescan, so it is intentionally left unpruned.
CACHE_TTL_DAYS = 90


def _epoch_day():
    """Whole days since the epoch — day-granularity is plenty for a 90-day TTL
    and keeps the stamp small/stable across same-day re-scans."""
    return int(time.time() // 86400)

# exiftool common args used by every read path (sv2ReadDirExif, rescan, and the
# spawned parallel workers). Kept in ONE place so the parallel workers read
# byte-identically to the primary helper. -G group names + UTF-8 for both file
# contents and filenames (see sv2ReadDirExif for the full rationale).
COMMON_ARGS = ["-G", "-charset", "utf8", "-charset", "filename=utf8"]

# Bytes never change → name+size key (enables cross-folder / cross-copy reuse).
# NOTE: dng is deliberately NOT here — DxO/PureRaw DeepPRIME DNGs are bulky and
# recreatable from the RAW (PhotoLab regenerates them for free), so we don't
# read or store them in the master (DENY below). They're cleaned locally by the
# normal trip-delete (recreatable, RAW is in the master).
#
# heic is NOT here either, and must never be put back. A RAW's metadata lives in
# a sidecar, so the RAW's own bytes really are constant — but a HEIC carries its
# rating, colour, species and caption INSIDE the file, and SpeciesViewer,
# Lightroom and PhotoLab all write them there (preview_provider._write_into_heic;
# see the HEIC set in utils/raw_extensions.py). A name+size key cannot see such
# an edit, and the edits are routinely size-neutral: changing a rating from 4 to
# 1 rewrote the bytes and left the size identical to the byte, so partition()
# reported a HIT and served the old rating forever — the file said 2, the cache
# said 5, and Read Directory kept copying the stale value into data_files.csv.
# In the mutable bucket the path+size+mtime key catches it. The cost is losing
# cross-copy reuse for HEIC (a master HEIC's entry no longer serves its trip
# copy), which is a re-read of a few hundred files and the right trade for not
# serving a value the file no longer holds.
IMMUTABLE_EXTENSIONS = {"orf", "nef", "cr2", "cr3", "arw", "rw2", "raf"}
# exiftool does NOT emit rows for these in a recursive scan (verified: 1482 .dop
# and the .ini files produced 0 rows on Kreta). Never feed them — an explicit
# file list would otherwise create spurious rows the dir-scan never produced.
# dng: excluded by policy (bulky, recreatable). dop is read separately as a
# copy-only sidecar (see sv2's .dop pass) so the DxO recipe travels with the RAW.
DENY_EXTENSIONS = {"dop", "dng", "ini", "txt", "ico", "html", "lrcat", "lrdata"}
# Everything else readable (xmp, jpg, jpeg, png, mov, aae, ...) is treated as
# mutable and keyed by path+size+mtime.

# Housekeeping sub-directories that never hold original pictures — pruned from
# the scan just like dot-folders, so their contents don't produce "duplicate
# file" noise (e.g. a hand-made _dup_trash quarantine of trashed duplicates).
# Matches engine.trip_delete_scan.SKIP_DIRS (+ _dup_trash). Compared lowercased.
SKIP_DIRS = {"facebook", "frozen", "metadata", ".preview_cache", ".trash",
             ".thumbnails", "thumbs", "_dup_trash"}

# Location/time-specific keys: never trusted from cache, re-derived per file.
_VOLATILE_EXIF_KEYS = {
    "SourceFile", "File:Directory", "File:FileName",
    "File:FileModifyDate", "File:FileInodeChangeDate", "File:FileAccessDate",
    "File:FileSize", "File:FilePermissions",
}


def field_fingerprint(selected_fields):
    """Stamp of the field list an entry was captured under. A change here
    (e.g. a new field added to SELECTED_FIELDS) makes every entry a miss, so
    the next run re-reads — handles schema evolution without serving a value
    that was never captured."""
    blob = " ".join(selected_fields).encode("utf-8")
    return hashlib.sha1(blob).hexdigest()[:8]


def exif_cache_path(config):
    """exif_cache.sqlite in the local EXIF cache dir (per-machine SSD by default;
    relocatable via Manage Caches). Used by day/trip Read Directory.

    Historically lived under <master>/metadata/cache (Dropbox, shared across
    machines); it is now per-machine so master scans no longer churn Dropbox.
    `config` is kept in the signature for callers but no longer used here."""
    from utils.cache_paths import cache_root
    return str(cache_root("exif") / "exif_cache.sqlite")


def legacy_json_path(path):
    """The JSON file the cache was kept in until 2026-12, next to `path`."""
    return os.path.join(os.path.dirname(path), "exif_cache.json")


def master_cache_path(config):
    """LEFTOVER: where the removed *Rescan master EXIF cache* wrote. Nothing
    reads it any more; kept only so Manage Caches can show and clear an old
    file still on a machine. `config` kept for signature compat."""
    from utils.cache_paths import cache_root
    return str(cache_root("exif") / "exif_cache_master.json")


# ── storage ──────────────────────────────────────────────────────────────────
#
# One SQLite file, one row per cached file. Until 2026-12 the cache was ONE JSON
# file loaded and rewritten whole on every Read Directory: at 232 MB (195k
# files, every trip read in the last 90 days) that was ~5 s of a 7-file day's
# 8 s. Here a day costs what its own files cost — a lookup per file and a write
# per changed file (measured 0.13 s for 900 files) — however big the history.
#
# The exif dict is stored as zlib-compressed JSON: 141 MB instead of 726 MB as
# plain text for the same 195k entries, and a few µs per row to unpack.
#
# Changes are held in one transaction until save_cache() commits it. A run that
# fails, or a --no-cache run (persist=False, never saved), therefore leaves the
# file exactly as it was.

_SCHEMA = """
CREATE TABLE IF NOT EXISTS immutable (
    k TEXT PRIMARY KEY, fp TEXT, seen INTEGER, exif BLOB);
CREATE TABLE IF NOT EXISTS mutable (
    k TEXT PRIMARY KEY, fp TEXT, size INTEGER, mtime INTEGER, seen INTEGER,
    exif BLOB);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def _pack(exif):
    return zlib.compress(
        json.dumps(exif, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 1)


def _unpack(blob):
    return json.loads(zlib.decompress(blob).decode("utf-8"))


class ExifCache:
    """The cache behind partition()/update()/prune_expired()/save_cache().
    Open with load_cache(path) (the file) or new_cache() (in memory, nothing
    kept). One thread: the batch step that opened it."""

    def __init__(self, path=":memory:"):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self.dirty = False
        self.db = sqlite3.connect(path, timeout=30)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.executescript(_SCHEMA)
            self.db.commit()
        except sqlite3.Error:
            self.db.close()          # let go of the file, so it can be set aside
            raise

    # -- lookups / writes (inside the open transaction) --
    def get_immutable(self, key):
        r = self.db.execute(
            "SELECT fp, seen, exif FROM immutable WHERE k=?", (key,)).fetchone()
        return None if r is None else {"fp": r[0], "seen": r[1], "exif": r[2]}

    def get_mutable(self, key):
        r = self.db.execute(
            "SELECT fp, size, mtime, seen, exif FROM mutable WHERE k=?",
            (key,)).fetchone()
        return None if r is None else {"fp": r[0], "size": r[1], "mtime": r[2],
                                       "seen": r[3], "exif": r[4]}

    def touch(self, bucket, key, day):
        self.db.execute(f"UPDATE {bucket} SET seen=? WHERE k=?", (day, key))
        self.dirty = True

    def put_immutable(self, key, fp, exif, day):
        self.db.execute("INSERT OR REPLACE INTO immutable VALUES (?,?,?,?)",
                        (key, fp, day, _pack(exif)))
        self.dirty = True

    def put_mutable(self, key, fp, size, mtime, exif, day):
        self.db.execute("INSERT OR REPLACE INTO mutable VALUES (?,?,?,?,?,?)",
                        (key, fp, size, mtime, day, _pack(exif)))
        self.dirty = True

    def delete_older_than(self, cutoff):
        """At most once a day: the sweep reads the whole table, and a day's
        repeated re-reads would each pay for it."""
        today = str(_epoch_day())
        r = self.db.execute("SELECT v FROM meta WHERE k='pruned'").fetchone()
        if r and r[0] == today:
            return 0
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('pruned', ?)", (today,))
        self.dirty = True
        n = 0
        for bucket in ("immutable", "mutable"):
            n += self.db.execute(
                f"DELETE FROM {bucket} WHERE seen < ?", (cutoff,)).rowcount
        return n

    def clear(self):
        self.db.execute("DELETE FROM immutable")
        self.db.execute("DELETE FROM mutable")
        self.dirty = True

    def count(self):
        return sum(self.db.execute(f"SELECT COUNT(*) FROM {b}").fetchone()[0]
                   for b in ("immutable", "mutable"))

    # -- end of the run --
    def commit(self):
        if self.dirty:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('updated', ?)",
                            (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),))
            self.db.commit()
        was = self.dirty
        self.dirty = False
        return was

    def close(self):
        try:
            self.db.rollback()          # anything not saved is not kept
            self.db.close()
        except sqlite3.Error:
            pass

    def __del__(self):
        self.close()


def new_cache():
    """An empty cache that lives in memory only: --no-cache reads through it
    and nothing is kept."""
    return ExifCache(":memory:")


def load_cache(path):
    """Open the cache file. The first time, the JSON cache of before 2026-12 is
    moved in (once, ~10 s for a large one) and then removed, with its old .bak
    ring and any temp files an interrupted save left. A file that cannot be
    opened is set aside and started empty: the cache is rebuildable, a lost one
    costs one re-read of the files it held."""
    fresh = not os.path.exists(path)
    try:
        cache = ExifCache(path)
    except sqlite3.DatabaseError as e:
        logger.warning(f"EXIF cache: {path} unreadable ({e}); starting empty.")
        for suffix in ("", "-wal", "-shm"):
            try:
                os.replace(path + suffix, path + suffix + ".broken")
            except OSError:
                pass
        cache, fresh = ExifCache(path), True
    if fresh:
        _import_legacy_json(cache, legacy_json_path(path))
    return cache


def _import_legacy_json(cache, json_path):
    if not os.path.exists(json_path):
        return
    logger.info("Moving the EXIF cache to a faster format (once, a few seconds)…")
    t0 = time.time()
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"EXIF cache: old cache {json_path} unreadable ({e}); "
                       f"starting empty.")
        data = {}
    today = _epoch_day()
    if data.get("cache_version") == 1:
        cache.db.executemany(
            "INSERT OR REPLACE INTO immutable VALUES (?,?,?,?)",
            ((k, e.get("fp"), e.get("seen", today), _pack(e.get("exif", {})))
             for k, e in data.get("immutable", {}).items()))
        cache.db.executemany(
            "INSERT OR REPLACE INTO mutable VALUES (?,?,?,?,?,?)",
            ((k, e.get("fp"), e.get("size"), e.get("mtime"), e.get("seen", today),
              _pack(e.get("exif", {})))
             for k, e in data.get("mutable", {}).items()))
        cache.dirty = True
        cache.commit()
    n = cache.count()
    del data
    _remove_legacy_files(json_path)
    logger.info(f"EXIF cache moved: {n:,} files in {time.time() - t0:.0f} s; "
                f"the old cache file was removed.")


def _remove_legacy_files(json_path):
    """The old JSON cache, its .bak ring (3 full copies, rewritten on every
    save) and temp files an interrupted save left behind. Temp files only when
    older than an hour, so a save running in parallel is never hit."""
    for p in [json_path] + [f"{json_path}.bak{i}" for i in range(1, CACHE_BACKUPS + 1)]:
        try:
            os.remove(p)
        except OSError:
            pass
    folder = os.path.dirname(json_path)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    cutoff = time.time() - 3600
    for name in names:
        if name.startswith("tmp") and name.endswith(".tmp"):
            p = os.path.join(folder, name)
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p)
            except OSError:
                pass


# Shared with db.master_db, which imports it from here.
from utils.atomic_replace import replace_with_retry as _replace_with_retry  # noqa: E402,F401


def save_cache(path, cache):
    """Keep this run's changes: one commit, and only when something changed —
    a re-read that found every file in the cache writes nothing. Returns True
    when something was written. `path` is kept for callers; the cache knows
    its own file."""
    return cache.commit()


def _imm_key(name, size):
    return f"{name.lower()}|{size}"


def _mut_key(path):
    return os.path.normcase(os.path.normpath(path))


def _inject_paths(exif, full, dirpath, name):
    """Return the cached exif dict with the path keys of the file actually on
    disk now — so a master file's entry serves its trip copy."""
    e = _unpack(exif) if isinstance(exif, (bytes, bytearray)) else dict(exif)
    e["SourceFile"] = full.replace("\\", "/")
    e["File:Directory"] = dirpath.replace("\\", "/")
    e["File:FileName"] = name
    return e


def partition(root, cache, fingerprint, recurse=True):
    """Walk `root` once; return (hits, misses, stats).
        hits   – cached exif dicts, path keys re-injected for the on-disk file
        misses – absolute paths that must go to exiftool
        stats  – dict of per-bucket hit/miss counts for logging
    recurse=False reads only `root`'s own files (no sub-directories) — used by
    the Add-to-Master micro-trip so a folder with nested trips/exports counts
    just its own pictures.
    """
    hits, misses = [], []
    stats = {"imm_hit": 0, "imm_miss": 0, "mut_hit": 0, "mut_miss": 0,
             "skipped": 0}
    now_day = _epoch_day()   # LRU: stamp every hit so live paths never age out
    for dirpath, dirs, files in os.walk(root):
        # Match exiftool -r: it does NOT recurse into directories whose names
        # begin with '.' (e.g. the GUI's .preview_cache). Also skip known
        # housekeeping folders (SKIP_DIRS, e.g. a _dup_trash quarantine) so we
        # don't read duplicate files the dir-scan then rejects with warnings.
        # Prune in place so we don't read files the dir-scan never produced rows for.
        dirs[:] = [d for d in dirs
                   if not d.startswith(".") and d.lower() not in SKIP_DIRS]
        if not recurse:
            dirs[:] = []        # top-level only
        for name in files:
            # Hidden helper files (.sv_sidecar_cache.json, .sv_ingest_cache.json,
            # .DS_Store, …) are tool caches, never pictures — skip like dot-dirs.
            if name.startswith("."):
                stats["skipped"] += 1
                continue
            ext = os.path.splitext(name)[1][1:].lower()
            if ext in DENY_EXTENSIONS:
                stats["skipped"] += 1
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if ext in IMMUTABLE_EXTENSIONS:
                key = _imm_key(name, st.st_size)
                ent = cache.get_immutable(key)
                if ent and ent["fp"] == fingerprint:
                    if ent["seen"] != now_day:
                        cache.touch("immutable", key, now_day)
                    hits.append(_inject_paths(ent["exif"], full, dirpath, name))
                    stats["imm_hit"] += 1
                else:
                    misses.append(full)
                    stats["imm_miss"] += 1
            else:
                key = _mut_key(full)
                ent = cache.get_mutable(key)
                if (ent and ent["fp"] == fingerprint
                        and ent["size"] == st.st_size
                        and ent["mtime"] == int(st.st_mtime)):
                    if ent["seen"] != now_day:
                        cache.touch("mutable", key, now_day)
                    hits.append(_inject_paths(ent["exif"], full, dirpath, name))
                    stats["mut_hit"] += 1
                else:
                    misses.append(full)
                    stats["mut_miss"] += 1
    return hits, misses, stats


def update(cache, fresh, fingerprint):
    """Fold freshly-read exiftool dicts into the cache (immutable by name+size,
    mutable by path+size+mtime). Volatile path/time keys are stripped before
    storing; they're re-injected on the next hit."""
    now_day = _epoch_day()
    for d in fresh:
        src = d.get("SourceFile") or ""
        name = d.get("File:FileName") or os.path.basename(src)
        ext = os.path.splitext(name)[1][1:].lower()
        if ext in DENY_EXTENSIONS or not src:
            continue
        try:
            st = os.stat(src)
        except OSError:
            continue
        slim = {k: v for k, v in d.items() if k not in _VOLATILE_EXIF_KEYS}
        if ext in IMMUTABLE_EXTENSIONS:
            cache.put_immutable(_imm_key(name, st.st_size), fingerprint, slim, now_day)
        else:
            cache.put_mutable(_mut_key(src), fingerprint, st.st_size,
                              int(st.st_mtime), slim, now_day)


def prune_expired(cache, ttl_days=CACHE_TTL_DAYS):
    """LRU sweep for the DAY/TRIP cache: drop entries not seen (hit or written)
    within `ttl_days`. partition() stamps `seen` on every hit and update() on
    every write, so an actively-scanned path never ages out — only paths you have
    stopped touching (old trips, deleted files) expire. Returns the number
    removed. Runs once a day (see ExifCache.delete_older_than)."""
    return cache.delete_older_than(_epoch_day() - ttl_days)


def auto_worker_count(n_files, configured="auto", *, cap=16, per_worker=24):
    """How many parallel exiftool workers to use for `n_files`.

    Benchmarked 2026-07-09 (see project_exif_parallelism): a single -stay_open
    exiftool parses files serially, so N independent processes give near-linear
    speedup UP TO the machine's *physical* core count, then regress (per-worker
    process startup + contention overtake the gains). Findings:
      * the useful peak tracks PHYSICAL cores (SmallBoy ~6, BigBoy ~16), not the
        LOGICAL count os.cpu_count() returns (16 / 32) — hyperthreads add no
        parse throughput. cpu_count()//2 is the right approximation.
      * small folders must scale DOWN: on 132 files, 16+ workers spend more time
        launching exiftool than reading. `per_worker` enforces that floor.

    `configured` is the [performance] exif_workers config value: "auto" (derive
    from cores) or an explicit integer to pin a machine. `cap` bounds the top
    end regardless (past the physical-core count every machine regressed).
    """
    text = str(configured or "auto").strip().lower()
    if text in ("", "auto", "0"):
        base = max(2, (os.cpu_count() or 4) // 2)
    else:
        try:
            base = max(1, int(text))
        except ValueError:
            base = max(2, (os.cpu_count() or 4) // 2)
    by_files = max(1, n_files // per_worker)
    return max(1, min(base, cap, by_files))


def _read_chunk(paths, fields):
    """Read one chunk in its own short-lived exiftool subprocess. Used by the
    worker threads in read_metadata_parallel; the primary helper handles the
    first chunk on the calling thread, so no process is spawned needlessly."""
    import exiftool
    with exiftool.ExifToolHelper(
            executable=exiftool_exe(),
            common_args=COMMON_ARGS, encoding="utf-8", check_execute=False) as et:
        return et.get_metadata(paths, params=fields)


def read_metadata_parallel(paths, fields, workers, primary):
    """Yield exiftool metadata for `paths` in batches, split across `workers`
    parallel exiftool processes.

    A GENERATOR (not a list) so a huge scan (master rescan) can fold each batch
    into the cache and free it before the next arrives — memory stays bounded by
    the largest single batch, not the whole scan.

    `primary` is the caller's already-open ExifToolHelper; it reads the first
    chunk on THIS thread (so it is genuinely reused, never left idle), while the
    remaining chunks each get a short-lived helper on a worker thread. Each
    ExifToolHelper is its own subprocess, so the threads never share state and
    the GIL is released while they block on their pipes. Batch order is not
    preserved — callers build rows per-record, so order does not matter.
    """
    if not paths:
        return
    if workers <= 1 or len(paths) <= 1:
        yield primary.get_metadata(paths, params=fields)
        return
    n = len(paths)
    size = max(1, (n + workers - 1) // workers)
    chunks = [paths[i:i + size] for i in range(0, n, size)]
    # chunks[0] on this thread via `primary`; chunks[1:] on the pool.
    with ThreadPoolExecutor(max_workers=max(1, len(chunks) - 1)) as pool:
        futures = [pool.submit(_read_chunk, c, fields) for c in chunks[1:]]
        yield primary.get_metadata(chunks[0], params=fields)
        for fut in as_completed(futures):
            yield fut.result()


def _fmt_duration(seconds):
    """'5 min 25 s' / '48 s' — plain, for logs and the GUI status line."""
    seconds = int(round(seconds))
    m, s = divmod(seconds, 60)
    return f"{m} min {s} s" if m else f"{s} s"
