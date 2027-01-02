# 1. File

## Start here: the Setup Checklist

To begin, you only need **Help ▸ Setup Checklist…**. It opens by itself
whenever something essential is missing, so also the first time you start
SpeciesViewer. Fill it in, and you can start working.

The checklist has one row for each thing SpeciesViewer needs, with a mark that
shows whether it is set. Each row has a button that opens the place to set it.
The words in it — master, trips, albums, website — are explained in
[Concepts](00-concepts.md).

- **Needed to start:** the master collection, where the website goes, and
  exiftool. *On this computer* is a fine choice for the website: nothing is
  uploaded, and you can change it later.
- **Needed for their own menus:** the folders for pictures, trips and albums.
  For an empty row, **Use suggested** makes the folder and uses it in one
  click.
- **Optional:** DxO PhotoLab, the AI models, and the decode quality, which
  works on its defaults.

**Fill in every row anyway, in one sitting.** For the folders, *Use suggested*
is one click each, and a menu whose folder is missing stays grey — later you
would wonder why.

The checklist also answers *"why is this menu grey?"*, so it is worth opening
again later. Every row is described in
[Help ▸ Setup Checklist](09-help.md#setup-checklist).

---

## The main window

The window has three parts:

- **The mode strip** (left) — four pills: **Unfiled · Day · Trip · Album**. Left
  to right, this is the order pictures actually travel. The strip is the master
  control: whichever mode is selected, the rest of the window follows.
- **The left column** — the list for that mode: unfiled days, registered days,
  the trips you have, or your albums. Clicking an entry makes it the *active*
  one, and a great many menu items are enabled or greyed out purely on the
  strength of what is active here.
- **The panel** (right) — a table of the active thing's contents, one row per
  day: the Unfiled, [Days](03-days.md#the-days-panel),
  [Trip](04-trips.md#the-trip-panel) or [Album](07-albums.md#the-album-panel)
  panel. This is where most day-by-day work actually happens: double-click a cell
  to act on that day, right-click for more, or double-click a column header to
  run it for every day.

> **The rule:** the left column leads. The panel always shows the scope the mode
> strip is on.

Two habits that pay off immediately:

- **Right-click everything.** Rows in the panel and entries in the left column
  carry context menus with actions that have no menu-bar equivalent.
- **Watch the bubbles** in the pipeline columns — they tell you which steps a day
  has been through, and hovering explains why a step is not yet available.

### A note on "active"

Many menu items depend on there being an **active trip**, **active album**, or
**active day**. Active means *selected in the left column* (and stored in the
config, so it survives a restart). If a whole run of menu items looks dead, the
usual cause is that nothing is active in the scope they belong to.

The other common cause is an unmet prerequisite — asking for a pipeline step
before its predecessor has run, for instance trying to Publish a day that has
only been read. Hover the greyed item and the tooltip says what is missing. See
[Appendix A](appendix-a-greyed-out.md).

**The rest of this chapter can wait.** It covers the settings you change once
you know what you want: how pictures look, caches, place names, and the
interfaces with DxO PhotoLab and Lightroom.

---

## The File menu

The program itself: how it is set up, what it caches, and how to leave. Nothing
here touches your pictures, with one exception: the master's deleted pictures,
which the Database tab can restore or delete for good. The cache actions only
touch caches, which can always be rebuilt.

There is no *Open* or *Save*: SpeciesViewer works on collections it is pointed
at, not documents. Choosing, creating and switching collections lives under
[Master ▸ Masters](06-master.md#masters).

| Item | Shortcut | Needs |
|---|---|---|
| Settings ▸ Settings… | `Ctrl+G` | |
| Settings ▸ Manage Caches… | | |
| Settings ▸ AI Models… | | |
| Developer Tools ▸ … | | *Only visible when debug is enabled* — [Appendix C](appendix-c-developer-tools.md) |
| Quit | `Ctrl+Q` | |

---

## Settings… — `Ctrl+G`

One window, one tab per subject. A tab is built the first time you open it, and
**OK on any tab closes the window**.

Where the settings are kept, and what travels with a trip, is at the end of
this section: [Where your settings and data are kept](#where-your-settings-and-data-are-kept).

| Tab | What you set there |
|---|---|
| **Global** | Splash screen, start-up check, debug tools, species names under each picture, translation key, and where your website goes |
| **Look & Feel** | Label colours, card corners, the culling grid, Make JPG size |
| **Database** | How the master's fast read-copy is doing, and the master's deleted pictures |
| **Decode quality** | How a RAW is turned into the picture you look at |
| **Location** | How a GPS position becomes a place name |
| **Cards** | Choosing before copying: the preview size, the blue and purple pictures left on a card, and every card kept for choosing — see [Cards](#cards) |
| **Author & rights** | Your name, copyright and licence, and whether new pictures get them — see [Author & rights](#author-rights) |
| **Lightroom & PhotoLab** | Three sub-tabs: PhotoLab location, PhotoLab denoise, Sidecar behaviour |
| **AI models** | Download the optional AI models — see [AI Models](#ai-models) |
| **AI species lists** | Per country, what the AI names there — see [AI species lists](#ai-species-lists) |

### Global

- **Enable Splash** — the picture shown while SpeciesViewer starts.
- **Validate the master's lists at start** — on by default. Runs the quick checks
  of [Check the Master](06-master.md#check-the-master) in the background (a few
  seconds). Silent when all is well; when something drifted, the log shows a
  warning per check with examples, whether it is new since the last start, and
  when this computer last found everything clean — so the stretch of log to
  search for the cause is short.
- **Enable debug functionality** — reveals *File ▸ Developer Tools*. The menu is
  built at start-up, so **this takes effect after a restart**.
- **Species names and text translation**
  - *Shown under each picture* — which of your own language, English and the
    scientific name labels a picture, tried in order. "English / Scientific" never
    shows your own language.
  - *Google Translate key* — optional. With a key, species names and blog texts
    are translated by Google's paid service. Without one, SpeciesViewer uses
    Google's free translation page, and MyMemory when that one refuses. Every
    translation is kept on this computer, so nothing is translated twice.
  - *eBird key* — optional, for the [AI models](#ai-models). With a key the AI
    names birds only from eBird's list for the picture's country, which makes
    its names far better; without one it chooses from every species it knows.
    A key is free with an eBird account, at `ebird.org/api/keygen`. Other
    animals and plants come from iNaturalist's list for that country: mammals
    unless you choose more, per country, in
    [AI species lists](#ai-species-lists).
- **Website and publishing** — SpeciesViewer makes a website of your pictures
  (species pages, blogs). Choose where it goes:
  - **On this computer** — nothing is uploaded. SpeciesViewer shows the website in
    your browser at `http://127.0.0.1:8765/` while it runs. Each master has its
    own. It works without internet; only name lookups, place names and
    translation need a connection.
  - **On my web server** — fill in the website address, upload server, account,
    password and the website's folder on the server, as your web host gave them.
  - *Contact e-mail* — shown on the website.

### Look & Feel

Not merely cosmetic: cards that show the fields you actually judge on make
culling faster.

- **Picture label colours** — the five colours (Red, Yellow, Green, Blue, Purple)
  as they look in every viewer. Applies after a restart.
- **Theme** — light or dark. Applies after a restart.
- **Card corners — per viewer** — which detail sits in each corner of a picture
  card (capture time, GPS, place, …), chosen per viewer, plus the frame colour.
- **Culling grid** — pictures per row, how wide the grid is, and what a day
  opens showing.
- **Make JPG — resize** — a JPG longer than the first size is scaled down to the
  second (3200 → 2000 px by default). A crop is applied before the resize.

Card and grid settings apply the next time you open a viewer.

### Database

SpeciesViewer keeps a fast read-copy of the master's lists on this computer (a
SQLite database). It is rebuilt by itself whenever the master's lists change, so
you normally never look here. The tab shows:

- **Master SQLite cache** — how many rows, how big, and when it was last built.
  To rebuild it: *Manage Caches ▸ Master read-copy ▸ Rebuild*.
- **Writing changes back to the master** — an edit goes into the read-copy first
  and is then written back to the master's lists. A count that stays above zero
  means that write-back is stuck — usually because the master's drive cannot be
  reached. *Flush now* forces it.
- **Trashed images** — how many master pictures you deleted can still be
  restored. *Master Trash…* opens the window to put them back or empty the trash
  — the same window as [Master ▸ Master Trash…](06-master.md#master-trash).

### Decode quality

How RAW files become the pictures you look at: quick presets, the demosaic
method, noise reduction, brightness, render scale, and the size and JPEG quality
of the previews in grids. Raise it if previews look soft; lower it if browsing
feels slow.

> Whether a given camera body decodes at all is measured, not assumed — see
> [Appendix B](appendix-b-camera-support.md).

### Location

How a coordinate becomes "Lesvos, Greece", using OpenStreetMap: the language of
the place name, how detailed it is (village or region), and whether a lookup may
replace place text you already have.

### Cards

For [Choose before copying](04-trips.md#choose-before-copying): you choose your
pictures from previews kept on this computer, and copy only the keepers later.
A choice here is saved the moment you make it.

- **Previews — Longest side.** 2300, **3200 (recommended)**, 4500 or 6400
  pixels, or *as large as the camera made it*. Each step takes about twice the
  room of the one before; how much depends on the camera and the scene (at 3200
  a Canon R5 picture took 0.7 MB, a Sony A1 picture 2.5 MB). Larger previews
  take more room and time but can make the AI more sensitive: it finds the
  animal at 1280 pixels, names it from a cut-out of at most 1024 pixels, and
  measures sharpness on the preview itself. A camera whose own picture is
  smaller keeps its own size (an OM System makes 3200). It applies to the next
  card you read; keep one size for all the cards of a day, as the AI compares
  sharpness within a day. *Your previews so far* gives the average size.
- **Blue and purple pictures left on the card.**
  - *Keep showing them* (the default) — they stay in the day with an ON CARD
    badge: change your mind and copy them later, as long as the card is not
    formatted.
  - *Put them out of sight* — once the keepers are copied, the others no longer
    show in the day and are not copied. The days stay clean; switch back and they
    return, as long as their previews are kept.
- **Cards kept for choosing** — every card, across all your trips: the trip, its
  days, how many pictures are *not copied yet*, *left on the card* (blue or
  purple) and *copied*, the room its previews take, and whether it is *in the
  computer*. **Release the previews of this card…** removes its previews from
  this computer — after saying what that means for pictures not copied yet, or
  left on the card. The pictures on the card, their XMPs and the trip's record of
  the card are not touched. Previews of a trip that is no longer here get a row
  of their own and can be released too. **Look again** counts again and looks
  which cards are in. The line below the table gives the total and where the
  previews are kept.

### Author & rights

Who made your pictures and how others may use them. Four standard fields, so
PhotoLab shows the first two as *Author* and *Copyright*, and Lightroom and
Photo Mechanic read all four. A field is saved the moment you leave it.

| Field | What to put in it | Example |
|---|---|---|
| **Author** | Your name | Jan Jansen |
| **Copyright** | The copyright line. `{year}` becomes the year the picture was taken, `{author}` the picture's author (the name the camera wrote, else yours). Tick **Automatic: “© year author”** for the usual line. | © {year} {author} → © 2016 Jan Jansen |
| **Usage terms** | The licence in words | All rights reserved · CC BY-NC 4.0 |
| **Licence URL** | A link to the licence's full text, or to your own terms | https://creativecommons.org/licenses/by-nc/4.0/ |

**Add these to new pictures when reading a card or folder** (off until you
tick it): [Read Card or Folder](04-trips.md) puts your defaults into the
sidecar of each RAW it reads — the one it makes, or the one that came with the
picture from the card. Only empty fields are filled — a name or copyright your
camera already wrote is kept. The RAW itself is not changed, and neither is a
JPG, HEIC or PNG copied from the card (changing those would make the next read
of the card copy them again). For those, and for older pictures, open
the Editor's **AUTHOR & RIGHTS** section — see [The Editor](10-viewers.md#the-editor).

**Show my name at the foot of every page** (off until you tick it) puts a small
line such as *Photos © Jan Jansen* on your website, in the language of the page,
with the **Author** you filled in. Pages that are already published get it when
they are made again: [Master ▸ Rebuild Websites](06-master.md#rebuild-websites)
for the master and the albums, *Publish Day* for a trip.

### Lightroom & PhotoLab

How pictures are handed to DxO PhotoLab and Lightroom, and what those two write
back.

| Sub-tab | Sets |
|---|---|
| **PhotoLab location** | Where DxO PhotoLab is installed |
| **PhotoLab denoise** | Which denoise method is stamped into the `.dop` on a crop |
| **Sidecar behaviour** | What is written to the `.dop` and `.xmp`, and how PhotoLab is launched |

> **A rule worth knowing:** SpeciesViewer writes an `.xmp` freely, but only ever
> writes a `.dop` when PhotoLab itself authored one first. It never invents a
> `.dop` — doing so would hand PhotoLab a development recipe you never asked for.

### Where your settings and data are kept

You never need to open these files, but it helps to know what sits where — for
a backup, a second computer, or a new disk.

| What | Where | Copy it? |
|---|---|---|
| **Settings of this computer** — every folder, the website password, the translation key, window positions | `%LOCALAPPDATA%\SpeciesViewer\config\` (on the Mac: `~/Library/Application Support/SpeciesViewer/`) | **No.** Each computer has its own, because it holds passwords. |
| **Your collection** — the master's lists of pictures, files and species, its trash and its daily backups | the master folder | **Yes** — this is what you back up and share between your own computers. |
| **A trip** — its name, dates, blog texts and species | the trip's folder | Travels with the trip. |
| **Beside your pictures** — the `.xmp` and `.dop` files with rating, colour, species and crop; a day's blog draft | the day folder | Travels with the pictures. Never delete them: they are your work. |
| **Caches** — previews, EXIF, the fast read-copy of the master | `%LOCALAPPDATA%\SpeciesViewer\` | No — rebuilt by themselves. See [Manage Caches](#manage-caches). |

Three rules follow from this table:

- **What lasts is the master and your pictures with their sidecars.** Back those
  up; everything else is either rebuilt or quickly re-entered.
- **The master protects itself.** Once a day, at start, it takes a compressed copy of
  its lists and keeps the last 14; *Master ▸ Check the Master… ▸ Restore the
  Master's Lists from a Backup…* puts one back.
- **Caches never go in Dropbox.** They are large, change constantly, and are
  per computer.

## Manage Caches…

Shows every cache this computer keeps, with its size, and lets you clear it or
move it to another folder (a faster or bigger disk). Caches live under
`%LOCALAPPDATA%\SpeciesViewer\` and are deliberately *not* in Dropbox.

- **Local caches** — full-resolution pictures for the 100% view, preview
  thumbnails for grids and the Editor, and the EXIF cache for days and trips.
  Previews that have not been looked at for 90 days, or whose picture is gone,
  are removed by themselves. An old *master EXIF cache* may still be listed:
  nothing uses it any more, so clear it to get the space back.
- **Master read-copy** — the fast copy of the master's lists. It rebuilds
  itself when the lists change; *Rebuild* forces it.
- **Upload caches** — one per website: what has already been uploaded, so a
  publish only sends what changed. Clearing one makes the next publish send
  everything again.

Clearing a cache never loses data. It only costs time on the next read.

## AI Models…

The **AI models** tab of Settings (this menu item opens Settings on it). The
AI models let SpeciesViewer suggest which pictures of a day could go and
name the species in them — the **AI…** button in culling and the
**Sharpness** tab of the Editor. They are optional: without them everything
else works as before, and those places say the models are missing.

The window says whether the models are on this computer. **Download** fetches
them: about 2.3 GB, into `%LOCALAPPDATA%\SpeciesViewer\ai`, with a progress
bar and the time to go. **Stop** — or a broken connection — loses nothing:
the next **Download** carries on where it stopped. Each file is checked when
it has arrived; one that did not arrive intact is fetched again. After that
the AI runs on this computer, also without internet, and nothing about your
pictures is sent anywhere.

**Group similar pictures aggressively** (off) is the same choice as in the
**AI…** dialog of culling: faster on a slow computer, where poses that show the
same animal share one name.

**Load the AI when SpeciesViewer starts** (on) loads the models in the
background a few seconds after the start, so the first **AI…**, **AI: name a
part** or card read with the AI does not have to wait half a minute or more for
them. The price is about 4 GB of memory for as long as SpeciesViewer runs. Off,
the AI loads the first time it is used. The change counts from the next start.

The models: MegaDetector (where the animal is) and BioCLIP 2 (what it is),
both MIT-licensed; see `NOTICE.md`, which comes with the program.
<!-- Source: ../../NOTICE.md -->

### AI species lists

The **AI species lists** tab of Settings says, per country, what the AI names
in your pictures there. The AI chooses a name only among the species of the
picture's country. The fewer groups you tick, the fewer wrong names: tick only
what you photograph.

- **Birds** always come from eBird's list for the country (needs the eBird key,
  see [Global](#global)).
- **Other groups** come from iNaturalist: the species people photographed in
  that country, seen at least 3 times. There are 16 groups, the same as on
  waarneming.nl: mammals, reptiles and amphibians, butterflies, moths,
  dragonflies, grasshoppers, bees and wasps, beetles, flies, bugs, other
  insects, spiders, molluscs, fish, plants and fungi.
- **Plants and fungi** are named from the whole picture, and only when no
  animal is found in it, and only when the AI's own first guess (among
  everything it knows) is that same species. A beach or a village street gets
  no plant name.

The table has a row per country with its own choice, and **All other
countries** (mammals, unless you change it) for every other country.

- **+ Add a country…** — type part of its name, then tick its groups.
- **Choose groups…** (or double-click a row) — tick the groups (**All** and
  **None** at the bottom left). A list that is not on this computer yet is
  fetched as soon as you press OK; the line under the table says what is being
  fetched, in orange, until it is done.
- **Fetch lists now** — fetches the country's lists again (about a minute;
  iNaturalist allows one question a second). A list older than a year is
  fetched again by itself; without internet the saved list is used.
- **Remove country** — it follows *All other countries* again. Its lists stay
  on this computer.

The right-click menu of a row has the same items. The lists live in
`%LOCALAPPDATA%\SpeciesViewer\species_lists` and `…\ebird`.

## Developer Tools

Only present when *Enable debug functionality* is on (Settings ▸ Global), and
only after a restart. These are diagnostics written to find faults in the
program; you will not need them. They are described in
[Appendix C](appendix-c-developer-tools.md).

---

## Quit — `Ctrl+Q`

Closes the application. Window geometry and the active selections are persisted,
so you come back to where you were.

Quit closes without asking. The **✕ of the main window asks first** — *Close
SpeciesViewer?*, with *Keep it open* as the default — because Windows' taskbar
*Close all windows* sends every SpeciesViewer window the same request as its ✕.
So closing everything from the taskbar closes the viewers and editors, and
SpeciesViewer stays, with the main window in front.
