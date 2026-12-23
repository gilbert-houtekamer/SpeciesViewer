# A master recognised by an ID, not by its folder

Status: PLAN, 23 Dec 2026, for the beta after 0.6.4 beta 5. Written by Claude
(Windows) for review by McClaude (Mac) and Gilbert.

## The problem

A trip or album records the master it belongs to as a folder path:
`master_repository_disk` in `trip.ini` / `virttrip.ini`, and the same column in
the master's trip list `admin/trip_admin.csv`. Example from the demo:
`K:\SpeciesViewer Demo v2\Master`. On the Mac that path means nothing; after a
master move or a renamed drive it is stale on the same computer too.

What the path is used for — and what not:

- **Nothing finds the master through it.** Every step takes the open master from
  this computer's settings (`engine/triplib.py:66`, `MasterBiotaDatabase` in the
  run's svconfig). The trip's own value is only a fallback when that setting is
  empty (`triplib.py:272`), which the app never does. `Project.getMasterDir()`
  has no callers. Reading, merging and publishing work whatever the ini says.
- **It is a guard.** Three places ask "does this trip belong to ANOTHER master
  on this computer?":
  - `engine/trip_owner.foreign_owner` — refuses to open another master's trip
    or album;
  - `engine/force_delete._other_master` (+ `scan`) — Delete Trip/Album and the
    leftovers list mark another master's folders;
  - `engine/master_purge._owned` — "delete this master's data" takes only the
    trips whose path equals the collection.
  The rule today: only a path that EXISTS on this computer and is not the open
  master counts as another owner. An unknown path counts as "not another
  master" — which is why the demo works on the Mac. Luck, not design.

Where it goes wrong (all need several masters on one computer — Gilbert has
Main, QA, Demo, Demo-v2; a user with one master cannot hit any):

1. **Missed protection.** A master moved (or its drive renamed): its trips keep
   the old path, which no longer exists → they count as "nobody's" and open in
   ANY master, e.g. a Demo trip merged into Main.
2. **False refusal.** A different master now sits at the stored path → a trip is
   refused in its own master.
3. **Purge keeps too much** (safe direction): a stale path makes `master_purge`
   leave that master's trips behind as "another master's".

The move tool (`tools/svr_master_into_one_folder.py`) re-points the paths, which
covers moves made with it, not a renamed drive or a hand move.

## The idea

Each master gets a small fixed **ID**, made once, never changed, travelling
with the master's own files. Trips and albums record the ID next to the path.
The guard compares IDs when both sides have one; the path stays as a hint and
as the fallback for anything made before.

## Design

### 1. Where the master's ID lives

- **In the master itself:** `speciesviewer-master.ini` in the collection folder
  (`engine/master_transfer.MANIFEST`), section `[master]`, key `id`. This file
  already travels with the master (Export / Open Master from Folder, the move
  tool), so the ID moves with the data.
- **Format:** 12 lowercase hex characters from `secrets.token_hex(6)`. Short
  enough to read in a log line, no meaning, no machine name, no date.
- **Made when missing:** by one function, `utils/master_id.py: ensure_id(collection) -> str`
  (reads; writes the manifest only when it has no id; UTF-8, `read_ini`). Called
  at start-up for the open master (after the collection folder is known to
  exist — not on an unplugged drive: `utils.drives.missing_drive` first), and
  by Create Master.
- **Not in `masters.json`:** that file is per computer; the ID belongs to the
  data. `masters.json` may cache it later for listing, never as the truth.

### 2. Where trips and albums record it

- `trip.ini` / `virttrip.ini`, section `[trip_config]`: new key `master_id`,
  next to `master_repository_disk` (which stays).
- `admin/trip_admin.csv`: new column `master_id`, appended at the END
  (frozen-CSV rule), written by `engine/triplib.py` where the other columns are
  (`triplib.py:325/349`).
- Written wherever `master_repository_disk` is written today:
  `gui/trip_process.py` (create / trip settings), `gui/virttrip_process.py`
  (album), `engine/triplib.py` (trip list row).
- **Not** in `trip_transfer.MACHINE_LOCAL_KEYS`: unlike the path, the ID is the
  same on every computer, so Export/Import of a trip carries it.

### 3. The one rule

One function decides, and the three guards call it instead of comparing paths:

```
engine/trip_owner.py
def belongs_elsewhere(ini_data: dict, open_master: str) -> str | None:
    """None: may be used in the open master. Else: a description of its owner."""
```

1. Trip has an ID and the open master has an ID:
   - equal → it belongs here (whatever the path says: moved master, other OS);
   - different → it belongs to another master. Named if a master on this
     computer has that ID (look up each master's manifest — the list is short),
     else "another master (not on this computer)".
2. Trip has no ID (made before): today's path rule, unchanged.

`force_delete._other_master`, `trip_owner.foreign_owner` and
`master_purge._owned` all go through it, so they can never disagree (today they
share `_other_master`; purge has its own exact-match — that difference goes).

**Behaviour change to agree on:** case 1 "different ID, master not on this
computer" today counts as "not another master" (allowed). With IDs it would be
refused. Proposal: **refuse to open, but allow Delete** — opening another
master's trip is the harm the guard exists for; a trip from a master that is not
here is usually a copy you may remove. Gilbert decides.

### 4. Giving existing trips their ID (no bulk rewrite)

- When a trip or album opens in a master and the **path rule says it is this
  master's** (path equals the collection) and it has no ID → write the open
  master's ID into its ini (and the trip-list row on the next write). One small
  write, only when the answer is certain.
- A trip whose path matches nothing gets no ID automatically. It keeps today's
  behaviour until the user opens it where it belongs.
- The move tool and Open Master from Folder: copy the ID along (it is in the
  manifest, so nothing to do) and keep re-pointing the path as they do now.
- Optional tool `tools/svr_stamp_master_id.py <master> [--apply]`: dry run lists
  the trips/albums whose path equals the collection and lack an ID. For the demo
  and Gilbert's own masters before the beta; never needed by users.

### 5. Two masters with the same ID

Possible only by copying a master folder by hand (both copies keep the manifest).
`ensure_id` cannot see the other copy. Detect where it matters: when the masters
list on this computer has two entries whose manifests give the same ID, the
Masters window says so and offers "give this one a new ID" (writes a new id into
that copy's manifest; its trips then fall back to the path rule until re-stamped).
Small, can come in a second step.

## What does not change

- Opening, merging, publishing: still take the master from this computer's settings.
- `master_repository_disk` stays written and read (fallback, and a hint shown in
  messages: "belongs to the master in K:\…").
- No change to the master's picture lists, `masters.json` layout, or the website.

## Size and order of work

About half a day to a day, plus a Mac test. Three of the touched modules are
delete guards (`force_delete`, `master_purge`, and the Delete Trip/Album paths
that use them): bugs historically cluster there, so tests first.

1. `utils/master_id.py` (`ensure_id`, `id_of(collection)`), manifest read/write; tests.
2. `belongs_elsewhere` + switch the three guards to it; tests for every case:
   same ID / other ID (here, not here) / trip without ID (path equal, path of
   another existing master, unknown path) / open master without ID / moved
   master (path stale, ID equal) / Mac path on Windows and back.
3. Write `master_id` in trip.ini, virttrip.ini, trip list (END column); stamp on
   open; tests incl. an old trip_admin.csv without the column.
4. Start-up `ensure_id` (skip when the drive is not attached); Create Master.
5. `tools/svr_stamp_master_id.py` (dry run → apply); run on the demo.
6. Duplicate-ID notice in the Masters window (may slip to a later step).
7. Docs: `docs/technical/02-data-structures.md` (new column, ini key),
   CLAUDE.md is fine as is.

## Test on two computers (McClaude + Gilbert)

- Demo master on the T7: open on Windows, stamp; open the same on the Mac from
  `/Volumes/T7 Shield/…`: trips and albums open, no refusal, no orange lines.
- Move the demo master with the move tool, then ALSO rename a folder by hand:
  trips still open in it (ID), and are still refused in Main.
- A QA master's trip opened while Main is open: refused, naming QA.
- Delete Trip of a trip from a master that is not on this computer: allowed
  (if Gilbert agrees with §3).
- Old trip without an ID in its own master: opens, gets the ID once.

## Open questions for review

1. §3 behaviour change: refuse to OPEN a trip whose master (by ID) is not on
   this computer? Today it is allowed. (Claude: refuse open, allow delete.)
2. Should Export Trip / Import Trip carry the ID? (Claude: yes — the same trip
   belongs to the same master on both computers.)
3. Is the manifest the right home, given Gilbert's Main master predates it?
   (`ensure_id` writes one into Main's collection folder at first start-up —
   one new small file in `E:\Dropbox\naturedb`.)
