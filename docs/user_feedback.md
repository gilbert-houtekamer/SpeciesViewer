# User feedback, bugs and suggestions

A log of what outside users report: what they said, what we answered, what we
found, and what is still open. One section per conversation, newest first.
Features that come out of this move to the backlog (`SpeciesViewer_Backlog.html`);
fixed bugs are recorded with their commit.

Status tags: **OPEN** · **ASKED** (waiting for the user) · **ANALYSING** ·
**FIXED** (commit) · **DECIDED** (no change, with reason)

---

## Paul de Heij — four bugs in 0.6.3 (email + WhatsApp, 21 December 2026)

He had installed **0.6.3**, the last release (GitHub's "Latest"), not a beta.
He reported four things and asked which PhotoLab versions SV supports. Our
reply went out the same day, in Dutch, with the beta 4 link and
`build/SpeciesViewer-changes-since-0.6.3.html` attached.

### Bugs

1. **The Editor stays empty** (0.6.3: `AttributeError jpg_path`) — **FIXED**
   3abe45c. A plain list of files gave the Editor no RAW or JPG path. In beta 4.
2. **The picture count** — **DECIDED** (no change). Not a bug: SV keeps files
   per unique picture name, the RAW's name with a prefix. We suggested the day
   as the prefix in front of the card's name, set in the field when reading a
   card or folder. SV shows the JPGs by default; crops work on the RAW.
3. **A deleted trip's name is refused** — **FIXED** 6a3cf9e. A trip deleted with
   the app (**Trips ▸ Delete Trip Completely…**, website parts ticked) frees
   its name. The name field now also says at once when a trip and an album
   would share a name. We asked him to tell us if reuse still fails.
4. **A trip shows every day folder of the year** — **FIXED** 49b9a11, 0fcc4f4.
   The trip's dates were stored but not applied. The Trip Overview and Read
   Card or Folder now show only the trip's days, with a note about the rest.
   We pointed him to **Days** for loose days (same AI as in trips).

### Questions

- **Which PhotoLab versions?** — **ANSWERED**: PhotoLab 10 was added in beta 4
  (367c9fc). We invited him to try the PL10 trial; we expect few problems.
  (He does not use PhotoLab himself, see below.)
- We told him SV reads crop and horizon from his CR3 files but never writes
  to a RAW (the only exception is Apple HEIC).

---

## Paul de Heij — 0.6.4 beta 1 (email, December 2026)

Windows, Canon shooter (5D Mark IV, 6D, 7D Mark II → R7, R5 Mark II).
Does **not** use DxO PhotoLab. Keeps RAWs on fast internal SSDs, in year
folders with day folders named `2016_03_17` (underscores).

He managed to create a trip from recent pictures. Our reply went out; his
answer to our questions has not come back yet.

**2026-12-14 (WhatsApp) — a correction that changes item 4.** He does not
work from SD cards but from **SSDs**: he downloads from the camera to his
fastest SSD and does the first selection there, in Canon's **Digital Photo
Professional** (much faster than Lightroom or Photoshop); after that maybe
Lightroom or Photoshop on what is left.

**His set-up, as far as we know (2026-12-15):** close to ours. The SSD holds
the trip being worked on, not his trips over the years. His own "database"
holds **JPGs** ("I tried to read my own database, but those are all JPEGs");
the RAWs from before 2026 are on his **NAS** — his archive keeps the chosen
JPGs and puts the RAWs away. So what he asked for was never culling on the
card: it is a workflow where the RAWs need not all sit on the expensive SSD,
and a master that can be smaller than ours.

### Samples received

Five files in `D:\code\camerafiles\Canon`, one per body:
`EOS 5D Mark IV_000056.CR2`, `EOS 6D8652.CR2`, `EOS 7D Mark II_3590.CR2`,
`EOS R5m2_093357.CR3`, `EOS R7_090488.CR3`.

**Autofocus data: yes, all five, and better than Nikon.** Canon writes the
exact AF areas (`AFImageWidth/Height`, `AFAreaX/YPositions` from the frame
centre, `AFAreaWidths/Heights`) and a bitmask `AFPointsInFocus`. Measured on
the embedded previews (scratch experiment, not in the app yet):

| Body | AF mode | Areas | In focus | Sharpness in box ÷ whole frame |
|---|--:|--:|---|--:|
| 5D Mark IV | 2 | 61 | 1 point, centre (landscape) | 3.8× |
| 6D | 2 | 11 | centre point | 3.1× |
| 7D Mark II | 4 (zone) | 65 | 2 points, right, on the geese | 1.2× |
| R5 Mark II | 9 | 1 (tracking) | the tracked area | 17× |
| R7 | 22 | 1 (tracking) | on the macaw | 5.4× |

Position is exact (like OM System), not a grid estimate (like Nikon).
**Built 2026-12-13**, tested, committed 589f5c2: `engine/af_point.py` reads Canon CR2/CR3;
the Sharpness tab draws the box (other in-focus points dashed).
**Vertical axis: Y positive is UP** (box centre = `W/2 + X`, `H/2 − Y`, then
turned upright like the other makes). Paul's in-focus points all sit near the
centre row, so it was settled on four off-centre corpus files
(`camerafiles/Canon/EOS_R5`, `EOS_R5_Mark_II`, `EOS_R7`). With Y up, the box
lands on the in-focus tomato, the flower's centre and the lemon; with Y down,
on blur. The vertical R5 II portrait (eye AF, mode 13) lands on the eye.
Not yet seen: whether a Canon mirrorless records "subject found"
(OM System's `AISubjectTrackingMode`); AF modes 9/13/22 are the tracking
and eye modes.

### Bugs

1. **CR2 not recognised?** — **FIXED**, tested, committed 7fa8042
   He reports SV recognises CR3 but not his older CR2.
   Tested 2026-12-13 on his five samples with `tools/svr_camera_checklist.py`:
   all five (3 × CR2, 2 × CR3) pass every column: date, sidecar, focus
   distance, preview, full decode. `.cr2` is in the RAW table. **The format is
   fine.**
   **The real cause is the date, not the format.** When the copy groups
   pictures into days (`sv0ReadSDCard.scan_days` / `_build_buckets`), a RAW is
   dated by its **file date** (last modified), on the assumption that the
   camera set it. True on a card, not on a disk: the five samples all landed
   on 2026-12-13, the day they were copied, instead of 2016–2026. On Paul's
   disk a CR2 that was edited later (Canon DPP writes its recipe *into* the
   CR2) or copied by a tool that does not keep dates gets the date of that
   change. Hence: the March CR2s appear on other days, "outside the trip",
   and only the JPGs (dated from their EXIF) stay on their real day.
   And when he ticks a March day, `_build_buckets` skips a RAW whose file date
   is far from that day without reading its EXIF, so it is never copied.
   Fix (2026-12-13): "Copy these pictures into the trip" (own-folder mode)
   now reads the real capture date of every picture, RAWs too
   (`trust_file_dates=False` in `scan_days` / `copy_card`); a memory card
   keeps the fast file-date shortcut. On the five samples: before, all on
   2026-12-13; after, 2016-03-20, 2016-10-08, 2017-10-13, 2026-08-31 (2×), and
   ticking two days copied exactly those two pictures.
   To ask Paul: the "Date modified" of a CR2 in `2016_03_20`, and whether he
   edits in DPP. (The 6D sample is from 2016-03-20, his Costa Rica trip.)
   His wider concern is real: new bodies bring new RAW variants (his R7 was
   only readable in Canon DPP for weeks). SV depends on ExifTool and the
   embedded preview here; when a format is unknown the app must *say so*,
   never silently skip it.

2. **66 pictures in the folder, SV finds 64** — **ASKED**
   Oostvaardersplassen day, early 2026. He checked: no corrupt files.
   Suspect: two files of a type SV leaves out (another extension, a video,
   a `.hif`). Asked him to share the folder (or a listing of it).
   Whatever the cause, the count of files left behind, and why, must be
   visible to the user.

3. **Costa Rica 2016: wrong days, and days outside the trip** — **PARTLY FIXED** (dates: see 1)
   Create Trip with 2016-03-17 … 2016-03-30, pictures folder
   `D:\Photos RAW\2016` (the whole year). Then "Copy these pictures into the
   trip". The copy dialog offered only two days inside the range, plus dozens
   of days outside it (e.g. 2016-04-01, 85 files) that "do not exist".
   What the screenshots show:
   - His day folders are named `2016_03_17` (underscores), and the chosen
     folder is the **year** folder, so SV saw no `YYYY-MM-DD` day folders and
     showed "This folder has no day folders".
   - The copy then groups every picture in the **whole year** by capture
     date. "2016-04-01" is a date SV computed, not a folder name; his folder
     is called `2016_04_01`. So those days probably *do* exist, but only under
     his own naming, and they lie outside the trip's dates.
   - Only two days inside the range: those were the only March folders with
     JPGs; the others hold only CR2s. This ties to bug 1.
   With the date fix the days are now the real shooting days. Still to decide:
   - The copy should honour the trip's start and end date, or at least
     preselect only the days inside the range — **BUILT 2026-12-15, awaiting
     your test**: Read Card or Folder ticks only the days within the trip's
     dates; the others are grey and can still be ticked. When no day lies
     within the dates, nothing is unticked and a line says to check them.
   - Recognise his own day-folder naming — **DONE 2026-12-13, tested,
     committed 34da23a**. Decided with the user: any format, made
     explicit (DD-MM-YYYY is only ambiguous when guessed). Create Trip
     suggests the format, checks it against the pictures' capture dates,
     and saves it in trip.ini (`day_format`). The folder name is turned into
     our YYYY-MM-DD the moment it is read, and back only at the last step
     (finding his existing folder first; it may carry a label). Step 1
     (`a29f0de`) put every read/build of a day folder behind
     `utils/day_folders`; step 2 made those wrappers convert.
   - The red "web address is already used" warning was solved by the
     "Use 'Costa Rica 2016'" button, which works as intended.

### Suggestions

4. **Do not require a copy of every RAW** — **ASKED**
   His working disks are expensive internal SSDs; copying every RAW would
   force him to cull much harder up front. We asked about his process: what
   he does from the card, what on the computer, and where he keeps
   the sidecars.
   Option to think about: a trip that reads the pictures *in place* (his own
   folder, read-only), instead of copying them.
   2026-12-14: his idea taken further — **cull on the card, copy only the
   keepers** ("aggressively purple, then copy the best"). Plan for review:
   `docs/plans/cull_on_card_plan.md`. To be tried on a full card into a
   throw-away master.
   2026-12-14/15: **built** as "Choose before copying" (commits 35a2557 …
   7e4c12a). **But it was not his request** (see the correction above): he
   works from an SSD, not a card. The feature stays, for people who do
   shoot to cards. For Paul: OPEN — to understand his set-up first (SSD =
   current trip, database = JPGs, RAWs on the NAS).

5. **Works without DxO PhotoLab** — **ANSWERED 2026-12-14**
   He does not use PhotoLab. We asked what he uses to make his JPGs today.
   Answer: **Canon Digital Photo Professional** (DPP), also for his first
   selection. DPP writes its edits *into* the CR2 (the mtime issue of item 1)
   and can make good JPGs itself. Still to find out: whether DPP's JPGs can
   take the place PhotoLab's `_DxO.jpg` has in SV.
   2026-12-15: tested DPP 4.22 ourselves (with his R7 serial — to tell him).
   DPP writes its recipe INSIDE the CR3 (+32 bytes); his sample already held
   his own crop. ExifTool reads the crop (CanonDR4 CropX/Y/Width/Height). The
   JPG lands next to the RAW with the RAW's name — SV takes it as the picture
   shown, like a PhotoLab render. DPP opens on the file it is given, but does
   not take a second one while open. Backlog ch.3 "Work with the camera
   maker's free program". To talk with Paul about his expectations.
   2026-12-16: **DPP crops are taken over** (tested by the user): on a copy from
   a folder, and with *Get crop from the RAW file…* for pictures copied earlier.
   Three of his five samples get their crop; the 6D's is in the old DPP 3
   recipe, which SV cannot read yet. The focus distance of Canon files shows too.
   SV's own Create JPG is basic (no sharpening or noise reduction). Every
   path that assumes PhotoLab should have a clear non-PhotoLab route.

6. **Crop in other aspect ratios** — **DONE, shapes confirmed by the user 2026-12-16**
   Today the crop keeps the camera's ratio (3:2 Canon/Nikon, 4:3 Olympus).
   He wants free choices: 16:9, 3:2, 1:1, 2:3 …
   Built: a CROP section at the top of the Editor's right panel (the toolbar's
   Snap size / Rotate crop moved there): Original, Free, 1:1 … 2:1, your own
   shapes (remembered), Landscape / Portrait, Apply / Cancel.
   Decided with the user: a SHAPE belongs to the crop; a fixed SIZE such as
   3240×2160 means "scale so as much of the picture as possible fits", and
   belongs to Make JPG (item 7). 2000×1500 from Snap size is a different thing:
   that many pixels of the picture, at 100 %.

7. **Resize on the short side, to any size** — **DONE, confirmed by the user 2026-12-16** (exact pixel size, and New file name)
   2026-12-16 test: "New file name" replaced the JPG instead (the culling
   viewer skipped the question for a JPG made in the same session), and the new
   name would have been `-HEIC-2` for a RAW. FIXED and confirmed: the
   second JPG is `<name>-JPG-1.jpg`, `-2` … (the "-jpg" marker keeps it the
   same picture; `_1` would make it another one).
   Built as a print size in the CROP section's Size list (3840×2160,
   3240×2160, 2160×2160, 1440×2160, your own): the crop takes its shape and
   Make JPG makes exactly that size. Make JPG now also recognises a JPG it
   made earlier and, after a new crop, offers to make it again.
   Create JPG only resizes on the long side. He almost always wants the short
   side (2160 px for 4K TV slideshows and desktop backgrounds: 3840×2160,
   3240×2160, 2160×2160, 1440×2160); long side only for panoramas.
   "Not only in multiples of 100" — we asked whether that is an existing
   limit in SV or a wish. We also asked what he means by long/short axis
   (answer above: long/short *side* of the picture).

## Ralph — Sony samples (December 2026)

**2026-12-14 (WhatsApp):** works on a **Mac** with **DxO PhotoLab 9**, his
only photo program — the same set-up the app is built around, so the
reference profile for the Mac port.

### Samples received

15 ARW files in `D:\code\camerafiles\Sony` (10 × A1 II, A1, A7C II, A7 V,
A7R V, A9 III). Camera checklist 2026-12-13: date, sidecar, focus distance and
preview pass on all; the RAW decode fails on the **A7 V (ILCE-7M5)** —
LibRaw 0.22.1 does not know it yet — so the 100 % view and Make JPG use the
camera's embedded JPEG there.
On a Mac the A7 V does decode, at 7008×4672 (macOS's own decoder; tested by the
user 2026-12-16), so this limit is for Windows only.

### Bugs

1. **No AF point on Sony files** — **DONE, confirmed by the user 2026-12-16**
   The Sharpness tab drew no AF point, and said "not read from a JPG" for an
   ARW. Sony support added (`engine/af_point.py`): `FocusLocation` (Y down,
   measured on these files) with `FocusFrameSize`; 12 of the 15 get their
   AF area. The other 3 kept no AF area (landscapes, manual focus): their
   point is shown all the same, and the legend says so (your call: a weird
   point is still worth seeing). First impression: "the best autofocus I saw
   so far, really on the eye in almost all cases".
   Mac or Windows? The files cannot tell: untouched camera originals. The wrong "JPG" line was the view checking a path it never
   stored — it said that for every picture without an AF box.
