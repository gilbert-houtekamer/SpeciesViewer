# 10. The viewers

Five picture surfaces, reached from several menus. The menu chapters say *how to
open* them; this chapter says *what they can do* — and in particular what each
one's filters mean, because the filters are how a day of 800 frames becomes a
decision.

The keys are listed together in [Appendix D — Keys](appendix-d-keys.md), and are not repeated here.

## Telling them apart

| Viewer | Opened from | Shows | Edits? |
|---|---|---|---|
| **Biota Browser** | [Browser](02-browser.md) menu | A taxonomy tree, or one species' page | **No** — read-only |
| **Species Viewer** | Trips / Master / Albums | One species at a time, across a scope | Yes |
| **Culling grid** | Day review, the Days / Trip / Album panels | One day's pictures, all species | Yes |
| **Editor** | Double-click any card | One picture, big | Yes |
| **Map** | [Browser](02-browser.md) menu, or **🗺 Map** in a grid or panel | Where the pictures were taken, and your route | Only to place pictures without GPS |

They share a card, a selection model and a key set, so what you learn in one
transfers. The differences are in the filters, and those follow from the job:
the culling grid filters *within a day across species*; the Species Viewer
filters *within a species across dates*.

---

## What every card tells you

Cards are the common currency of all four viewers. A card carries the picture, a
caption, and a row of small signals.

| Signal | Means |
|---|---|
| ★★★☆☆ | Star rating (0–5). Click to set. |
| Colour edge / swatch | Colour label: **Red · Yellow · Green · Blue · Purple** |
| ✅ | Species is set and the picture is fine |
| ⚠️ | Species information is wrong or uncertain — hover for the message |
| ❔ | **No species set** — the pipeline will skip this picture |
| 📍 / ❓ | GPS present / missing |
| 📝 | Has a headline or description. Where editing is allowed it is a link to the editor; on a read-only card it is just an indicator. |
| ⌗ Crop | The picture carries a crop, from SpeciesViewer, PhotoLab or Lightroom, or [taken over from Canon's or Sony's program](#crops-made-in-canons-or-sonys-program) |
| 🔒 | On a committed (frozen) day — read-only |
| + JPG | A fresh DxO/Lightroom render is on disk that the master does not track yet. Click to register it. |

Which detail sits in each **corner** of a card — capture time, GPS, place — is
yours to choose per viewer: *File ▸ Settings ▸ Look & Feel ▸ Card corners*.

### The Attention model

In the culling grid, a card that **needs a decision** gets a red border and a
badge in the top-right corner. A card needs a decision when it has no species,
has a species error, or has no GPS. The badge names the first unresolved issue,
in that order:

| Badge | Means | Click it |
|---|---|---|
| **❔ species** | Nothing identified yet | Opens the species dialog |
| **⚠ ID** | The identification is questionable | Opens the species dialog |
| **❓ GPS** | Identified, but no coordinate | Jumps to the GPS fix |

Frozen cards are never flagged — there is nothing you could do about them.

This is the fastest read in the application: scan for red borders, and you have
your work list for the day.

---

## The Biota Browser

**Read-only.** The desktop twin of the website's biota tree, over a Trip, an
Album or the Master. Walks Kingdom → Phylum → … → Species as grids of
olive-framed cards; the frame is the site's own olive, so it reads as the same
collection.

It has **two modes in one window**:

- **Tree** — cards for the child taxa at this level. Click one to drill in.
- **Species page** — the clicked species' complete picture set, inline: hero
  photo, grouped shots, siblings.

### Controls

| Control | Does |
|---|---|
| **←** | Back to the previous view (the browser keeps a history) |
| **All species** | Switch to one flat, searchable list of every species — abandons the tree |
| **Rank:** | Restrict to one taxonomic rank, or *Any rank* |
| **Search names at this rank…** | Substring search, honouring the rank filter |
| **Names:** | Which name shows under each card — the name-language profile (see below) |
| **Columns:** | Cards per row, 2 to 8 |
| **Rank rail** (left) | Jump straight to any ancestor rank |
| **Breadcrumb** (above the grid) | Where you are: `biota › … › species` |
| **✦ Species page** | From a species' pictures, back to its page |

The **Rank + Search** pair together mirror the website's "search at a selected
taxonomic level": pick *Family* and type `Ardeidae`, or leave rank on *Any* and
type a name.

`Ctrl+Home` / `Ctrl+End` scroll to the top / bottom. The browser's grid has no
focused card — it is navigated by clicking — so those keys scroll rather than
move a cursor.

> **Why read-only matters.** The browser is the surface you can hand to a
> visitor, or open while you are thinking, without any risk of changing data. To
> edit what you are looking at, use the Species Viewer — the **✦ Species…** button
> in that viewer is the bridge in the other direction.

---

## The Species Viewers

One dialog, three scopes: **Trip Species Viewer**, the master's **Species
Viewer**, and the **Album Species Viewer**. Same machinery, different source and
different write rules. It shows **one species at a time**, as cards sorted best
first, and writes rating and colour changes straight to the XMP/JPG sidecars and
the CSVs.

> **A JPG without a RAW** keeps its name, colour, stars, text and place inside the
> JPG, where PhotoLab and Lightroom look for them. Every viewer shows what is
> there, and stores your changes in that JPG; the picture itself does not change.
> A species name you set replaces the keywords that were in the JPG.

This is where identifications actually get corrected.

### Choosing what you are looking at

| Control | Does |
|---|---|
| **Scope: Day / Trip / Trip+Master** | Which pictures of this species to show |
| **Day picker** | Which day — visible only in Day scope |
| **Species** | Which species: **type any part** of a name in your own language, in English or the scientific name (3 letters or more) — in the Trip, Album and Master viewer alike. |
| **Names** | The name-language profile — which of your own language, English and the scientific name reads out under each picture, as a fallback chain |

The third scope button changes meaning with the viewer:

- **Trip+Master** (trip viewer) — shows the species' existing *master* pictures
  alongside the trip's, greyed and read-only. The question it answers: *is this
  new shot better than what I already have?*
- **Master** (album viewer) — the species' **complete** master collection, every
  date, with the album's own pictures tagged.

> With ~2000 species in the master, the species box is editable and filters as
> you type, matching anywhere in the name — not just the start.

### Filters and order

| Control | Does | Combines? |
|---|---|---|
| **Camera** | Only pictures from one camera body | Yes |
| **Sort** | `Rate ↓` (best first, the default) · `Rate ↓ (re-sort)` · `Time ↑` · `Time ↓` · `Camera` | — |
| **JPG only** | Only pictures that have a JPG file. **On by default.** | Yes |
| **Colour dots** | Only these colour labels — multi-select; **Grey** means *no label* | Yes |
| **Columns** | Cards per row, 1 to 8 | — |

All the filters combine. The colour filter is the one to reach for before a
cull: turn on Blue only, and you are looking at exactly what **✖ Blue** would
delete.

The **sort** choices are not cosmetic. `Time ↑` puts near-identical burst frames
next to each other, which is what makes duplicate-culling quick. `Camera` groups
by body — useful on a trip shot with two.

The order **stays put while you cull**: give a card a star or a colour and it does
not jump away. Only `Rate ↓ (re-sort)` reorders after every edit. Pick an order
again to re-sort. The choice is remembered per viewer.

### Acting on what you see

| Button | Does |
|---|---|
| **Map…** | Plot the *shown* pictures of this species on a map. In the **Master** Species Viewer, when pictures in view have no GPS (and the master may be changed on this computer), you can **place** them: a tray holds the pictures without GPS — drag one onto the map, or right-click it → *Find a place by name…* (it starts with the place already written on the picture). Right-click → *Select this outing* (or **o**) selects every picture shot in the same run, so one placement covers them all (see [Placing pictures without GPS on the map](#placing-pictures-without-gps-on-the-map)). When the species also has GPS points, Map… first asks which of the two maps you want. A place you set can be dragged again later; a camera's own coordinate never moves. |
| **✦ Species…** | Open this species' page in the Biota Browser (hero, grouped photos, siblings) |
| **↻** | *(master-backed)* Re-read this species from the master and repaint |
| **↻ Web** | *(master-backed)* Rebuild this species' website page and upload it |
| **AI…** | *(Master and Album)* Which pictures of this species could go — a suggestion, nothing is changed. Shows the species' pictures, days and places, what you kept (stars, Red, Yellow, a JPG), and how many pictures without stars that are Green or have no colour could go. It measures how sharp the subject of each picture is (the first time for a species takes a while, then it is instant), groups frames of one pose, and keeps the sharpest of each pose per day; the settings are yours to change, and the result is shown per day. The number kept per day is higher for a species you saw on few days (12 for one day, 9 for two, down to 4 from 32 days). Stars count as *kept* only above the day's usual: on a day where nearly every picture has the same stars — 1★ on every day of Brazil 2026 — those stars protect nothing; more stars still do. While the dialog is open the viewer shows the suggestion on the cards: a **bin** on a greyed picture that could go, a **green frame** on one it keeps (nothing is written; closing the dialog takes them away). Pick a day in the table — with the mouse or the arrow keys — and the viewer moves to that day's first picture that could go. Disagree with a picture? **k** keeps it, **b** bins it (also on the right-click menu; the same key again gives it back to the suggestion) — your choices show with a dashed frame and are counted in the dialog. When you agree, **Mark the bins Purple…** sets Purple on every picture with a bin (yours included) — after asking, and nothing is deleted: the Purple ✖ does that when you choose. **Undo the last marking** puts back each picture's own colour (Green or none), also after the dialog was closed, and leaves alone a picture you changed since. AI… turns *JPG only* off (it would hide every picture that could go) and shows the pictures in time order, for this look only — your saved order is kept. A **yellow frame** marks the sharpest kept picture of each encounter (pictures more than an hour apart are a new encounter) where you have no Yellow, Red or JPG yet — press Yellow on it if you agree. In an **Album** it looks only at the album's pictures (its Day or Album choice); how often you saw the species, which sets the number kept per day, still counts your whole master. In a **Trip** AI… is the culling grid's day AI (see AI… under the culling grid below), over the day or the whole trip in view, all species at once: a group button or a species in its table shows those pictures across species; picking a species in the viewer goes back. It suggests no names there (your trip's pictures carry yours), and a frozen day is never changed. |
| **✖ Blue** | Delete all Blue-tagged pictures (to trash) |
| **✖ Purple** | Delete all Purple-tagged pictures (to trash) |

> **The ↻ button exists because of a real trap.** A fresh DxO JPG sitting in the
> species folder is invisible to the master until something scans for it — which
> is why regenerating a page can come back looking unchanged. **↻** does that
> scan, and ingests anything new it finds.

Select one or more cards and **right-click** one of them; the menu acts on the
whole selection. To build a selection without holding a key, right-click a card
▸ **Add to selection** (and *Remove from selection*). The usual **Ctrl+click**
and **Shift+click** work too; a plain click never clears the selection. Two of the menu's entries
name the pictures:

| Menu item | Does |
|---|---|
| **Set species…** | Identify the whole selection at once |
| **Move to existing species…** | Reassign the selection to a *different existing* species — the two swans mislabelled among the ducks. Constrained to the trip's species list: no new species, no GBIF lookup. |

In a trip, the same menu also has the place and time entries of the culling
grid (see [Fixing where and when a picture was taken](#fixing-where-and-when-a-picture-was-taken)):
**Copy / Paste GPS + place**, **Remove GPS + place…**, **Copy date/time** and
**Set date/time…**. Only **Move to day…** is not here: when a new date falls on
another day of the trip, the Species Viewer says so, and you move the picture
from that day's culling grid.

**Esc** clears the selection.

In the **Master** Species Viewer, **Uncertain only** narrows the species list to
the ones with an open identification (see
[Naming a picture](#naming-a-picture)), grouped by family, and switches *JPG
only* off.

### When things are locked

Two independent locks hide the editing actions, each with a banner saying so:

- **A committed (frozen) day** — 🔒 the day is published; reset the trip to unlock.
- **A read-only master** — in an album, on a machine not permitted to write the
  master.

In Trip scope with only *some* days frozen, the actions stay available: they
operate on the editable pictures and skip the frozen ones.

> **In an album, a cull deletes MASTER pictures.** They go to the master's
> `.trash` and are undoable — but this is the real collection, not a working
> copy. The album viewer therefore starts with the delete buttons hidden until a
> load has confirmed this machine may write.

**Pictures with a JPG.** Blue/Purple delete leaves master pictures that have a
JPG alone, unless you tick **Also delete the … pictures that have a JPG** in the
confirm window (off by default). Use it for a species with many JPGs of the same
pose. What happens:

- Published blogs — trip and album — keep their own copies and do not change.
  An album blog you *rebuild* later reads the master, so a deleted picture is no
  longer in it.
- The website page of each species involved is rebuilt and uploaded straight
  away. Without a connection you get a warning naming those species; open each
  later and press **↻ Web**.
- Nothing is removed from the website itself: the old picture files stay there.
- If a species would have no photo left on its page, the confirm window names it.
- **Master ▸ Master Trash…** puts a picture back with its counts and its
  place on the species page, and offers to update those pages.

---

## Naming a picture

The species dialog opens from a card's species badge, from **Set species…** in
the right-click menu, and from the Editor. It is the same everywhere.

**Type any name.** Your own language, English, scientific, or a local name you taught it —
the suggestions match anywhere in the name. **look in trip names** narrows the
suggestions to species already on this trip (off by default; remembered). The
recently used species sit as buttons above, for one-click naming.

**A name it does not know** gets a question with these choices:

| Choice | Does |
|---|---|
| **Yes** | Keep the name as typed; it is looked up (GBIF) at the next Read & Summarize |
| **No** | Back to the box, to correct it |
| **Local name…** | The name a guide used. Pick the species it means: the picture gets that species, and the name is remembered for it — in the master and the trip, and on every computer the trip travels to |

**When you are not sure.** Two ways to say so; neither counts as a species in any
total, on any page or in any species count, until you settle it:

- **A group name** — type the genus with *sp.*: "*Oplurus* sp.". It is filed with
  its family.
- **Certainty** — in *Sex / age / plumage / certainty*, choose **probable**
  (shown as "cf.") or **possible** (shown as "?"). Leave it empty for a certain
  identification.

To find the open ones again: the purple **?** filter in the culling grid, or
**Uncertain only** in the Master Species Viewer.

**A landscape** is not a species: press **Landscape / context photo** in the
species dialog or the Editor. The card then shows a green *landscape* badge until
it has a headline — a landscape goes into the blog only with a JPG *and* a
headline.

**Faster naming in a grid:**

- `a` gives the selected pictures the species they already agree on.
- Copy a species name from one picture and paste it onto others, also across
  days.

---

## The culling grid

The per-day contact sheet — one card per picture — opened by **Review & rate
pictures**, or from a day's *Pictures* cell in the Days, Trip or Album panel.
This is where a card of 800 frames becomes 40 keepers with names on them.

Unlike the Species Viewer, it shows **one day across all species**.

### The view filters

These are **mutually exclusive** — exactly one is active:

| Button | Shows |
|---|---|
| **⚠️** | Only pictures with a wrong / unresolved species name. **Right-click it** to switch the button to **No species yet** — the pictures with nothing tagged at all. Left-click always returns to the wrong-name set. |
| **📍** | Only pictures **without** GPS coordinates |
| **All** | Everything |
| **Species** | Only pictures that **have** a species — i.e. what an add-to-master commit would take |
| **?** (purple) | Only pictures whose identification is still open: a group name ("sp."), *probable* or *possible* |

> **A greyed filter button is information.** 📍 greys out when no picture is
> missing GPS. ⚠️ stays available even on a warning-free day, because its
> right-click **No species yet** is still useful there.

### The filters that combine

These stack on top of whichever view filter is active, and on each other:

| Control | Shows |
|---|---|
| **Find species…** | Only pictures whose species name contains this text |
| **Find file…** | Only pictures whose file name contains this text (e.g. `309`) — works even when the species is unrecognised, so it finds a problem picture by number |
| **JPG** | Only pictures that have a JPG |
| **Colour dots** | Only these colour labels — multi-select; **Grey** means *no label* |

### The rest of the bar

| Control | Does |
|---|---|
| **🔄 Refresh** | Read the day again: pictures and JPGs that came into the folder, and what you changed in PhotoLab or Lightroom. On a trip day this is **Read & Summarize**, so you need not go back to the trip overview for it; your filter and your place in the grid stay. **Refresh (3 new)** means the folder holds three pictures this window does not show yet. Also `F5`. Colours and ratings changed in another program come in by themselves when you return to the window. A day you have frozen or published is not read again: its button only re-reads colours and ratings. |
| **🗺 Map** | Plot the pictures now shown, all species, with the travel path |
| **AI…** | The AI's suggestion for the whole day (needs the AI models). It looks at every picture once (cached; the first time about a second per picture) and then shows on the grid a **bin** on the pictures that could go and a **name tag** per pose: gold with the AI's name and how sure it is (on a picture you named already, your name — and, where the AI thinks it is another species, *· AI:* with its name), grey for *not sure*. A first look at a new day is meant to prepare the day, not to make your final choice: only pictures that fall short themselves could go — out of focus, too small, or cut off by the edge of the frame (when the pose has a whole one that is in focus) — and every sharp picture stays. Tick **Thin out very similar pictures** once you know what you have: then also no more than *Keep per pose* (2) frames of one pose stay, and with **Fewer of species your master has often** (on) a species keeps no more pictures today than the master's own rule — 12 of a species your master never had, down to 4 of one you have on 32 days or more. A picture without an animal — a landscape, people, a market — never gets a colour from the AI. Pictures you already gave stars above the day's usual, Red, Yellow, Blue or Purple are left alone. Neighbouring poses that show the same animal (at most two minutes apart and alike to the AI) get **one name** by vote: the name the AI is surest of over all of them. The dialog shows the day in numbers and the species found — English and Dutch name, with their days in your master and how many stay; click a column title to sort (names A–Z first, numbers high to low first; again for the other way) — click a species to show **only its pictures** on the grid, click it again for all. **Show only:** **Stays**, **Best per species** (a **yellow frame** on the grid: the best picture to make Yellow — one per species and encounter (the same species more than an hour later is a new one): a whole animal, a name the AI is about as sure of as its surest, among the sharpest the biggest; none where you have a Yellow or Red picture or a JPG of it already), **Too many**, **Not good enough**, **Not in your list** (named, but not a species of your list yet) and **Nothing alive** (no animal and no name) each show just that group; the same button again shows all. The cut-offs: *Name from* (45 %), *Out of focus below* (15 %, sharp on the animal against your own master pictures) and *Too small below* (off). **What the AI names in <country>…** (the day's country, from its location) chooses the groups the AI names there — birds always; mammals, reptiles, insects, plants, … as you tick them — the same as the country's row in Settings ▸ AI species lists, which it makes when the country has none yet; a list not on this computer is fetched, and the day is named again at once. **Group similar pictures aggressively** (off; remembered, and used the next time you open AI…): faster on a slow computer — where the AI can follow the animal from one pose into the next, those poses share one name and fewer pictures need the AI's full look. Nothing is written until you press **Accept…**, which asks what to write and stays open, showing how far it is, until every picture is written and checked: **names** (only names from your own species list, at or above *Name from*, and only on pictures that have no species yet — on a culling day; **Also names not in your list yet** adds those species to your list first), **Purple** on the pictures that could go, **Green** on the ones that stay (off unless you tick it), and **Yellow** on the best picture of each species instead of Green (off unless you tick it; Red stays yours). **Name N** on a species row — or **N** for the selected row — gives that species' pictures the AI's name in one step: only where no species is set yet, also a name not in your list (added to your list first), and no colours; **Undo the last accept** puts it back. Nothing is deleted: Purple pictures go when you delete Purple. **Undo the last accept** puts the colours and species back — only where they are still what the AI wrote; anything you changed since stays. Closing the dialog takes the marks away. |
| **✖B** / **✖P** | Delete all Blue / Purple pictures (to trash). A picture still on its card is never touched: it is simply not copied |
| **Copy the keepers…** | Only on a day with pictures still on a card (see below): opens [Copy the keepers](04-trips.md#copy-the-keepers) for this day; afterwards the day opens again with the copied pictures |
| **Per row:** | Cards per row, 1 to 10 |

Select cards and **right-click** one to act on the whole selection;
**Esc** clears it. Right-click ▸ **Add to selection** picks pictures one by one
without holding a key; **Ctrl+click** and **Shift+click** work as in Windows.
In the same menu, **Use as album/trip banner…** cuts the
wide banner for the album's or trip's web pages from that picture (see
[Albums](07-albums.md#select-or-update-album)).

**Pictures still on the card.** A day you [chose before copying](04-trips.md#choose-before-copying)
shows its pictures whose RAW is still on the card from the previews kept on this
computer, with an **ON CARD** badge. You cull them as usual: colours, stars,
names and places go into their XMP in the trip. AI… measures them on the
previews. In the Editor, the *100%* and *Camera JPEG* tabs read the RAW from the
card when it is in (and say which card to put in when it is not); *Crop* and
*Make JPG* need the RAW in the trip and wait until it is copied.

`z` opens **Quick View** — the camera's own JPEG, big and zoomable, with the
culling keys (`1`–`5` colours, `q`/`w`/`e`/`r`/`t` stars) still working.

> **🔄 Refresh is the answer to "I changed it in PhotoLab and nothing happened."**
> The colour and rating live in the sidecar; SpeciesViewer re-reads on focus, but
> if you have both windows visible at once, press it.

### Fixing where and when a picture was taken

The right-click menu of a trip day has three pairs of entries for pictures with
a missing or wrong place or time (all but **Move to day…** are in the trip's
Species Viewer too). Each acts on the selection, or else on the
picture you clicked.

| Menu item | Does |
|---|---|
| **Copy GPS + place** / **Paste GPS + place** | Give a picture without GPS the position and place name of a neighbour (also `Ctrl+Shift+C` / `Ctrl+Shift+V`). |
| **Remove GPS + place…** | Undo a wrong paste or a wrong drop on the map: removes the position *and* the place name. Only a position placed by hand (pasted, dropped on the map, looked up from a place name) can be removed; GPS the camera recorded never is, so the item is greyed out for those pictures. Asks first, naming the place that goes. |
| **Copy date/time** / **Set date/time…** | Give a picture **without a capture date** one. WhatsApp downloads and pictures received from others usually have none, and such a picture is left out of the blog, out of every Album and out of the GPS fill-in from neighbouring pictures. Copy the time from a neighbour, then adjust the date, time and seconds separately. Several pictures get one second apart each, never a second another picture already has. |
| **Move to day…** | Move pictures that sit in the wrong day folder to another day of this trip. |

**A date you set is an estimate, and stays one.** It is marked as set by hand,
so **Set date/time…** stays available for that picture: when you later remember
better, set it again. A date the camera recorded can never be changed.

**When the new date is another day of the trip**, SpeciesViewer offers to move
the picture to that day's folder (the same move as **Move to day…**). The
picture's files travel together, including its `.xmp` and `.dop`. Nothing is
overwritten: if a file with the same name is already there, that picture stays
where it is. A published day refuses, in both directions. Afterwards this day
re-reads when you close the viewer, and the other day's **Read & Summarize**
shows as needed in the trip overview.

### The files of one picture

A picture is one card, also when it has several JPGs: an export from PhotoLab,
one from Make JPG, the camera's own. Right-click ▸ **Files of this picture…**
(key **j**) shows them all, in every viewer and in the Editor:

- each **JPG**, with its size, date and who made it, and which one is **used for
  the website**;
- the **RAW**, the whole frame, with a yellow box that shows the crop. When
  the JPGs have different crops, each crop has its own colour, and the JPG has a
  frame in the same colour. A JPG whose place in the RAW is not found has no frame;
- the names of the edit files (`.xmp`, `.dop`).

**Compare two JPGs** shows two side by side. A small JPG is not enlarged, so you
see how sharp it really is. With more than two, tick the two you
want first. In a trip you can delete one of them there too.

**In a trip** each extra JPG has **Delete this JPG…**. It says which files go, and
which JPG the website uses from then on. The JPG goes to the trash, and
**Trips ▸ Trash (deleted pictures)…** can put it back. Four things stay:

- the RAW and the edit files;
- the **last JPG** of a picture;
- without a RAW: the camera's own JPG, and the JPG in use, because your stars and
  colour may be inside it;
- everything in a **frozen** day.

If the JPG is in a blog of the trip, the question says so: write that blog again
afterwards.

**In the master and in an album** the window shows the files; you cannot delete
them there.

### In what order?

Any order. Some do one thorough pass at home; others pick the five best of the
day for a first blog on the road and come back to the rest later. The filters
work the same either way.

---

## The Editor

Double-click any card. One picture, as big as the window, with a filmstrip.

Its four tabs (it opens on **Sharpness**), the full-resolution view and the crop tool are documented in
detail in [Appendix D — Keys](appendix-d-keys.md); in summary:

| Feature | Notes |
|---|---|
| **Fit** tab | The embedded preview, fitted to the window |
| **Camera JPEG** tab | The JPEG the camera itself wrote inside the RAW — on the Nikons full size, and it appears instantly. `f` toggles Fit ⇄ this tab, and a double-click on the Fit image lands here. |
| **RAW 100%** tab | Decoded from the RAW at full sensor resolution — the embedded preview is only ~3200×2400. Lazily decoded, then cached. Click the tab to open it; its label shows the configured render scale. |
| **Sharpness** tab | The picture the way the AI… suggestion sees it. On the whole frame: the **sharpest tiles** the score looked at (cyan), the camera's **AF point** (yellow; read from OM System, Nikon, Canon and Sony RAW files; on a Nikon D7100, D7500 or D500 its place is estimated from the point's name; when the camera marked several points in focus — a Nikon D500, a Canon DSLR — the others are dashed) and the **spot** (orange) — the subject area, shown beside it at **100 %** of the picture's own size (the camera's JPEG: full size on the Nikons, 3200 px on the OM-1). The numbers: subject sharpness at 1600 px, and sharpness *on the spot* at the picture's own size — that second one is how the suggestion tells the frames of one pose apart. When the score looked at twigs instead of the bird, **click the bird**: the spot moves there, with its 100 % block and its number. Tick **Keep this spot while stepping** and go through a burst with `←`/`→`: every frame is shown and measured on the same spot. With the AI… dialog open the tab draws the suggestion around the picture as on the cards — a purple frame with a bin, or a green one; dashed when it is your choice — and **k** / **b** keep or bin the picture on screen, so you can go through a burst at 100 % and decide right there. The filmstrip shows the same frames. The numbers mean little on their own; compare them between frames. **With the AI models installed** (an optional download): the **animal** the AI found (green box; when it finds several, the sharpest of them — in a flock that is the bird you focused on, not a blurry one in front) — the spot then goes to the animal instead of the sharpest tiles; when the sharpest part of the whole picture is far sharper than the animal, the legend says **the sharpest part of the picture is elsewhere** (information only: a flock or a wide scene can say this and still be a keeper) — and three bars: **Sharp on the animal** (sharper on the animal than this % of the master pictures you kept from the same camera), **Size** (the animal's long side at the picture's own size; 2500 px = full), and **Species** (how sure the AI is), with its top 3 species in words — in your own names (Preferred names) when the species is in your species list, also when the AI uses an older scientific name for it; "not in your list" otherwise. The AI chooses among **eBird's bird list for the picture's country** (from its location; needs an eBird key, and the list is kept for offline use); when no bird fits well it may name another animal from everything it knows. Below 45 % it says **Not sure**. "No animal" often means the picture is out of focus. Nothing is written to the picture. |
| **✂ Crop** | Rough-cut a crop to hand to PhotoLab / Lightroom as a starting point. Its shape (the camera's own, free, 3:2, 16:9, your own …) and landscape or portrait are chosen in the CROP section that appears at the top of the right-hand panel. Also on master pictures, when the master may be changed on this computer. |
| **🖼 Make JPG** | A JPG beside the RAW from the camera's preview + the crop. On a **master** picture it is added to the master straight away and becomes the picture's website photo (change that under *Use this JPG on the website*); then you are asked to update the species page. It never replaces a file: when `<name>.jpg` exists, the new one is `<name>-JPG-2.jpg`. |
| **↻ Rescan** | Master pictures only. After an export from PhotoLab: adds the new JPG (and its `.dop`) to the master, shows it, and offers to update the species page. |
| Navigation | `←` / `→` / `Space` / mouse wheel |
| **Right-click** | On the image, the panel or a filmstrip picture: **the same menu as the grid you opened the Editor from**, acting on the selection (or on that one picture). See below. |

**AUTHOR & RIGHTS**, folded at the bottom of the right-hand panel: the
picture's author, copyright, usage terms and licence URL (see
[Author & rights](01-file.md#author-rights)). Change a field and it is written
to the picture's sidecar and JPG when you leave it. A grey value marked *(from
the camera)* is what the camera wrote into the RAW; type over it to set your
own. **Fill empty from my defaults** fills only the empty fields. In an Album
these are shown, not changed.

Two behaviours worth knowing because they are deliberate and initially
surprising:

- **The 1:1 point stays put as you move through a group.** A set of similar
  shots therefore compares at the same crop, and the sharpest one stands out.
- **While the RAW 100% tab is active, navigation steps over Blue and Purple
  pictures.** You flip only through the live candidates. The Fit tab and the
  grids keep normal navigation, so a reject is still reachable to re-judge.

### AI: name a part

*Shown when the AI models are installed (File ▸ Settings ▸ AI models).*

For a picture with more than one thing in it — a tree in a landscape, a bird in
a bush — **✦ AI: name a part** above the picture lets the AI name only the part
you choose:

1. Press **✦ AI: name a part** and draw a square around the part, as for a crop.
2. Press **Enter**. A small window shows your part and the names the AI gives it,
   with how sure it is, in up to three groups: the species list of the picture's
   country, the country's plants and fungi (when you chose them in *AI species
   lists*), and everything the AI knows. A picture without a known country gets
   only the last group.
3. **Click a name.** **Set species** then offers it as the AI's name for this
   picture, and an open **AI…** window uses it for the other pictures of the
   same animal.

Nothing is written: no crop, no species. The name reaches the picture only when
you press **Set species** (or **Accept** in the AI… window). A name with "not in
your species list yet" in its tooltip is looked up online (GBIF) and added when
you use it.

### Right-click: the grid's own menu

The Editor has no menu of its own. Right-click anywhere in it and you get the
**exact menu of the grid it was opened from** — the culling grid's, or the
Trip / Album Species Viewer's — with the same entries, the same rules about
what is locked, and the same target: the selection when you right-click inside
it, else that one picture (on the image: the picture on screen).

So a new action only has to be added to a grid to appear in the Editor too, and
the two can never disagree about what you may do to a picture.

What the action changes shows up in both windows: a new rating, species or
exposure repaints the Editor; a deleted picture — or one moved to another
species — leaves its filmstrip and the Editor lands on a neighbour. Selection
is shared: clearing it in either window clears it in both.

> **Sex / age / plumage** for the picture on screen stays where it was — the
> button in the panel's Species section. The menu only carries it where the
> grid's menu does (an album).

Opened from the Biota Browser or a map, which have no card menu, the Editor
keeps short menus of its own (location, headline / description, species,
rating, exposure, delete where allowed).

### Working with PhotoLab open

SpeciesViewer and PhotoLab can both be open while you cull. They share the
pictures' sidecar files, and each is careful not to overwrite the other's work.

| What you change in SpeciesViewer | When PhotoLab sees it |
|---|---|
| **Colour, rating** | The next time PhotoLab opens that folder: at startup, when you click the folder, or when you press **Open in PhotoLab**. |
| **Crop, exposure** | When you press **Open in PhotoLab** in the Editor. If PhotoLab is closed, they go straight to its sidecar. |

**Open in PhotoLab** is the small **PL** icon in the Editor's FILE section. As
long as a running PhotoLab does not have a crop or exposure of yours, that section
says so: *Click PL above: PhotoLab does not have the new crop yet.*

**On a Mac: PL, then ⌘F.** PhotoLab there does not notice a change by itself in a folder
it already shows, also when it loads sidecars automatically. This always works:

1. Crop in the Editor and click **PL**. PhotoLab comes to the front with your picture
   selected.
2. Does it still show the old crop? Press **⌘F** (*File ▸ Sidecars ▸ Import*), before you
   edit the picture in PhotoLab.

⌘F is not PhotoLab's own key; you give it once, in System Settings ▸ Keyboard ▸ Keyboard
Shortcuts ▸ App Shortcuts, with the menu title `File->Sidecars->Import`. When PhotoLab
comes from another folder it reads the crop at once, and step 2 is not needed. A picture
without a `.dop` needs its sidecar saved in PhotoLab first (*File ▸ Sidecars ▸ Export*);
the line in the Editor says so.

On Windows, **Open in PhotoLab** first brings PhotoLab to the folder, so it reads your
colours and ratings, and a few seconds later hands over the crops and exposure.
You see SpeciesViewer refresh, and a moment later PhotoLab. The pause is
`[Global] photolab_handover_delay_s` (default 5 s). On a Mac there is no pause: the
crops and exposure go first, because PhotoLab reads them when it enters the folder.

PhotoLab makes a picture's recipe (its `.dop`) only when it processes that
thumbnail, so on a freshly read day a cropped picture may have none yet. Such a
crop waits: SpeciesViewer keeps an eye on it for 90 seconds and hands it over
the moment PhotoLab has made the recipe. The log sums it up per picture, with
the species:

```
PhotoLab handover 2026-09-07: 1 handed over, 1 waiting for PhotoLab
   ✓ 2026 Brazilie - N9074161  orange-backed troupial — crop
   … 2026 Brazilie - N9075264  crane hawk — crop: PhotoLab has no recipe for it yet
   ✓ 2026 Brazilie - N9075264  crane hawk — crop (PhotoLab made its recipe after 14 s)
```

A picture still waiting after 90 seconds is named with ✗: in PhotoLab, select it
and *Write sidecars*, then press **Open in PhotoLab** again.

> **Best: let PhotoLab make all recipes at once.** After reading a day, open it
> in PhotoLab, select all (Ctrl-A) and *Write sidecars*. Every picture then has
> its recipe and no crop ever has to wait. SpeciesViewer cannot do this step: a
> recipe must come from PhotoLab itself.

**PhotoLab saves about once a minute.** What you change in PhotoLab 10 reaches its
files, and so SpeciesViewer, only then. Wait a minute before *Refresh*, *Sync
Sidecars* or *Read & Summarize*, or use *Write sidecars* in PhotoLab to save at once.

**A crop you change in PhotoLab stays.** When you crop a picture again in PhotoLab,
SpeciesViewer shows that crop and never puts its own older one back. Only a crop you
made in SpeciesViewer while PhotoLab was running is handed over, and not when you
have since cropped the picture in PhotoLab as well: then PhotoLab's counts.

**JPG out of date.** The JPG beside a picture was made with another crop than the
picture has now. The Editor shows the crop of now; the website still uses the JPG.
Make it again with **Make JPG**, or export it again from PhotoLab. With more than
one JPG beside a picture, PhotoLab's `_DxO.jpg` goes before ours.

> **Why crops wait.** Handing a crop to a running PhotoLab wakes it, and it then
> writes its own copy of the colours back. If it has not yet seen a colour you just
> set, that colour is replaced by its old one. Holding the crop until PhotoLab has
> read the folder avoids this.

### Crops made in Canon's or Sony's program

Canon's **Digital Photo Professional** and Sony's **Edit** (Imaging Edge Desktop)
keep a crop inside the RAW file: save the picture there after cropping. SpeciesViewer
takes such a crop over when it copies the pictures from a folder, including a horizon
you straightened in Canon's program. The picture then shows as you cropped it, and
PhotoLab and Lightroom find the crop too. The RAW itself is never changed.

For pictures you copied earlier, select them in the Image Viewer and choose
**Get crop from the RAW file…** in the right-click menu. A picture that has a crop
already keeps it, unless you tick the box to replace it.

Not taken over yet: crops made in the old DPP 3, a Canon picture you rotated by hand,
a horizon straightened in Sony's Edit, and on Windows the Sony A7 V.

**A colour that disappears outside SpeciesViewer is kept.** If a colour is
removed from a sidecar by another program, the trip viewer keeps it and notes it
in the log. A Day has no store of its own, so the colour does go, but the log
says which picture lost which colour. The price: a colour you remove on purpose in
PhotoLab or Lightroom does not reach a trip; remove it in SpeciesViewer instead.
`tools/svr_label_audit.py` lists any picture whose colour differs between the
trip and its sidecar.

*Background and the tests behind this: `docs/plans/photolab_sidecar_fight.md`.*

---

## The map

The map shows **where** the pictures were taken. Lightroom and PhotoLab show a
map too, but not the things that matter on a trip: the route you took, the
pictures that ended up without GPS, and a quick way to give them a position.
When every picture has GPS it is simply a viewer; when some have none, it is
where you place them.

### Opening it

| From | Shows |
|---|---|
| *Browser ▸ Trip Map…* · **🗺 Map whole trip** on the Trip panel | Every picture of the active trip, with the travel path |
| *Browser ▸ Album Map…* · **🗺 Map whole trip** on the Album panel | Every picture of the active album. Right-click a day on the Album panel ▸ **🗺 Map this day** for one day. |
| **🗺 Map** in the culling grid | The pictures the grid shows now, all species |
| **Map…** in a Species Viewer | The pictures of this species now shown |
| *Browser ▸ Species Map…* | One to four species of the master, each in its own colour |

The map is a window of its own. Keep the grid and the Editor open beside it:
on a map opened from a grid, a picture you place gets its 📍 in that grid
straight away.

### Reading it

- **Bubbles.** Pictures taken at the same spot share one bubble, with the number
  of pictures in it. Zoomed out, nearby spots merge; zoom in (mouse wheel) to
  split them. Double-click a bubble that covers several spots to zoom in on it.
- **Click a bubble** to see its pictures in the strip below the map; click one
  there to open it in the Editor.
- **Right-click a bubble ▸ Hide** takes its pictures off the map (a picture with
  a wrong position that is in the way). **Show all** brings them back. Hiding
  changes nothing in the files.
- **Travel path.** A line through the pictures in time order, coloured by day
  from light (first day) to dark (last day). Hover a leg for its date. On by
  default on a whole-trip map.
- **All / Species.** Every picture, or only those that carry a species (without
  the landscapes and context shots).
- **Basemap.** *Terrain* (relief; the Species Map starts with it) or *Standard*
  (OpenStreetMap; the trip and album maps start with it). **Google Maps** opens the same view in your browser, where
  place names can be read and copied. **Fit** zooms to all pictures.
- In a Trip Species Viewer the trip's own pictures are **pink**, the master's
  pictures of the same species teal.

### Moving pictures

Drag a bubble to a new spot: a pin appears there, and **Place here** (or
`Enter`) moves all pictures of that bubble; **Cancel** (or `Esc`) leaves them.
When the bubble covers several spots you are warned first, so zoom in if you
meant one.

On a trip map any bubble can be moved. On an Album map and in the master, only
a position **placed by hand** can be moved; GPS the camera recorded never is.
A position placed by hand can also be removed again: right-click the picture in
a grid ▸ **Remove GPS + place…**.

### Placing pictures without GPS on the map

A map opened from a trip, an Album or the Master Species Viewer shows a strip
of the pictures **without GPS** above the map, in the order they were taken.
What you can do depends on what the picture still knows:

| The picture has… | Then |
|---|---|
| **A capture time**, with pictures with GPS shortly before and after | **Suggest a position** (`p`) puts it between them. The pin's colour says how sure the guess is: green confident, amber approximate, red a rough guess. |
| **A place written on it** (typed in, or from an old trip) | **Find a place by name…** (`n`) starts with that text, so often one click finds it. Several pictures with the same text: **Select same place** (`s`), then place them all at once. |
| **Nothing** | Drag it onto the map yourself. **Zoom map to around this time** in its right-click menu shows where you were just before and after, if it has a capture time. |

The actions, in the right-click menu of a picture in the strip, or as a key:

| Action | Key | Does |
|---|---|---|
| **Suggest a position** | `p` | Guesses the spot from the pictures with GPS taken just before and after. |
| **Find a place by name…** | `n` | Looks a place up on OpenStreetMap. It starts with the place already written on the picture, if any. |
| **Select this outing** | `o` | Selects the whole outing the picture belongs to (see below). |
| **Select same place** | `s` | Selects every picture in the strip with the same place written on it (case and spacing don't matter). Offered when there are at least two. |
| Peek | `z` | Shows the pictures large, read-only, to remind you where they were taken. |
| Select a range | `[` … `]` | Click the first picture, press `[`, click the last, press `]`. |
| Select several | `Ctrl+click`, `Shift+click` | The usual Windows clicks. |

Each of these acts on all selected pictures. Nothing is written yet: a pin
appears that you can still drag to the exact spot. Then **Place here** (or
`Enter`) writes the position, and **Cancel** (or `Esc`) drops it.

**An outing** is a run of pictures taken in one go: each picture was taken at
most **30 minutes** after the one before it. A longer gap starts a new outing.
An afternoon on one beach is usually one outing; a drive to the next spot
usually starts a new one. A picture without a capture time is an outing of its
own. Placing a whole outing with one pin is right for old pictures, where the
spot only needs to be roughly correct. When the outing caught pictures from two
places (a short drive), click the extra ones out of the selection before you
place.

A position placed by hand can be dragged again later, or removed. GPS the
camera recorded never moves. In the Master Species Viewer the map only shows
the pictures of that species; to place several species at once, open the map
of an Album that covers those days.

In the grid, right-click ▸ **Get GPS from location** does the same lookup as
**Find a place by name…** for a whole selection at once, without the map: each
picture gets the coordinate of the place written on it (to about 30 m), marked
as placed by hand.

Before writing, `z` shows the selected strip pictures large, read-only, as a
reminder of where they were taken.

---

## The master card context menu

Right-click a card backed by the master — in the Species Viewer, the album day
viewer, or the Biota Browser's species page — for the master operations. This is
one shared implementation, so the same menu appears wherever it applies.

| Action | Does |
|---|---|
| **Move to another species…** | Reassign this picture to another species — all its files move, its JPGs too, and it keeps its sex / age / plumage words. The species may be one with no pictures in the master yet: it is added from your species list. **Master ▸ Undo Last Species Move** puts it back. |
| **Sex / age / plumage…** | Set the picture's qualifiers |
| **Add new files (scan folder)…** | Pick up renders that appeared beside the picture |
| **Choose the website picture** | Pin which file represents the species, or let the code choose (biggest wins) |
| **Delete picture (move to trash)** | |

Two guards you will meet:

- *"Has a JPG — remove it with blue delete"* — this menu does not delete a
  picture with a JPG; Blue delete with the JPG box ticked does.
- *"Master is read-only — enable in Repository Settings"* — this machine is not
  permitted to write the master.

---

## Name-language profiles

Both the Biota Browser and the Species Viewers have a **Names** selector. It sets
which name reads out under each picture, as a **fallback chain** rather than a
single choice — so a profile like *EN/Sci* shows the English name where there is
one and the scientific name otherwise, and never falls back to your own language.

The selector is a **per-session override**. The lasting default is in
*File ▸ Settings ▸ Global*, under *Species names and text translation*.

---

> Not described yet: the **sex / age / plumage** qualifiers (backlog 1.20).
