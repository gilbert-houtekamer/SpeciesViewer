# Plan: the master's file paths relative, so a master can move

*19 Dec 2026. Status: step 1 (readers) DONE, 67ba793. Step 2 (writers) DONE, 172ca8d.
Step 3 (conversion tool) DONE, not committed: `tools/svr_relativize_master_paths.py`; dry run on
the real master 19 Dec: 171,150 rows, all convertible, 0 outside it, 10 already-dead
`-small.jpg` rows (left as they are). Next: step 4, the demo end-to-end.
Closes item E / item 5 of [mac_port.md](mac_port.md).*

**Added in step 2 — the writers' rule: write a file list in the form it is already in.**
Full stays full, relative stays relative, a new empty list starts relative
(`engine.handling.file_list_is_relative`). Only the conversion tool (step 3) switches an
existing master. Why: the master is in Dropbox, and an older SpeciesViewer on another machine
resolves relative master rows against its pictures folder — relative rows must never appear
in the real master by surprise. Writers: the master cache's write-back
(`master_db._rewrite_files_csv`, which every re-file / add / delete / restore goes through —
it used to turn a relative Small Master full after any edit), Freeze
(`sv6Freeze.AppendChangedFileData`), and Refresh Master Database's repoint. Helper:
`utils.paths.relative_to_root` (Windows and Mac). Found on the way: the repoint wrote the
path lower-cased (`admin_rebuild._index_disk`), wrong on a case-sensitive disk — fixed.
(`topics_scan` reads the day lists, not the frozen one: nothing to do there.)

## The problem

`metadata/active/data_files.csv` stores two path columns per file, `WindowsFileName` and
`File:Directory`. In the main master **all 171,150 rows are full paths**
(`E:/Dropbox/naturedb/biota/…`; `tools/svr_fullpath_rows.py`, 19 Dec). Those rows only work
while the master stays in that folder on that drive: a master on a new disk, or opened on the
Mac, points at nothing. `data_pictures.csv` is already relative everywhere (`TargetPath`,
`BestJPGPathName`: `biota/…/`), and the Small Master ZIP already writes `data_files.csv`
relative (`/biota/…`), which is why a Small Master moves to the Mac and back.

## The rule

> A repository's own `metadata/active/data_files.csv` stores paths **relative to that
> repository's folder**: `/biota/…`, `/topics/…`. The repository folder is always
> `<that file>/../../..`, so the reader never needs a setting to find it.

Day CSVs (`metadata/review/<day>/data_files.csv`) keep their own rule: relative to the
pictures folder (since 025a682). A full path that is still in a file is read as it is, so
old rows keep working; nothing breaks before the conversion.

## What has to change

**Read: resolve against the repository, not the pictures folder.** This is the dangerous half.

| Where | Today | Change |
|---|---|---|
| `engine/handling.read_file` (Write Pictures, Redo Blog, `projectlib` 343/385) | resolves every row against the **pictures** folder | for `…/metadata/active/data_files.csv`: against the repository folder |
| `engine/filecsv.Files.read_file` (`filepicture` 612/656, Rating Editor 2971) | same | same; `write_project_files` already writes back in the form read |
| `engine/trip_delete_scan.py` 85 | uses the value raw | `to_fs_path(value, master_root)` |
| `engine/admin_rebuild.py` 127/302 | raw | same |
| `db/master_mutate.py` 82 | `to_fs_path(win)` without root | with the master root |
| `db/master_db.py` 507, `batch/svv2ExtractDays.py` 113 | already against the master | nothing |

⚠ **Why read first:** with today's `read_file`, a relative master row `/biota/aves/…` becomes
`<pictures folder>/biota/aves/…` in memory, and Freeze writes **every** existing master row
back from memory (`sv6Freeze.AppendChangedFileData`, "Existing master file"). One commit
would turn the whole master into wrong paths. So: readers fixed and tested **before** any
relative row exists in a real master.

**Write: store relative.**

| Where | Today | Change |
|---|---|---|
| `batch/sv6Freeze.AppendChangedFileData` | writes rows as held in memory (full) | each row relative to the repository when it is inside it; a row outside (an un-gated file still in the pictures folder) stays full, as now |
| `db/master_mutate.py` 524/626/850/1134 (re-file, add to master, move) | `str(path)` | relative to the master |
| `engine/admin_rebuild.py` repoint | full | relative |

**Convert the existing rows:** `tools/svr_relativize_master_paths.py`, dry run → review →
apply: counts per kind (as `svr_fullpath_rows.py`), backup of `data_files.csv` beside it
first, writes only rows whose full path starts with this master's folder, never touches a row
outside it, refuses to write fewer rows than it read. Then the SQLite cache rebuilds by itself
(the CSV's time changed).

## Tests

- Unit: `read_file` / `Files.read_file` on a relative active CSV resolve against the repository
  and a day CSV against the pictures folder; a full row is kept; write-back keeps the form read.
- **The end-to-end test, on the demo data (`H:\demo`), never on the real master:**
  1. New master (Master ▸ Masters ▸ New Master…), read the demo trips, take them through to the
     master. Every row in its `data_files.csv` must be relative.
  2. Re-file a species, add pictures to the master, delete one: rows stay relative.
  3. **Move the master folder** (another folder, another drive), point the program at it:
     Biota Browser, Master Species Viewer, a new trip committed on top all find their files.
  4. Copy it to the Mac and open it there (item E).
  5. A copy of a master with full paths: run the conversion, dry run first, then apply; repeat 3.
- Only then: the conversion on the real master, after a backup, at your word.

## Size and order

M–L, in this order, each step tested before the next: (1) readers, (2) writers,
(3) conversion tool, (4) demo end-to-end, (5) real master. Nothing is deleted anywhere; the
only file replaced is `data_files.csv`, after a backup.
