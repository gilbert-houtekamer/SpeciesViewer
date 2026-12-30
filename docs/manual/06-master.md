# 6. Master

The master **as a collection**: the shared name list, adding pictures directly,
the viewers, and keeping it healthy.

The trip-to-master merge is not here — it lives in [To Master](05-to-master.md).
Browsing by taxonomy and the Species Map are not here either — they live in
[Browser](02-browser.md).
What remains is what you do *with* and *to* the collection itself.

| Item | Needs |
|---|---|
| Masters ▸ … | Nothing |
| Edit Species List | A master |
| Other Species Names… | A master |
| Add Pictures to Master… | A master |
| Species Viewer | A master |
| Species Without a Website Picture… | A master |
| Split a Species… | A master |
| Undo Last Species Move… | A move to undo |
| Geotag from Tracklog (GPX/GPS log)… | A master |
| Add Missing Location Names… | A master |
| Manage Trip & Album Publication… | A master |
| Clean Up the Master… | A master |
| Master Trash… | Deleted master pictures |
| Get Wikipedia Texts… | A master, and internet |
| Rebuild Websites… | A master |
| Check the Master… | A master |

---

## Masters

*Needs: nothing.*

One computer can hold several masters — for example one for birds and one for
plants, or one to try things in. Each has its own settings, its own trips and
albums and its own database cache, so working in one never touches another.
Exactly one master is your **main master**; any other one shows its name in the
window title, and — the first time you open it — an orange strip under the
menu bar.

| Item | What it does |
|---|---|
| *the list of masters* | The open one is ticked. Click another to switch: SpeciesViewer saves, closes and starts again with it. |
| New Master… | A name, and how it starts: with **SpeciesViewer's default settings**, or with **this computer's settings** copied from the main master (PhotoLab, window sizes; no data folders, no website). Ticked by default: **also create a new, empty collection** in an empty folder, so the new master is ready in one go. The folder follows the name — `C:\SpeciesViewer\<name>\nature` (`~/SpeciesViewer/<name>/nature` on the Mac) — and the master then gets its **own** `trips`, `albums` and `CurrentPictures` folders beside it, so masters never share each other's trips. With the collection you choose its **language** besides English, once ([Languages](00-concepts.md#languages)). Without a collection, the Setup Checklist opens to guide you; its suggestions also stay inside the master's own folder. |
| Make "…" the Main Master… | Shown when the open master is not the main one. Moves the "main" flag; nothing is moved or deleted. |
| Rename Master… | The name only; nothing on disk moves. |
| Remove Master… | Not for the main or the open master. You choose with the buttons: **Remove settings only** zips its settings, remembered state and local website to the trash and leaves its data on disk; **Remove with SpeciesViewer's files — <size>** (for a test master) also deletes what SpeciesViewer made for it — its collection and the trips and albums that belong to it: lists, blog texts, web pages and the pictures it copied into them — permanently and without a backup, listed with their sizes and picture counts first and confirmed once more. Your pictures folder, with the ratings, species names and landscape codes stored with the pictures, is never touched. But a master's collection is the backup of what you added to it: if you cleared those pictures from your pictures folder afterwards, the collection holds the only copies — the confirmation says so when it holds pictures. Cancel is the default. Never deleted: its pictures, trips or albums of another master in the same folders, and any folder another master still uses. |
| Restore Master… | Greyed until a master has been removed. Brings it back from the trash under its old name (or "… (restored)" when that name is taken), never as the main master. The zip is deleted once the master is back. |
| Export Master… | Greyed while this master has no collection. Prepares the master to be opened on **another computer**: it writes a small description file (`speciesviewer-master.ini`) into the master's folder, saying where its trips, albums and pictures are, relative to that folder, plus its website folder and names profile. Nothing is copied: take the whole folder tree along — the drive it is on, or a copy. A folder on another drive than the master is named as not travelling; fill it in by hand there. Passwords and API keys never travel. |
| Open Master from Folder… | Adds a master that came from another computer. Choose its folder (or the folder just above it): the window shows what it found, and the master is added under a name you choose, with this computer's paths. Nothing in the folder is changed. Publishing starts as **this computer** (a local website), never the real website; run **Master ▸ Rebuild Websites…** after the restart to make that website. Works without Export too, when trips, albums and CurrentPictures sit beside the master's folder. |
| Create Master Collection… | Greyed while this master already has a collection. Choose an **empty** folder: it becomes a new, empty collection with the starter species list, and this master's database. No website needed. |
| Repository Settings… | Where the open master's data lives, one tab each: the master, the pictures folder (with the GPS-log folder), the trips folder, the albums folder. The single most consequential settings dialog — most "nothing is enabled" states trace back to a path here being empty. |

### Repository Settings…

Where the open master's data lives on **this** computer, one tab each. Change a
folder with its **Browse** button; **Save** keeps the changes, **Cancel** drops
them.

| Tab | Holds |
|---|---|
| **Master** | The master's folder (**Database**) and where its website goes (**Web root**). **Master Read-Only** stops this computer from changing master pictures — on by default, and right for a computer that does not hold the complete master. On a computer with a Small Master it is locked on. |
| **Pictures** | The folder with your own pictures (**CurrentPictures**), on this computer, and the folder with your GPS logs (one per day: `<year>/<yyyymmdd>.log` or `.gpx`). Without GPS-log folder, Read Card does not geotag by itself; Geotag from Tracklog still works. |
| **Trip** | The active trip's folder and website, and the folder that holds all trips. |
| **Album** | The active album's folder and website, and the folder that holds all albums. |

Most "everything is grey" moments trace back to an empty field here — the
[Setup Checklist](01-file.md#start-here-the-setup-checklist) opens this window
at the right tab.

---

## Edit Species List

*Needs: a master.*

The species name list: scientific name, English name, and the name in your
master's own language. You can edit the last two. The same one list as
[Trips ▸ Edit Species List](04-trips.md) — see there for why there is only one,
and what happens to the active trip's copy when you save.

The list also keeps **local names**: the name a guide used ("koereiger" for a
cattle egret). They are not shown in this editor, but in **Other Species
Names…** (below). You add one when you name a picture and SpeciesViewer does not
know the name — choose **Local name…** and pick the species it means. From then
on that name finds the species everywhere.

Each master has its own list. A new master starts with SpeciesViewer's starter
list (birds and mammals in the order of the world lists, with their names in
English and the master's own language), and learns every new species you name from then on.

## Other Species Names…

*Needs: a master.*

Every other name that leads to a species, one row per name: the name, its
language, the species it means with that species' names, what
kind of name it is, and where it came from. Two kinds live here:

- **Your local names** — added with *Local name…* while naming a picture, or
  with **Add a name…** in this window.
- **Names the taxonomy update left behind** — old scientific names, older
  common names, subspecies that became a species. Untick *Only names you added* to
  see them.

These names only help you **find** a species when you type one; they never
appear on a website.

The **filter** looks in every column, so typing *wilde eend* shows every name
that leads to the mallard. To remove a wrong name: right-click it ▸ **Remove…**
(or the Delete key). *Add to selection* in the same menu removes several at once.

A removed name **stays in the list, greyed, with the date**. The names table
travels with every trip and to the laptop, and is merged back each time; a name
that was simply deleted would come back with the next merge. Marked as removed,
the removal travels too. Adding the same name again brings it back.

---

## Add Pictures to Master…

*Needs: a master.*

Ingest **any folder, or a dragged pool of files**, straight into the master —
no trip involved. The folder is treated as an ephemeral micro-trip: scanned,
identified, ingested, copied.

The dialog is **non-modal**. It stays open while you edit in the Trip tab, so the
loop of *scan → fix identifications → re-scan → commit* is workable rather than
a series of separate sessions.

> **This item is more capable than its name.** It is the shortcut route into the
> collection, bypassing the trip repository entirely, and the same copy rules
> apply as a full merge. Combined with the master's own website build, it is
> enough on its own to grow a complete species website — no trip ever needs to
> exist.
>
> It is also the **rescue tool**: identified local pictures that a trip's delete
> step refuses to remove (because the master does not hold them) get in this way.

Uses for it, roughly in order of how often they come up:

- A "working day" that never justified a trip
- Leftovers from a moved or abandoned trip
- Old flat folders of mixed dates — the recommended route for these, rather than
  the card reader
- Rescuing anything the master is missing

---

## Species Viewer

*Needs: a master.*

The master's editable species view — every species in the collection with its
pictures, where ratings, colour labels and species assignments can be changed
with write-back to the files.

First choose a species with the selector at the top left. Then you can cull,
correct mistakes, and more. What only the master view does:

- **Move to another species…** (card menu) — for a wrong identification. All
  files of the picture move, JPGs included, and the species pages follow. Works
  on a whole selection, and the target may be a species the master never had.
  [Undo Last Species Move…](#undo-last-species-move) puts it back.
- **Uncertain only** — shows only the species with a picture marked *probable*
  or *possible*, or named only to a group ("*Oplurus* sp."), to settle them one
  by one.
- **Map…** — place master pictures that have no GPS, on the map.
- **Crop, Make JPG and Rescan** in the Editor, on a master this computer may
  write to. Make JPG adds the new JPG to the master as the website picture and
  offers to update the species page; Rescan picks up a JPG you exported from
  PhotoLab.
- **Blue / Purple delete** — moves the pictures to the master's trash. Pictures
  that have a JPG are left alone unless you tick *Also move the N pictures with
  a JPG*. The page of each species involved is rebuilt right after.

It is the same viewer as the [Trip Species Viewer](04-trips.md) and the
[Album Species Viewer](07-albums.md), pointed at a different scope. What you
learn in one applies to all three.

Its scopes, filters and the master card context menu are in
[10. The viewers](10-viewers.md#the-species-viewers); its keys are in
[Appendix D — Keys](appendix-d-keys.md).

## Species Map

Now in the **Browser** menu: *Browser ▸ Species Map…*. What it does, including
placing pictures without GPS, is in
[10. The viewers ▸ The map](10-viewers.md#the-map).

This is the screen that makes missing GPS visible. Pictures whose *picture row*
carries no coordinate do not appear on it, even if the RAW file itself has one.
[Check the Master ▸ GPS in the Files, Not in the List](#check-the-master) fixes
that. When there is a GPS log for the day,
[Geotag from Tracklog](#geotag-from-tracklog-gpxgps-log) gives the real
position, better than any guess.

## Species Without a Website Picture…

*Needs: a master.*

A report of species the master knows about but cannot show on the website,
classified by *why*:

- **stale** — the picture it points at is no longer where the record says
- **raw only** — the species has pictures, but none of them is a JPG the website
  can display
- **orphan** — the record has no usable file at all

This is a report with a viewer attached, so you can look at what it found. It is
the practical answer to "why is this species page empty?"

## Split a Species…

*Needs: a master. Changes nothing on a computer where the master is read-only.*

When the world lists split one species into two or more — mostly by place — this
moves your pictures to the new species, in six steps listed on the left. **Next
step ▸** walks through them; every step looks first and asks before it changes
anything.

| Step | Does |
|---|---|
| **1 What is there now** | Choose the species you split, and the species it becomes (they must be in your species list — add them there first). **Look** shows where its pictures are: the master, albums and trips. |
| **2 Where each picture goes** | Per country, the species its pictures go to. **Stays** keeps them as the old species (the old name often remains a species of its own). **Per picture** lists that country's pictures, to decide one by one; pictures without a country start that way. |
| **3 Move** | **Move the pictures…** moves every file of each picture (RAW, sidecars, JPGs) to the new species' folder. The master's lists and counts follow, and the keyword in the sidecar and JPGs becomes the new name, keeping its sex and age words. Nothing is deleted or overwritten. **Stop** finishes the picture in hand. |
| **4 Other names** | Other names that meant the old species (local names, see *Other Species Names…*). A name whose pictures all went to one species can point there; a name that now means more than one species is better removed. |
| **5 Websites** | **Update the websites for this split…** rebuilds only the pages the split touched. *Rebuild all websites…* is not needed for a split. |
| **6 Check again** | Step 1's check once more, until it says nothing is left to do. |

All moves of one split are **one action**: *Undo Last Species Move…* (below) puts
every picture back.

## Undo Last Species Move…

*Needs: a species move to undo; grey otherwise.*

Puts the pictures you last moved to another species back where they were — files,
counts and pages — including a species the move emptied or created. Repeat it to
undo earlier moves, newest first.

## Geotag from Tracklog (GPX/GPS log)…

Brings in **outside** information: it matches master pictures to an external
**GPX or OM-1 GPS log** by time. Not a repair — the camera simply did not know.

It is the only way to cover:

- a day the camera's own GPS was never switched on, and
- **altitude**, which the camera never records at all.

Review-first: nothing is written until you confirm. When pictures got a
position, *Add Missing Location Names* opens next and starts looking up their
place names straight away — still review-first. Without internet it says so, and
you run it later from the Master menu.


## Add Missing Location Names…

Looks up the place for master pictures that have GPS but **no location, city or
country** — the ones that show as bare coordinates on the species map.

Review-first: nothing is written until you confirm the table. It only touches
pictures that have no place name at all.

> **It never overwrites a hand-entered location.** There is one truth for a
> picture's place, and a name you typed wins over a name a geocoder guessed.


## Manage Trip & Album Publication…

The site index seen whole: **everything currently listed** on the website's trip
index, whether or not you can still open the thing behind it.

Use it to remove a listing whose trip or album no longer exists locally — the
case the per-trip and per-album publication dialogs cannot help with, because
they act on something you must first be able to select.

The live index is always the base for any write, so listings published from
another machine are not silently dropped.

## Clean Up the Master…

*Needs: a master. The buttons are grey on a computer where the master may not be changed.*

The AI… suggestion of the master Species Viewer, for every species at once. Each
command asks first, then shows one line per species as it goes; *Stop* ends it
after the picture in hand, and what is done stays done. Every run writes a report
(one row per species) to the reports folder in SpeciesViewer's app data; the
window shows where.

- **Mark the bins Purple…** — in each species, the pictures the suggestion would
  bin become Purple: only pictures without stars above the day's usual, Green or
  without a colour, and without a JPG. It uses the suggestion's own settings per
  species (more pictures kept per day for a species you met on few days). Nothing
  is deleted; look at any species later, in its viewer, when it suits you.
- **Delete Purple…** — every Purple picture *without* a JPG goes to the master
  trash; Purple pictures with a JPG stay. This includes pictures you made Purple
  yourself.
- **Undo the marking…** — puts back the colours of the last marking, only on
  pictures that are still Purple.

Close the species viewers first: they show the colours from when they were
opened. Master Trash… makes a delete final.

## Master Trash…

*Needs: deleted master pictures; grey otherwise.*

A delete in the master only moves the pictures to the master's trash. This window
shows them, newest first, with a picture of each — the mirror of
*Trips ▸ Trash (deleted pictures)*:

- **Restore selected** puts the ticked pictures back, with their counts and their
  place on the species page.
- **Empty trash…** makes every delete final. It says what will go in plain
  numbers — "Permanently delete 1,256 pictures of 11 species?", with the file
  count, size and delete dates — and Cancel is the default.

*Settings ▸ Database* opens the same window.

## Get Wikipedia Texts…

*Needs: a master, and internet.*

Looks up every species of your master on English Wikipedia and keeps, for each:
the opening paragraph of its article, a link to it, a small range map, its
conservation status (IUCN) and its number on Observation.org. Each species page of
the website then shows this under the names, with a credit to Wikipedia. A
species without an article gets no such part.

It is kept in the master (`metadata/wikipedia`), so it travels with a Small
Master, and a website is built without internet. **Start** begins; the window
says how many species are already done. It goes gently, one question a second:
the first time takes about an hour and a quarter per 2,500 species, later only
new species are looked up. Tick **Also look up again what was looked up more than
a year ago** to refresh old texts. After a stop, the next Start continues where it
stopped.

## Rebuild Websites…

*Needs: a master.*

Re-renders and re-uploads the **master site** and/or **every album's site**, so a
fix to a page template or the rendering code reaches all of them. You choose:
**the master site** (every species page — it can take an hour), and **the
albums**, with their species pages (uploads pictures; slow the first time, then
only what changed) and/or their blogs (text only).

**Show what would be rebuilt** lists them first; **Rebuild…** does it, after a
confirmation. Which album is active does not change, and an album that fails is
reported while the sweep carries on. HTML and pictures only — no master data is
changed.

With the albums ticked, it first sends the **trip list** again (as it is: no trip
is added or removed), and after each album its picture and banner. A blog day
whose pictures the website does not have gets them sent too; the other days stay
text only. That is what makes a website that starts **empty** complete — this
computer's local website after **Open Master from Folder**. **Open the Website**
shows the master's front page in your browser.

Reach for it after a SpeciesViewer update that changed how pages look. A single
album is rebuilt with [Albums ▸ Build Album Website](07-albums.md).

---

## Check the Master…

*Needs: a master.*

The **repairs**, in one window. You only need one when something drifted — every
one of them is a question for SpeciesViewer: which write let this happen, and can
it be stopped at the source?

The window runs every check as a **report** when it opens — nothing is changed —
and shows one line per check: ✅ nothing to repair, ⚠ what it found, or why it
could not check. Each line has its fix: the tool below, which shows what it would
do and asks first. After a fix, every line checks itself again, because one fix
can change another line.

**Hand-Placed GPS Not in the List** is the exception: it reads sidecars and takes
a minute or two, and rarely finds anything, so it waits until you press its
**Check now**.

| Check | What it looks at | Fix |
|---|---|---|
| **Lists vs. Files on Disk** | Rows whose file is gone, has moved, or sits under another species | *Review…* and *Apply…* (Refresh Master Database) — Apply is the only destructive fix |
| **Species Counters** | The species list's picture counts against the pictures really there | *Recount…*; *Full report…* lists every difference |
| **GPS in the Files, Not in the List** | A camera position that never reached the picture itself | *Fill…* — additive only |
| **Hand-Placed GPS Not in the List** | A place name or movable flag in a picture's sidecar, but not in the list | *Check now*, then *Copy…* — copies only what the sidecars hold |
| **Orphan Sidecars** | `.xmp`/`.dop` files left after their picture was deleted | *Move to trash…* |
| **Lists vs. Read-Copy** | The master's lists against SpeciesViewer's fast read-copy, and against themselves | *Details…* |

At the bottom: **Restore the Master's Lists from a Backup…** — see below.
*Settings ▸ Database* opens the same window.

The quick checks (all but the on-request one) also run at every start, silently
unless something drifted: *File ▸ Settings ▸ Global ▸ Validate the master's lists
at start*.

### Lists vs. Files on Disk — Review…

Compares the master's admin CSVs against the pictures actually on disk, and
reports what a refresh would change:

- **REMOVE** *n* dead file rows — the file is nowhere
- **REPOINT** *n* stale paths — the file has moved
- **RECLASSIFY** *n* pictures — the folder disagrees with the admin
- **ADD** *n* files not in the admin — reported, but **never applied** (they are
  mostly DxO renders and junk)

Diff reports are written to a timestamped folder under `admin/status/`, kept so
runs can be compared over time.

It then offers a slower second pass: the full **suggested** `data_files.csv` and
`data_pictures.csv` for a row-by-row comparison in Excel, plus a per-picture
`display_status.csv` — the black-image scan, which tells you how many pictures
currently show nothing.

**The master is never touched by Review.**

### Lists vs. Files on Disk — Apply…

Applies what Review described: removes dead rows, repoints stale paths,
reclassifies pictures to their folder's species, and drops phantom pictures whose
files are all gone.

Both CSVs are backed up first to `admin/status/backup/`. You get the counts and
an explicit confirmation before anything is written.

When it dropped or re-filed pictures, it then recounts the species counters by
itself (species.csv is backed up first) and says which species changed — so they
do not show up as the next warning. The master's read-copy rebuilds itself.

> More detail, including when the admin drifts in the first place, is in
> [the Refresh how-to](howto_refresh_master_database.md).

### Species Counters — Recount…

Makes the species list's picture counts say what the pictures say. The counts
are added up at each merge and not recounted, so deletes and moves can leave
them too high. This recounts every species from the pictures actually there —
pictures, pictures with a JPG — redoes a species' best picture only when that
picture is gone, and adds up the groups. It shows what would change and asks
first; the species list is backed up before it is written.

The **Full report…** beside it lists ghosts (species whose pictures have
vanished, with their last-known file names), count drift and best pictures that
no longer exist. It never changes anything.

### GPS in the Files, Not in the List — Fill…

Copies a coordinate that a picture's **camera files** carry up into the
**picture row** itself.

This matters because everything that displays a location — the species
distribution map, an album's No-GPS counts — reads the picture row, not the file.
The merge does not always propagate the camera's fix upward, so a picture can
read as having no GPS while its RAW holds a perfectly good one.

**Additive only.** It never changes or removes an existing coordinate. If every
picture already carries its own, it says so and does nothing.

### Hand-Placed GPS Not in the List — Copy…

A picture you placed by hand on the map has its coordinate, its place name and
a *placed by hand* flag in its sidecar. Older versions of SpeciesViewer copied
only the coordinate into the master's list, so such a picture showed raw
coordinates on its card, and the map would not let you move it. This copies the
name and the flag from the sidecar into the list, for the whole master. It
invents nothing, and a position the camera recorded is left alone. You only
need it for pictures placed before July 2026; new placements are copied in full.

The check reads the sidecars of the pictures that could need it — every picture
with a position but no place name at all (no place, town, region or country),
and every hand-placed one without the flag. It takes a minute or two on a large
master.
A position the camera recorded never gets the flag, so those are not counted
(the old Albums item counted them: "8,599 missing the flag"). *Copy…* uses
that read (if it is less than 15 minutes old), says how many names and flags
**will** change, and asks first.

### Orphan Sidecars — Move to trash…

Finds `.xmp` / `.dop` sidecars whose image is gone and moves them to a
recoverable trash folder. It shows the count and extension breakdown, and asks
before moving anything.

Their rows are still in the master's list, so straight after the move it opens
**Lists vs. Files on Disk — Apply**, which shows what it would remove and asks
first. After any fix, Check the Master checks every line again.

### Lists vs. Read-Copy — Repair…, Details…

**Repair…** is for pictures whose JPG is gone from the master, for example because it
was moved out of its folder. It shows which pictures, and the JPG each one gets
instead: the best it still has. Without another JPG the picture shows from its RAW.
Only the lists change; no picture is deleted. A JPG that turns out to be still in the
master's folders is left alone and named. *Lists vs. Files on Disk ▸ Apply…* now does
this by itself for the rows it removes.


SpeciesViewer keeps a fast read-copy of the master's lists on this computer. This
check compares the two — row counts, pictures naming a JPG that has no file row,
orphan file rows, and pictures that would publish as a broken image — and
*Details…* lists what it found. The read-copy rebuilds itself when the lists
change; *File ▸ Settings ▸ Manage Caches ▸ Master read-copy ▸ Rebuild* forces it.

### Restore the Master's Lists from a Backup…

Once a day, at start, the master takes a compressed copy of its three lists —
pictures, files, species — and keeps the last 14. This puts one back: pick the
day, confirm, and the read-copy is rebuilt. The lists you replace are kept first
(`backup/pre-restore-*`), so a restore can be undone. Anything added to the
master since that day is lost, and the window says so before it starts. Restart
SpeciesViewer afterwards — it keeps the master in memory.

The same daily copy also holds five small files that exist nowhere else: the
list of your trips and albums, the blog settings, which days went to the master,
the translations you checked, and the other species names. They are in the
backup's `extra` folder. A restore does **not** put these back — an old trip
list would forget the trips made since. If you ever need one, unzip it from
`metadata/active/backup/<day>/extra/` by hand.
