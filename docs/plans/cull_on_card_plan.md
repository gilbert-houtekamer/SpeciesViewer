# Choose before copying — cull from the cache, copy only the keepers

**ONE JOB:** the plan for reading cards the other way round: catalogue them, cull from cached
previews with the cards in a drawer, then copy only the pictures you keep.
**Started:** 2026-12-14, from beta tester Paul's request (see `docs/user_feedback.md`).
**Status:** plan agreed 2026-12-14; step 1 under way.

## Why

Paul keeps his RAWs on SSDs, which are costly. Today SpeciesViewer copies the whole card and the
culling happens on the disk, so every picture he will bin costs SSD space first. His idea: cull
first, copy only the good pictures — close to "aggressively purple, then copy the best".

It is today's flow with the order swapped: **decide first, copy second.** The pictures you do
not keep never reach the disk. They stay on the card, and when you format it they are gone —
your choice, and SpeciesViewer says so plainly.

## The idea in one paragraph

Read five cards' **previews** into the cache and put the cards in a drawer. The trip's day
folders are made at once, but hold **only the XMPs** at first: you cull, name species, add
places and descriptions with every tool that exists today, because they all work on the XMP.
The pixels come from the cache. When you are done, insert the cards again: **every RAW that is
not purple lands next to its XMP** — exactly where today's layout wants it. Metadata and RAW are
kept apart until that moment; after it, the day folder is an ordinary day folder.

## What it looks like

An option in **Read Card or Folder**, for a **trip** (not the Days lane): **Choose before
copying**.

1. **Scan days** as now. **The day table is the centre of this mode**: you tick the days to work
   on, and each day shows its state — *not catalogued*, *catalogued* (previews and XMPs, no RAWs),
   *partly copied* (another card still holds pictures of it), *copied*.
2. **Read** catalogues the ticked days instead of copying them: it records which picture is on
   which card, puts its preview in the cache, and writes its XMP in the trip's day folder. The
   summary says what this cost: "1,812 pictures of 4 days from card *NIKON D500* — previews:
   1.5 GB in the cache". **Do this for as many cards as you like.**
3. **Cull with the cards out.** The culling grid, the Editor, the AI…, the Sharpness tab, species
   names, places: all from the cache and the XMPs. A picture whose RAW is still on a card carries a
   badge ("on card *NIKON D500*"). Only the 100 % view needs the RAW: it asks for the card.
   **Purple means "do not copy"** — the meaning it already has, "this picture goes": on the disk
   it goes to the trash, here it simply does not travel.
4. **Copy the keepers.** Insert a card: SpeciesViewer knows it, and copies every picture of its
   catalogued days that is **not purple**, next to its XMP. The confirm box and the summary say
   what stays behind:

   > Copied 1,388 pictures of 4 days. **412 pictures were not copied: they exist only on card
   > *NIKON D500* until you format it.**

The AI's verdict is a **suggestion**, never a filter on its own: it becomes purple only when you
accept it, the usual way, in the AI… dialog.

## Rules

1. **Nothing is written to the card** (apart from SpeciesViewer's small date cache,
   `.sv_ingest_cache.json`, which a card read already writes today).
2. **Say exactly what stays behind** — before the copy and after it, per day and per card.
3. **SpeciesViewer never deletes from the card.** Formatting is your own act, in the camera. The
   "Empty an SD card" check is not involved and not weakened.
4. **A picture you did not judge is copied.** Only purple leaves a picture behind.
5. **A purple picture keeps its XMP** in the day folder, as the record "stayed on card X"; it is
   never mistaken for a picture to trash, because there is no RAW to trash.
6. **The caches stay until you release them** — per card or per day, with the size said. Never
   removed behind your back.

## The pieces

### The catalogue — which picture is on which card

In the trip's data folder, `admin/card_catalogue.json`, next to `trip.ini`. For each picture:
file name, size, capture time, day, the card it is on (its volume label and serial number, plus
the folder on the card), and its state (catalogued / copied / stayed on card). A picture is
recognised by **name + size + capture time**, never by its path: a path on a card means nothing
once the card is out, and a name alone collides across cards and bodies (two `DSC_0001`).

So **a day may span cards** — a full card swapped mid-day, or two bodies on one day: each card
adds its pictures to the same day. The AI groups poses within what it sees, so a burst split
exactly across two cards counts as two poses — rare.

### The preview cache

The camera's built-in JPEG, at most **3200 px** on its long side — the same preview the culling
grid uses today. Measured 2026-12-14: about **0.85 MB** a picture, so a card of 2,000 pictures is
about **1.7 GB**, against 60–120 GB of RAWs; five cards about 8–9 GB.

**If that is too much: half size** — half the width and half the height, a **quarter** of the
pixels, about 0.2–0.3 MB a picture (1,600 px). A setting, **full size by default**:

| | full (3200 px) | half (1600 px) |
|---|---|---|
| Culling grid, Editor (Fit) | ✓ | ✓ |
| AI: animal, species, the sharpness score (measured at 1600 px) | ✓ | ✓ |
| Sharpness *on the spot* — telling the frames of a burst apart at 100 % | ✓ | weaker: half the detail |
| 100 % view | needs the card in both cases | |

The cache lives where caches live (`%LOCALAPPDATA%/SpeciesViewer`, never in Dropbox), keyed by
the picture's identity (name + size + capture time), not its path on the card.

### XMP-first day folders

The day folders are created at catalogue time, in the trip's own day-folder naming, each with one
XMP per picture (capture date, as a copy writes today). The RAW arrives later. Every tool that
edits an XMP works unchanged.

**The risk is in the code's assumption that an XMP has its RAW beside it.** A picture becomes "an
XMP here, its pixels in the cache, its RAW on card X". So:

- **The culling grid** shows such a picture from the cache, with the "on card" badge.
- **Read & Summarize, Write Blog, Freeze and the rest of the pipeline must ignore XMP-only
  pictures** until their RAW arrives — otherwise a day is summarised before its pictures exist.
  This is the riskiest step and gets its own step and tests.
- **Deleting purple** on a day still on cards means "do not copy", never an attempt to trash a RAW
  that is not there.

### Copy the keepers

`copy_card` already copies only named pictures per day (`include_names`, used to re-apply the
culling from a backup) and skips what is on disk by content, so reading a card twice does no harm.
It gets the list "every catalogued picture on this card that is not purple", puts each RAW next to
its XMP (never overwriting that XMP), and marks it copied in the catalogue. (Built differently:
see step 5 — the AI measures again on the RAW.)

## Decided (2026-12-14)

1. **The trip is the home** for the catalogue and the XMPs; caches stay where caches live.
2. **Blue or purple = do not copy** — no new mechanism. Blue is your own choice, purple the AI's; both can be changed back while the card is not formatted.
3. **The AI** runs per read or per day, as usual; its bins become purple the usual way.
4. **Trips only.**
5. **Choosing days is key**; **days may span cards**.
6. **Caches stay until released by hand**, visible per card and per day.
7. **Metadata (XMP, in the trip) and RAW (on the card) stay apart until the copy.**
8. **Half-size previews** as a setting, full size by default.

## Steps

Each step is tried on a real card, into a throw-away master, before the next.

1. **The catalogue and the preview cache.** "Choose before copying" in Read Card or Folder: Read
   records the ticked days' pictures in `admin/card_catalogue.json` and puts their previews in the
   cache (full or half size); the summary says how much. Release by hand, per card. Nothing else
   changes yet — no XMPs, no culling. Testable: catalogue a card, take it out, the catalogue and
   the previews are there.
   *Built 2026-12-14, awaiting test:* `engine/card_catalogue.py`; the tick box "Choose before
   copying" and the **Kept cards…** button in Read Card or Folder (a trip open, not in Import
   Trip); half size via `[cardcatalogue] preview_size = half` (no Settings page yet).
   *Settings ▸ Cards (2026-12-14):* the preview's longest side — 2300, 3200 (default), 4500, 6400 or the camera's own (measured: at 3200 a Canon R5 0.7 MB, a Sony A1 2.5 MB; the camera's own is ten times faster to make); whether blue and purple pictures left on
   a card keep showing (changeable) or go out of sight (final, until switched back); and a
   table of every card kept for choosing, across all trips, with what is not copied yet,
   left on the card, copied, the room its previews take and whether it is in — and
   releasing its previews (also of a trip that is gone). Replaces the Kept cards… button.
2. **XMP-first day folders** — the XMPs written at catalogue time; the day table's states.
   *Built 2026-12-14, awaiting test:* each RAW's XMP is made from the RAW on the card, in the
   trip's day folder, under the name the copy will give the RAW (prefix; ' B' when another
   picture has the name). The catalogue records that name ("target") and the XMP. Never
   overwrites; an XMP that did not appear is reported. The day table has an "On card" column (renamed from "For choosing" on 2026-12-15): it, the Copied column and the ticks come from the catalogue, so they match the trip overview.
   *Open for step 4:* a JPG, HEIC or video gets no XMP (a copy does not give it one either) —
   where does its colour and name go while it is on the card?
   *Until step 3:* a day of XMPs without RAWs is new to the rest of the program — try it in a
   throw-away trip only.
3. **The pipeline guard** — Read & Summarize and every later step ignore XMP-only pictures; the
   purple delete never reaches for a RAW that is not there. Tests first.
   *Built 2026-12-14, awaiting test:* `engine/waiting_pictures.py` — Read & Summarize leaves out
   every XMP with no picture beside it (same folder, same picture name) and says so in one log
   line. Every later step works from its rows, so none of them sees a waiting picture; the GPS
   backfill writes nothing into it. Checked, no change needed: the culling grid already drops a
   group without an image (so its purple delete cannot reach the XMP — tested); the trip-wide
   delete only removes files the master holds a verified copy of; "Empty an SD card" needs a
   size-matched copy of the RAW, which an XMP is not.
4. **Cull from the cache** — the culling grid and the Editor on XMP-only pictures, with the "on
   card" badge; the AI on the cached previews; the 100 % view asks for the card.
   *4a built 2026-12-14, awaiting test:* a day folder opened in the culling viewer (trip,
   not an album) shows its pictures still on a card, from the card cache, with an "ON CARD"
   badge. Colour, rating, names, places go into the XMP (there is no .dop to push to). Purple
   delete and the map's delete leave them alone ("nothing to move — they will not be copied").
   The Editor's 100 % and Camera JPEG tabs read the RAW from the card when it is in (read only),
   else name the card to insert. Crop and Make JPG need the RAW and refuse.
   *4b built 2026-12-14, awaiting test:* AI… on such a day measures each picture on its cached
   preview. The camera data the AI needs (model, sensor size, where it focused) is only in the
   RAW, so cataloguing now reads it from the card and keeps it in the catalogue; for a card
   catalogued before that, the AI reads it from the card when it is in, else goes without (as for
   a JPG). Accept writes purple and names into the XMPs. After a choose-before-copying read the
   same steps follow as after a copy, on the XMPs of the ticked days: the AI on the previews
   ("Let the AI look…"), the tracklog geotag, the place names, and "open with AI…"; View
   pictures shows them.
5. **Copy the keepers** — insert a card, it is recognised, every non-purple picture lands next to
   its XMP; the AI's measurements move along; the summary says what stays behind.
   *Built 2026-12-14, awaiting test:* **Copy the keepers…** in Read Card or Folder (next to Kept
   cards…), for the ticked days or all. The card is recognised by its serial; a picture is found
   on it by name + size. A confirm box says how many are copied, how many purple ones stay
   *only on this card until you format it*, and how many are not on this card. Each RAW lands
   next to its XMP (`copy_known_files`: verified, never over an existing file or XMP); a JPG,
   HEIC or video, which has nothing to choose, is copied as a plain Read would. The catalogue
   records each picture *copied* or *stayed*.
   *Blue and purple stay, and can come back (2026-12-14, after the first test):* blue is a
   person's own "not this one", purple the AI's suggestion — neither is copied. A picture that
   stayed keeps showing in the day's pictures from the card cache, with the ON CARD badge; give
   it another colour and the next Copy the keepers brings it in, as long as the card is not
   formatted (and its previews not released). Everything in the program can be undone; this
   should not be the exception. Nothing is deleted, on
   the card or in the trip. A plain Read of a day chosen before copying is refused (it would
   copy the purple ones too). The tick box "Choose before copying" is remembered.
   *One window (2026-12-14):* `gui/keepers_window.py`, a row per day and card: to copy,
   purple, and whether the card is in (found by its serial under whatever drive it has
   today). Tick days, copy with a progress bar, stop. Opened from the trip overview's
   **📇 On card** column (hidden in a trip that never chose before copying), from
   **Copy the keepers…** in the culling viewer (which then reopens the day), and from Read
   Card or Folder (that card's days ticked).
   *Changed from the plan:* the AI's measurements do **not** move — its caches are keyed by
   path, size and date, so it measures again on the RAW, which is the better measurement.

## Test

On a card full of days and pictures, into a **new, throw-away master**, never the real one:

- The card's files are unchanged afterwards (names, sizes, dates; only `.sv_ingest_cache.json` new).
- With the card out: the grid, the Editor and the AI work on every catalogued picture.
- Read & Summarize on a catalogued day does not treat XMP-only pictures as pictures.
- After the copy: the kept count on disk equals the summary; purple pictures have their XMP but no
  RAW; a picture never looked at was copied.
- A day on two cards: catalogue both, cull, copy card A then card B — one day folder, the state
  goes from *partly copied* to *copied*, nothing doubled.
- The cache: its size is said per card; releasing a card removes exactly its previews.
- Timing: catalogue + cull + copy against today's copy-then-cull, for the same card.
