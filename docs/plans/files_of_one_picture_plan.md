# The files of one picture

*Written 2026-12-29. Status: BUILT 2026-12-29, awaiting GH's test. Backlog 3.11.*

**As built, after GH's four rules (29 Dec), which replace the text below where it differs:**

1. All four problems are fixed.
2. The window opens in every viewer, the Editor and the Biota Browser.
3. Master and albums: **view only**, until GH or a user asks for more. The old
   menu entry *Delete a JPG* is gone there; *Use this JPG on the website* stays.
4. Trip: a lot is allowed unless the day is frozen. The JPG in use may go too (the
   next one takes its place), and a JPG in a blog may go, with a warning. The last
   JPG stays. Without a RAW, the original and the JPG in use stay. The review
   window of Add Pictures to Master is view only.
5. After GH's first test: a coloured box per crop (`engine/crop_match.py` looks each
   JPG up in the RAW's preview; no box when it is not sure), delete buttons in
   Compare, and the day grid shows the JPG the website uses.

## What it does

Right-click ▸ **Files of this picture…** (key **J**, for JPG; free in all three viewers)
opens a small window for the one picture you clicked:

```
 Files of this picture — 2026 Kreta-N3193788                    Kestrel
 ┌───────────┬──────────────────────────────────────────────────────────┐
 │  thumb    │ N3193788_DxO.jpg        On the website                   │
 │           │ 3240 × 2160 · 4.1 MB · 21 Mar 2026 · PhotoLab            │
 ├───────────┼──────────────────────────────────────────────────────────┤
 │  thumb    │ N3193788-JPG-1.jpg                                       │
 │           │ 1200 × 900 · 0.6 MB · 20 Mar 2026 · Make JPG             │
 │           │ [Use on the website]  [Delete this JPG…]                 │
 └───────────┴──────────────────────────────────────────────────────────┘
 ┌───────────┐
 │ RAW, with │ N3193788.ORF        Original
 │ crop drawn│ 5184 × 3888 · 21.4 MB · 19 Mar 2026
 └───────────┘
 Edits       N3193788.xmp, N3193788.ORF.dop
                                        [Compare two JPGs]      [Close]
```

- The grid stays one picture.
- The **RAW** is shown too, as the whole frame with the current crop drawn on it,
  so you see how heavy the crop is (GH, 29 Dec). The outline is the crop in the
  sidecars now; an older JPG may have been made with another one.
- The RAW and the edit files are for reference. They have no buttons.
- `-small` web copies are **not shown** and do not count as a JPG (GH, 29 Dec).
- **Compare two JPGs** shows two side by side. With exactly two JPGs it opens
  at once; with more, each row gets a tick box. No Ctrl or Shift clicks.
- **Who made it** comes from the file: our own Make JPG mark, else the Software
  field (PhotoLab, Lightroom), else "Camera" when it has camera notes, else
  "Unknown". One ExifTool call for the picture, off the GUI thread.

## ⚠ The delete

What goes: **the one JPG you clicked**, and in the master also its `-small`
web copy. It moves to the trash and can be restored. The question names the
exact files. Never offered for:

| File | Why |
|---|---|
| RAW, HEIC, `.xmp`, `.dop` | The `.xmp` may belong to the RAW and the JPG together. |
| The only or last JPG of the picture | Decided by GH, 29 Dec. A `-small` does not count: a picture with one JPG and its `-small` has one JPG. This also protects a species whose only JPG it is. |
| The JPG the website uses | Choose another first. |
| The camera's own JPG when there is no RAW or HEIC | Then that JPG *is* the original. If we cannot tell which one it is, none can be deleted. |
| A JPG named in a trip blog | Same rule as the colour delete. An unreadable blog list protects all. |
| Anything in a frozen day, a read-only master, or a picture still on its card | As everywhere else. |

Before each delete the files are looked up again on disk. If the drive is not
attached (`missing_drive()`), the window says so and offers nothing. After the
move we check that the file left its folder and arrived in the trash; a failure
(for example, the file is open in PhotoLab) is reported and the lists stay true.

## What exists already

| Part | Master and albums | Trip |
|---|---|---|
| Delete one JPG | `master_mutate.delete_jpg` | nothing |
| Choose the website JPG | `apply_pin_jpg` | nothing |
| Restore | Master trash | Trip trash window |
| Which JPG is used | your choice, else the biggest | **no single rule**, see below |

The master card menu has *Use this JPG on the website* and *Delete a JPG*, as
submenus of file names without a picture. That delete also takes the website
JPG and the last JPG. The window replaces both submenus.

## Problems found while planning

1. **Restoring a JPG in the master can damage its lists (bug today).**
   Restore writes back the whole picture row as it was at the delete. Tested on
   a temporary master: delete two JPGs, set Red, restore the first. The
   picture then lists the second JPG, which is still in the trash, and the
   master lists lose the Red. The files themselves are not affected. Fix: when
   the picture still exists, restore adds only the returning files and works
   out the rest again.
2. **One trashed JPG in a trip makes the picture look deleted.**
   `work_restore._trashed_pictures` treats every folder in the trip trash as a
   deleted picture. Card read and work restore both use it, and could then skip
   files of a picture you kept. Fix: a picture counts as deleted only when no
   picture file of it is left in the day folder.
3. **A locked file in the master.** `delete_jpg` changes the lists first and
   moves the file after. If the move fails, the JPG stays on disk unlisted and
   the menu does not catch the error. Fix: put the row back and say so.
4. **Trips choose a JPG in two ways.** The website step
   (`addSpeciesInformation`) takes a PhotoLab JPG, else the first; the grid
   (`better_jpg`) takes the longest name. They can disagree with two exports.
   The window must show what the *website* step takes, from one shared function.

## Steps

Each step can be tested and committed by itself.

1. **Make restore and trash safe** (problems 1–3), with tests. No new window.
2. **The window, look only**, in the trip, album and master viewers and the
   Editor. `engine/picture_files.py` (no Qt) lists the files and says per file
   whether it may go and why not; `gui/picture_files_dialog.py` shows them.
3. **Master and albums: choose and delete.** The two submenus go. After a
   change, the species page is rebuilt as after a colour delete.
4. **Trips: delete.** New `engine/trip_trash.trash_one_jpg`, to
   `.trash/<day>/<picture>/`, so the trip trash window can restore it. The day's
   lists are updated.
5. **Manual, F1 page and the keys appendix.**

Tests: every row of the "never offered" table; restore after two deletes in
either order; a locked file; a JPG-only picture; an unplugged drive; the
picture still found by a card read after one JPG went to the trash.

Not in this plan: the bulk version in Clean Up the Master, and choosing the
website JPG in a trip (open question 2).

## Decided (GH, 29 Dec)

Key J; the RAW is shown for reference; the only or last JPG can never be deleted
here; `-small` files are not shown.

## The questions as they were asked (answered by the four rules above)

1. **Two entries in today's right-click menu.** On a *master* picture with two or
   more JPGs (Master Species Viewer, or an album), the menu has *Use this JPG on
   the website* and *Delete a JPG (move to trash)*. With one JPG they are hidden.
   The new window does both jobs. Remove the two entries? *Recommended: yes.*
   The old delete also allows deleting the JPG the website uses.
2. **Trips: which JPG goes on the website.** When a trip picture has two JPGs, the
   program picks one itself. In the master you can overrule that; in a trip you
   cannot. Should the first version add that choice for trips? *Recommended: not
   yet.* The window shows which JPG is used and lets you delete the others.
