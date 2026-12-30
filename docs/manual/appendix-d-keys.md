# Appendix D — Keys in the picture viewers

These keys work the same in all three picture viewers — the **Species Image
Preview** grid, the **Rating Editor** grid, and the **Editor** — so
culling feels identical whichever one you're in.

`Ctrl+Home` / `Ctrl+End` additionally work in the **Biota Browser**'s card
grid (tree, search results and the flat all-species index). That grid has no
focused card — it is navigated by clicking — so there the pair scrolls to the
top / bottom rather than moving a cursor.


## Selection

| Key | Action |
|-----|--------|
| `[` | Set the start of a selection range at the focused picture |
| `]` | Set the end of a selection range at the focused picture |
| `Ctrl+A` | Select all pictures (grids) |
| `Ctrl+D` | Deselect all (grids; also Editor, same as `Esc`) |
| `Esc` | Clear the selection |

(`[` … `]` select an inclusive range in display order.)

The usual Windows clicks work in the grids as well — an extra, never the only
way:

| Click | Action |
|-------|--------|
| `Ctrl+click` | Add the picture to the selection, or take it out |
| `Shift+click` | Select the range from the last clicked picture to this one (like `[` … `]`) |
| `Ctrl+Shift+click` | Add that range to the selection |

A plain click only moves the cursor; it never clears the selection.
Right-click ▸ **Add to selection** does the same as `Ctrl+click` without a key.

In the **Editor**, right-clicking the image, the panel or a filmstrip
thumbnail opens the **same menu as the grid it was opened from**, for the
current selection (or just that one picture, if nothing's selected) — no need
to remember `[` / `]` first.

## Moving the cursor (grids)

| Key | Action |
|-----|--------|
| `←` / `→` | Move the cursor one picture left / right |
| `↑` / `↓` | Move the cursor one **row** up / down |
| `Ctrl+Home` | Jump to the **first** picture |
| `Ctrl+End` | Jump to the **last** picture |

## Rating, colour, and moving on

These apply to the **focused / current** picture and then **advance to the next
picture** (across group boundaries). Use the toolbar "Set rating…" / "Set
species…" for bulk edits over a multi-selection.

| Key | Action |
|-----|--------|
| `Ctrl+1` … `Ctrl+5` | Set rating to 1–5 stars |
| `q` `w` `e` `r` `t` | Set rating to 1–5 stars (aliases — easier than `Ctrl+5`) |
| `Ctrl+0` / `p` | Clear rating (0 stars) |
| `1` … `5` | Set colour label: **1 Red · 2 Yellow · 3 Green · 4 Blue · 5 Purple** |
| `0` | Clear colour label |
| `Space` | Move to the next picture (no change) |
| `←` / `→` | Previous / next picture (Editor) |
| Mouse wheel | Over the image in the Editor: up → next, down → previous |
| `j` | **Files of this picture**: all its JPGs beside the RAW |
| `f` | Editor: toggle **Fit ⇄ Camera JPEG** (the quick zoom double-click uses). The **RAW 100%** tab is a third tab, reached by clicking it |
| Double-click image | Editor: open the RAW 100% tab centred on the clicked spot |
| `v` | **Play the movie** — in the grids and the Editor alike. On a movie, clicking the picture plays it too |

## 100% (full-resolution) view — Editor

A **RAW 100%** tab shows the picture decoded from the RAW at full sensor resolution
(the embedded preview is only ~3200×2400). It's decoded lazily on first view and
cached, so later views are instant. **Blue/Purple** pictures are skipped (already
rejected). Drag with the left mouse button to pan; the 1:1 point **stays put as
you move through a group** (→ / Space), so a set of similar shots compares at the
same crop and the sharpest one stands out.

While the RAW 100% tab is active, **navigation steps over Blue/Purple** pictures
(→ / ← / Space / wheel) — you flip only through the live candidates. The Fit tab
and the grids keep normal navigation, so a reject is still reachable to re-judge.

## Crop suggestion — Editor

The **✂ Crop** button (top-right) rough-cuts a crop to hand to DxO PhotoLab /
Lightroom as a starting point — SpeciesViewer isn't a precise editor, it just
seeds the recipe. Click it and the viewer swaps to the **uncropped** frame with
an overlay, and a **CROP** section appears at the top of the panel on the right:

- **Left-drag** to draw; drag a **corner** to resize; drag **inside** to move.
- The crop appears at once: the largest crop of the chosen shape, centred.
  Applying it untouched when it is the whole picture changes nothing.
- **Shape** sets the crop's proportions. **Original** is the camera's own
  (4:3, 3:2, … — the nominal ratio, so a 4:3 body gives 1200×900, not the
  sensor's 1200×899); **Free** lets you draw any rectangle; then 1:1, 5:4, 4:3,
  7:5, 3:2, 16:10, 16:9 and 2:1. **Your own shape…** takes any ratio (5:4,
  65:24, 2.39:1) and keeps it in the list. Changing the shape reshapes the crop
  around its centre. The shape you chose last is the one you start with.
- **Landscape / Portrait** turns the crop — a horizontal crop from an upright
  picture, or the other way round.
- **Turn** straightens the horizon: the slider goes to 15° either way, the number
  box to 45°; above zero is clockwise. Or click **Draw horizon** and draw a line
  along the horizon, or along something that should stand upright, such as a pole:
  the picture is turned to fit it. The crop stays on its subject and becomes
  smaller where it would show an empty corner; turn back and it grows again.
  **0°** undoes the turning. A fine grid shows while you turn.
- **Size** — one of three, which exclude each other:
  - **As drawn**: the crop as you draw it.
  - **100 % — snap to 1000–2000 px**: after every drag the long side snaps to
    the nearest of **1000 · 1200 · 1500 · 2000** of the picture's own pixels,
    never more than 2000 — a crop shown at 100 %, never scaled.
  - **A print size** such as **3240×2160** (also 3840×2160, 2160×2160,
    1440×2160, or **Your own size…**): the shape follows the size, and
    **Make JPG** scales the crop to exactly that size — as much of the picture
    as fits. It stays the Make JPG size, for every picture, until you choose
    As drawn or 100 % again. When the crop has fewer pixels the CROP section
    says it will be enlarged.
- The crop's size in the picture's own pixels shows under the rectangle and in
  the CROP section.
- **Enter** or **Apply** applies · **Esc** or **Cancel** cancels · double-click also applies.

When the picture's JPG was made by **Make JPG**, applying a new crop offers to
make that JPG again with it.

Applying writes the crop to **both** the DxO `.dop` and the Lightroom `.xmp`
(creating the sidecar if none exists), then the grid, filmstrip, and large image
re-decode to show it. Note: PhotoLab reads a sibling `.dop` on **first
discovery** of a RAW — write the crop before the folder is opened in PhotoLab, or
force a "read from sidecar" there. The tool is offered for RAW pictures during
culling.

## Copy and paste (all viewers)

| Key | Action |
|-----|--------|
| `Ctrl+C` | Copy the species name |
| `Ctrl+V` | Paste it onto the selection (else the focused picture) |
| `Ctrl+Shift+C` | Copy GPS + place |
| `Ctrl+Shift+V` | Paste GPS + place likewise |

The two buffers are **trip-wide**: they live in the app, not in a viewer, so a
name or a fix copied while culling 2026-09-13 pastes straight into 2026-09-14.
They last for the session and are not written to disk — copying a name again is
cheap, and a coordinate pasted from a buffer restored weeks later would be a
data-integrity bug wearing a convenience's clothes.

What travels is the **stored subject**, not the displayed name: `greater ani,
male`, so the sex/age/plumage qualifier goes with it, exactly as it does for
`a`. Pasting the displayed name would write a different string
than the source picture carries.

`Ctrl+C` with several pictures selected copies the species they **agree** on. If
they disagree it copies nothing and **leaves the buffer alone** — a copy that
silently picked one of two names would be worse than one that refuses, because
the wrong name then travels to every later paste. Blank pictures among named
ones don't count as disagreement.

`Ctrl+Shift+C` is singular by nature, so on a selection it takes the first
picture **in display order** that actually has a fix — on a range, that reads as
"the place this group was taken".

`Ctrl+V` writes exactly like `a` does, through the same path: one batched
exiftool call, a sidecar authored where a RAW has none, the name bumped to the
front of the **recent species** list, and a message box if nothing reached the
disk.

The Species Image Preview's right-click **Copy GPS + place** / **Paste GPS +
place** use the same buffer as the keys — the menu and the key are two doors
into one drawer. Beside them, **Remove GPS + place…** undoes a paste (only for a
position placed by hand, never a camera fix), and **Copy date/time** / **Set
date/time…** / **Move to day…** fix a picture without a capture date — menu
only, no keys (see the manual, ch. 10, "Fixing where and when a picture was
taken").

A paste writes the **whole selection in one pair of exiftool calls**, not one
pair per picture, so twelve pictures cost the same two calls as three hundred.
(The right-click paste used to do it per picture; it now goes through the same
batched path.) The cursor shows a wait while it writes.

**Where paste-GPS does nothing:** the **Rating Editor** can copy GPS but not
paste it. Its collection keeps coordinates in memory for the map but has no
location-writing plumbing, so a paste there reports *"Nowhere to write GPS on
these pictures"* rather than pretending. Species copy and paste work there
normally.

## The map's no-GPS strip

Separate from the picture viewers above: these work in the **Map** dialog, on
the strip of pictures that have no coordinates yet.

| Key | Action |
|-----|--------|
| `Ctrl+A` | Select every picture still in the strip |
| `[` / `]` | Select the range between two thumbnails |
| `p` | **Suggest a position** — interpolated from the photos taken before and after |
| `n` | **Find a place by name…** |
| `z` | **Peek** — the picture full-size, read-only |
| `Enter` | **Place here** — confirm the pending placement |
| `Esc` | Cancel the pending placement (and, with none pending, close the map) |
| Mouse wheel | Scroll the strip **sideways**, one thumbnail per notch (it is one row; there is no other direction to go) |

`p` and `n` act on the selection, using the last-clicked thumbnail as the
reference — the keyboard equivalent of the cell under the pointer when you
right-click. Neither **commits** anything: both land in the same draggable pin
and *Place here / Cancel* bar as every other placement route, so the spot is
still yours to nudge or reject. `p` estimates from **one** picture (a time
interpolation needs one capture time) but places **all** of them, and the
confirm bar names which picture the estimate came from.

`z` opens the Quick view in **peek** mode: arrows, zoom, `Esc`, and nothing
else. Every culling key is off there — while geotagging, an `x` or a `3`
pressed out of habit would label a picture you were only checking — and one
pressed anyway says so in the badge rather than doing nothing. It steps through
the whole strip, not just the selection, because the neighbours are usually
what remind you where a run was taken.

When the confirm bar opens, **Place here** takes the focus and is filled in the
accent colour, and the bar itself says *Enter places · Esc cancels* — so a whole
run can go `[` … `]` → `p` → `Enter` without touching the mouse. The pin stays
draggable throughout; taking the keyboard doesn't take the mouse.

After a placement the strip **lands on the picture that followed the ones you
placed**, back at the left edge. (It used to keep its scroll position while the
content shrank underneath it, so placing fifteen skipped fifteen more.)

## Filtering and refresh (Species Image Preview only)

Unlike everything above, these three are **not** shared — they exist only in the
Species Image Preview grid, which is the one that carries the colour-filter bar.

| Key | Action |
|-----|--------|
| `g` | Toggle the **keepers** filter — Red + Yellow + Green in one grid rebuild; press again to clear it |
| `h` | Clear the colour filter |
| `F5` | Read the day again, like the **Refresh** button: on a trip day this runs Read & Summarize |

`g` exists because picking the three keeper colours from the toolbar is three
separate grid rebuilds; `g` is one.

## The AI… suggestion (master Species Viewer and its Editor, while the AI… dialog is open)

| Key | Does |
|---|---|
| `k` | **Keep** the picture (or the selection), whatever the suggestion says — the bin goes, a dashed green frame shows it is your choice |
| `b` | **Bin** it, whatever the suggestion says — a bin with a dashed purple frame |

In the Editor `k` / `b` act on the picture on screen, and the **Sharpness** tab draws the
same frame around it (purple with a bin, green, dashed when it is your choice) — so you can
step through a burst at 100 % and decide there. Press the same key again to give the picture back to the suggestion; the card's
right-click menu has the same three choices. Only a picture without stars that
is Green or has no colour takes them — your keepers and your Blue/Purple pictures
are yours already. Nothing is written: your choices last while the dialog is open.

## Dialogs (apply to the selection, else the focused picture)

| Key | Action |
|-----|--------|
| `s` | Open the **species** dialog |
| `a` | **Quick species** — copy the species the selection already agrees on, no dialog (falls back to `s`) |
| `Ctrl+C` / `Ctrl+V` | **Copy / paste a species name** between pictures — and between days |
| `Ctrl+Shift+C` / `Ctrl+Shift+V` | **Copy / paste GPS + place** likewise |
| `c` | Open the **rating / colour** dialog. It shows the stars and the colour the pictures share; what you do not touch stays as it is. *No stars* and *No color* clear |
| `f` | **Preload RAW 80%** — decode the RAWs now, so the Editor's RAW tab opens at once (the percentage is the one in Settings ▸ Decode quality) |
| `l` | **Get location** — reverse-geocode GPS → write `Location/City/State/Country` to the XMP |
| `z` | **Quick view** — the camera JPEG only, zoomable; `←`/`→` step, `Esc` closes |
| `v` | **Play the movie** under the cursor, in the Quick view (with sound; `Space` pauses). Does nothing on a still |
| `x` | Set colour to **Blue** — no dialog, one write, then moves on (see below) |

`z` opens a stripped-down viewer — just the camera's embedded JPEG, no RAW
decode and no metadata panel, so it appears instantly. It exists for a fast
"zoom in to check the species" without the Editor's startup cost.
Scroll to zoom, double-click for 1:1, drag to pan. The **same culling keys as
the grid** work here — `1`–`5` colour, `q w e r t` / `Ctrl+1`–`5` stars, `0`
clear, `x` quick-Blue — each writes and steps to the next picture, so you can
cull while pixel-peeping. On close the grid cursor lands on the last picture
you looked at and any card you changed repaints; nothing else changes.

`a`, `s` and `c` work in the Quick view too. The view itself owns no species or
rating UI — building one would be exactly the startup cost it exists to skip —
so it hands the action up to the grid that opened it, which runs its own
handler. Two things follow from that:

- Any dialog opens **as a child of the Quick view**, so it can't end up behind
  it. The Quick view stays open underneath.
- They act on the `[` … `]` **range** when one is marked, else on whatever the
  grid already had selected when you pressed `z` (a `Ctrl+A` or a click
  selection counts — it needn't be bracket-made), else on the picture on
  screen. Marking a fresh range here replaces the inherited one. That's
  deliberately unlike `x` and the digit keys, which are write-and-advance keys
  and always act on just the current picture.

The Quick view's title carries **every name the picture has** — your own
language, English and scientific, ordered by your Preferred-names profile, with the sex/age
suffix — so an `a` or `s` there is visible without a panel, and the name can be
checked against a field guide in either language.

`a` also reports itself in a **top-right badge** — *"Species name set for 23
pictures"* — in the same style as the top-left interaction hint. It clears on
the next key, typically the `←` / `→` that moves you on, rather than on a
timer, so it is still there if you looked away. `s` and `c` get no badge: their
dialogs report their own result and then close, which is the acknowledgement.
`a` has neither, and silence after a write that touched thirty pictures is
indistinguishable from a key that did nothing. A successful dialog-free `a` also clears the `[` … `]` range,
so the next key press lands on one fresh picture instead of re-acting on the
group; a fall-back to the dialog leaves the range marked, so cancelling doesn't
lose your selection.

`a` is `s` minus the dialog, for the one case that needs no decision. Name one
guide frame of a burst, select the burst with `[` … `]`, press `a`: the name is
copied onto all of them in one batched write. Any **sex / age / plumage**
qualifier rides along — it lives in the subject string next to the name
(`greater ani, male`) — so the whole burst gets the attribute too.

A name applied with `a` is bumped to the front of the **recent species**
quick-pick list, exactly as a dialog commit would — the qualifier is stripped
first, so a token like `juv` never lands in the list as if it were a species.

`a` opens the regular **Set species** dialog instead whenever the selection
doesn't say one unambiguous thing:

- **nothing** in the selection is named — there'd be nothing to copy;
- **several different** names among them;
- the names agree but the **qualifiers don't** (`greater ani, male` beside
  `greater ani, female`) — picking a sex for the whole burst is a decision, not
  a keystroke;
- only **one** picture is targeted — there's nothing to copy it onto.

`l` reverse-geocodes each picture's GPS (OpenStreetMap/Nominatim, English) and
writes the place name into the XMP. It's throttled and **deduplicated by
distance** — consecutive shots within ~100 m of the last fix reuse it — so
`Ctrl+A` then `l` does a whole day with only a handful of lookups. Pictures
with no GPS (or nowhere to write) are skipped.

`x` is a shortcut for the common "prep this batch for delete" step: select a
range with `[` … `]`, press `x` to stamp them all **Blue** in one write and
move the cursor past the group (clearing the selection), then delete the
Blue-tagged pictures from the toolbar — no rating/colour dialog in between.
With nothing selected, `x` stamps just the focused picture and advances to
the next one, same as the digit colour keys. Rating is left untouched.

Notes:
- Keys are ignored while a **text field** (description or species name) has
  focus, so typing there is never hijacked.
- Rating/colour are only applied when the picture can carry them (e.g. a RAW
  with an XMP sidecar); otherwise the key is ignored.
- The colour order matches the on-screen swatches (Red, Yellow, Green, Blue,
  Purple).
