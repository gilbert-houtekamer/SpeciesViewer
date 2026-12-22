# Plan: the master's file paths relative, so a master can move

*19 Dec 2026. Status: step 1 (readers) DONE, 67ba793. Step 2 (writers) DONE, 172ca8d.
Step 3 (conversion tool) DONE, not committed: `tools/svr_relativize_master_paths.py`; dry run on
the real master 19 Dec: 171,150 rows, all convertible, 0 outside it, 10 already-dead
`-small.jpg` rows (left as they are). Next: step 4, the demo end-to-end.
20 Dec: demo master built from four trips, all 19,461 rows relative. Step 6 below (moving a
whole master: master, trips, albums, pictures, settings) added; 6a (merge record relative)
built.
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

## Step 6 — moving a whole master, not only its file list

*Added 20 Dec 2026, after the demo master was complete.* Relative rows in `data_files.csv`
let the master folder move. But a master in use is more than that folder: it has trips,
albums and the pictures in CurrentPictures beside it, and settings on this computer. The test
(item E) is: plug the T7 (`H:`, **exFAT**, so the Mac can write to it) into the MacBook and
work with the demo master there. **Windows → Mac first**; Mac → Windows later.

### What still holds a full path (inventory of `H:\demo`, 20 Dec)

| Where | What | Matters because |
|---|---|---|
| This computer's settings for the master (app-data, not on the drive) | master, Trips, albums, CurrentPictures, GPS-log folders | the Mac needs its own settings |
| `master/admin/master_commits.csv` | `H:\demo\CurrentPictures\2026\Brazil` | "merge done" is looked up by it: every trip would look unmerged → **6a** |
| `master/admin/trip_admin.csv`, each album's `virttrip.ini` | `master_repository_disk = h:\Demo\master` | which master a trip or album belongs to; does not block opening (only a master that exists on this computer counts), but stale |
| albums' `metadata/review/frozen/allspecies.csv` | full paths | generated, rebuilt by the next build |
| the local website | lives in app-data, not on the drive | rebuilt on the other computer |
| API keys, SFTP password | this computer's settings | entered again; secrets do not travel on a drive |

No ZIP: the folder tree on the drive is the transport.

### 6a. Merge record relative to CurrentPictures — BUILT 20 Dec, awaiting test

`engine/master_commits.py` is the one home of `admin/master_commits.csv` (the menu's
`has_merged` and the merge dialog both use it). A trip's picture folder is stored relative to
this computer's CurrentPictures folder (`2026/Brazil`); a trip outside it keeps its full
path. Old full-path rows still match and turn relative on the next merge.
`tools/svr_relativize_master_paths.py` converts the file too (dry run, then `--apply`; a
backup beside it); `--pictures` names the CurrentPictures folder when the settings don't.
Test: `tests/test_master_commits.py`.

### 6b. Export Master — BUILT 20 Dec, awaiting test

`engine/master_transfer.py` (export_plan / write_export) + `gui/master_transfer_dialog.py`,
Master ▸ Masters ▸ Export Master…. Writes `speciesviewer-master.ini` into the collection
folder; folders relative to it (`../Trips`); the merge record relative (backup
`_pre-export.csv`). The owner path in `trip_admin.csv` / `virttrip.ini` is left as it is: it
blocks nothing (only a master that exists on this computer counts).


Writes one small file at the top of the folder that holds `master/`, `Trips/`, `albums/`,
`CurrentPictures/`: where those folders are relative to each other, and the settings that
should travel (web folder names, names profile, publish target) — no secrets. Makes the
remaining full paths relative (the owner path in `trip_admin.csv` / `virttrip.ini`). Copies
nothing: copy the tree, or plug in the drive.

### 6c. Master ▸ Masters ▸ Open Master from Folder… — BUILT 20 Dec, awaiting test

open_plan / settings_for / already_open_as. Choose the master folder or the one above it;
without a description file the usual layout (trips/albums/CurrentPictures beside it) is
assumed. Writes only the new master's settings (publish_target = local, no secrets), refuses a
folder already open here as another master, then offers the restart. The local website is then
made by Rebuild Websites, which now also sends the trip list (svrRepublishTripList), blog
pictures the site lacks and each album's cover — tested 20 Dec from an EMPTY site in a sandbox:
trip list + 4 albums (7 blog days each, with pictures, species pages) + master site complete.
Tests: tests/test_master_transfer.py.


Reads that file and adds the master to this computer, with this computer's paths. Rebuilds
the master's cache and the local website. Says what is still to be filled in (API keys,
publishing). The same drive used by turns on both computers is ONE master opened in two
places, not a copy: SpeciesViewer is never open on both at once (the drive is plugged into
one at a time).

### 6d. `._` files (Mac → Windows)

macOS writes a `._name` file beside every file it touches on exFAT. Today only the work
backup skips them; day scans, the biota tree and sidecar lookups would take `._DSC_1234.ORF`
for a picture. Fix: skip them in every folder walk (not a clean-up at import). Tested only
when going Mac → Windows: on the Mac, build a small demo database (20 pictures a day, RAWs
only on the first day), bring it to Windows, open it there.

### Manual test Windows → Mac, 20 Dec (findings feed 6b/6c)

New Master on the Mac with the collection box UNticked (ticked, it rightly refuses a folder
that holds a master), then the four folders typed in Repository Settings.
- Biota Browser and albums: work.
- Publishing defaulted to the real website: changed to a local website by hand. → Import must
  carry the publish target (local) across, never default to the real site.
- Rebuild Websites: "Rebuild…" asks first (No is the LEFT button on the Mac). Fine.
- **The local website lives in app-data, so on the other computer it starts empty.** Blog
  HTML was rebuilt, but no blog pictures and no trip-list pictures: the album keeps no copy
  of the blog pictures, and Rebuild sent HTML only. Fixed (awaiting test): Rebuild makes and
  sends a day's blog pictures when the website lacks that day's picture folder, and sends
  each listed album's picture + banner. → 6c runs this rebuild after opening a master.

### Order

6a → the move test Windows → Mac by hand (done, findings above) → 6b + 6c (built) → test
them Windows → Mac → 6d with the Mac-made demo database.


## Step 7 — trip lists: pictures outside the trip folder (22 Dec 2026)

**Found:** a new trip still wrote full paths. Not a regression: Freeze keeps the real place of a
picture that is not copied into the trip (no species yet, no JPG), and that place is in
CurrentPictures — outside the trip folder its list is relative to. Such a row only works on the
computer that wrote it ("K:\…" is dead on the Mac, "/Volumes/T7 Shield/…" on Windows).

**Rule now:** a path outside the list's root *on the same drive* is stored with "../" steps:
`../../CurrentPictures/2026/2026 Madagascar/2026-10-30/…` (`utils.paths.relative_beyond_root`,
used by `to_relative` and `engine.handling.relativize_path`; read back by `to_fs_path`).
Both computers store the same text. It holds as long as Trips and CurrentPictures stay side by
side — the same rule as the master's description file. Another drive: stays full.

**Existing lists:** `tools/svr_relativize_trip_paths.py` (dry run; `--apply`; `--all` for every
trip of the open master). Trip lists relative to the trip folder, day lists relative to the
trip's pictures folder. A full path written on the other computer is translated when the same
folders exist here (anchored on the deepest folder name both share). Backups in
`<trip>/metadata/backup-relative-<time>/`; every list read back and compared.

Not converted, on purpose: the Add to Master scratch lists in the master's
`metadata/review/<trip>/` (absolute by design, `Relativize=0`), and the master path written as
a label (trip.ini / trip_admin.csv `master_repository_disk`, baseline headers).
