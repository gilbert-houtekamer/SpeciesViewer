# What's new in SpeciesViewer

## New here? Start with this

Try SpeciesViewer on **copies** of your pictures first, never on the only copy.

1. **Open the demo, or start in a new, empty master.** The demo is a small
   ready-made collection: download it from the
   [Demo data](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/tag/demo-data-v2)
   page and open it with **Master ▸ Masters ▸ Open Master from Folder…**.
   **Master ▸ Masters ▸ New Master…** gives you an empty collection to play
   with, which you can remove afterwards. Your own pictures and folders are
   only read until you say otherwise.
2. **Read how SpeciesViewer sees your pictures.** It thinks in days, trips,
   one master and albums, and that differs from Lightroom or a camera maker's
   program. Spend five minutes on **Where your pictures live** in the Concepts
   chapter of the manual (**Help ▸ Reference Manual**, or `F1`).
3. **Follow Getting Started** (**Help ▸ Getting Started**). It walks through the
   demo with you, from a memory card to a finished trip in the master. **Help ▸ Setup
   Checklist…** shows what is still to set up.
4. **Tell us what you expected and what happened**, with a screenshot. Where
   you got stuck is the most useful thing you can report. For a hang or an
   error, also send the log: tick **Enable debug functionality** in **File ▸
   Settings ▸ Settings…**, on the **Global** tab, restart SpeciesViewer, do it
   again, and send
   `%LOCALAPPDATA%\SpeciesViewer\logs\speciesviewer.log`
   (on a Mac: `~/Library/Application Support/SpeciesViewer/logs/speciesviewer.log`).

## 0.6.4 (January 2027)

Everything from the six test versions below, and since beta 6:

**PhotoLab**

- Tested with **PhotoLab 10** on Windows and Mac.
- The Editor says in an orange line when PhotoLab does not have your crop or
  exposure yet, and what to do about it.
- A crop you remove in PhotoLab is now removed in SpeciesViewer too, and a crop
  that PhotoLab saved without its on/off line is still recognised.
- **On a Mac**, SpeciesViewer hands over the crop before PhotoLab opens the
  folder. When that folder was open already, press **PL**, then **⌘F** in
  PhotoLab (see the installation page).

**Trash**

- Pictures you delete by colour after reading a card are in the trip's
  **Trash**, so you can put them back. Older deletes show there as well, with a
  frame in their colour, and the **Unfiled** panel has its own **Trash…**.

**The AI**

- The species you picked in **AI…** stays selected when you change a setting.
- A species has one row, also when your pictures carry its scientific name, and
  the label on a picture shows your own name for it.

**Also new**

- A wait window instead of an hourglass where a job can take long, with plain
  words about what is being done.
- **Set rating / color** shows what the pictures have now, and changes only what
  you touch.
- **Create Trip** has a **Cancel** button.
- **Read Card or Folder** says it calmly when a day lies outside the trip's
  dates: you can still read it.
- The Mac version is signed and checked by Apple.

**Fixed**

- **Check the Master** can repair pictures whose JPG is gone, and **Apply**
  finishes its whole job.
- Closing a window brings back the one it was opened from, and SpeciesViewer no
  longer drops behind other programs after a repair.
- On a Mac, `⌘A` selects all pictures, **Stop** stops at once, and menus close.

## 0.6.4 — test version, beta 6 (December 2026)

**Your own language**

- A new master can be in **German, French, Spanish, Italian, Portuguese
  (Brazil) or Dutch** beside English, or in **English only**. Species names and
  the website's own words follow that language. You choose it once, in
  **Master ▸ Masters ▸ New Master…**; your present master stays as it is.

**Getting Started**

- **Help ▸ Getting Started** replaces the Quick Start. It explains why
  SpeciesViewer works the way it does, then walks you through the demo, from a
  memory card to the master.

**The AI helps score your pictures**

- When the AI has measured a picture, its score also counts how large the
  animal is and how sharp it is. This is worth less than one star, so your own stars and
  colours stay more important. Among pictures you rated the same, another one
  can now come first or be shown on the website.

**Files of this picture**

- Press `J`, or right-click ▸ **Files of this picture…**, to see all JPGs made
  from one RAW, with each crop drawn on the RAW, and compare two of them side by
  side. In a trip you can delete a JPG you no longer need; it goes to the trash,
  and the last JPG always stays. In the master and in albums the window is for
  looking.

**Also new**

- **Read Card or Folder** has its options together in four boxes, and can read
  only today, or a range of days, in one go.
- **Days without a blog title of your own** are named after **Write Blog** and
  marked orange in the trip, before the blog goes along to an album.
- **A blog in two languages:** when you wrote or changed one language and not the
  other, **Write Blog** for one day asks first, so you can still translate.
- **Keep a preview of each picture** in **Read Card or Folder** is off each time the
  window opens. It was remembered, and the next card read then copied nothing.

**Fixed**

- **HEIC pictures (iPhone) open on Windows.** They did not in any earlier
  Windows download.
- **A colour or stars on a RAW without an `.xmp` file** were lost at the next
  Read & Summarize. This happened to RAWs copied by hand, not to those read with
  Read SD Card. SpeciesViewer now makes the `.xmp`. Colours lost earlier do not
  come back by themselves.
- **Write Blog** could stop with *Invalid argument* while Dropbox was busy with
  the trip.
- **A new blog linked to species pages that were not there yet**: those links gave
  *File not found*. A blog written before beta 6 keeps them until its day is published
  or you press **Write All Blogs** once more.
- **The trip's Trash** showed no pictures on a drive that is also used with a Mac.
- Two changes in the master made in the same instant shared one undo, so undoing one
  could put back the pictures of the other.
- A JPG whose RAW is not there was shown cropped twice.
- A long message in the large picture view ran off the edge.
- The Editor opens quickly again on a day without GPS.
- Canon's exposure compensation shows in thirds: +1/3 was shown as +1.

## 0.6.4 — test version, beta 5 (December 2026)

Beta 5 is about **the Mac, and moving between a Mac and Windows**, and it comes
with a **demo collection** to try SpeciesViewer without your own pictures.

**One collection, on a Mac and on Windows**

- **The same master from both computers.** Keep the master, its trips, albums
  and pictures together on an external drive. Where a picture is, is stored
  relative to the master — also for pictures outside a trip's folder, as
  `../…` — so the same folders work when the drive is `K:` on Windows and
  `/Volumes/…` on a Mac. File lists made or changed on a Mac stay relative too.
- **Open a master from its folder.** **Master ▸ Masters ▸ Open Master from
  Folder…** adds a master that came from another computer, a drive or a copy,
  and finds its trips, albums and pictures next to it. **Export Master…**
  prepares a master for that. A master that was moved is recognised as moved,
  not reported as missing.
- **An unplugged drive is not a lost drive.** When the drive with your trips,
  albums, pictures or master is not attached, SpeciesViewer names the drive
  and says nothing is lost. It no longer offers to remove or retire a trip,
  delete a trip or album, or release the card previews in **Settings ▸
  Cards**; it does not run the start-up checks on a master it
  cannot reach; and a colour or rating you set on such a picture is refused
  instead of shown as saved. Attach the drive and carry on. The Mac's own disk
  is never taken for a missing drive.
- **The Mac's hidden `._` files**, which macOS writes on drives formatted for
  Windows, are ignored everywhere: in the grid, the website, Read Card or
  Folder, Add Pictures to Master, Orphan Sidecars and the master's checks.
  SpeciesViewer never deletes them.

**The demo**

- A master with five trips — Sri Lanka 2018, Costa Rica 2024, Gambia 2025,
  Brazil 2026 and Madagascar 2026 — four of them already albums, and an
  **AI Samples** trip of pictures without names, to try the AI. Almost all
  pictures are JPGs; a few RAWs show how RAW files are handled. One download
  for Windows and Mac (1.35 GB).
- **Card Samples**: 15 RAW pictures in the folder layout of a memory card, to
  try **Read SD Card** (286 MB).
- Both are on the
  [Demo data](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/tag/demo-data-v2)
  page. Unzip on your computer's own disk, then **Open Master from Folder**
  and choose the **Master** folder inside **SpeciesViewer Demo v2**.

**Also new**

- **The AI's names are written** also on a day already read into the trip,
  and in the Trip Species Viewer. Before, the AI showed its names there but
  Accept would not use them. A committed day keeps its names.
- **Rebuild Websites sends the trips too**: the pages already made, nothing is
  made again. Useful after moving to another computer, or for a new website.
- **Help ▸ Open the Website** opens your website, and the website on this
  computer now opens at `127.0.0.1`.
- **Merging into the master no longer leaves a second copy** of the new
  pictures in the master's work folders. In a master of mostly JPGs that was
  about a third of its size.

**Fixed**

- ExifTool could keep running after SpeciesViewer stopped.
- **Set rating** on a committed day did nothing; it now says why.
- Closing a picture window while it was still reading the focus distance or
  measuring sharpness could make SpeciesViewer stop.
- **Translate to Dutch** in a blog works again.

## 0.6.4 — test version, beta 4 (December 2026)

New since beta 3:

- **PhotoLab 10.** SpeciesViewer knows PhotoLab 10's noise-reduction settings
  (they are the same as PhotoLab 9's) and reads its crops and straightened
  horizons. **File ▸ Settings ▸ Interfaces to Lightroom and PhotoLab** lists
  the versions newest first, and its PhotoLab Location says so when a newer PhotoLab is installed than the one SpeciesViewer uses,
  with a button to switch. Windows keeps its own choice of program for a
  double-click on a RAW; change that in Windows Settings ▸ Apps ▸ Default apps.
- **A trip shows only its own days.** When the day folders of a whole year sit
  together, the Trip Overview and **Read Card or Folder** show only the days
  within the trip's dates, with a note that there are more and how to widen
  the dates. A day you already read for the trip stays in view, even outside
  its dates.
- **A deleted trip frees its name.** **Trips ▸ Delete Trip Completely…** with its
  website parts ticked lets you use the name again. A trip and an album can no longer
  have the same name: the name field says so straight away.
- **The AI's name and yours, side by side.** When the AI thinks a picture shows
  another species than the name you gave, the name tag says what the AI said,
  and the side panel offers the AI's name to take over with one click. The AI
  button now fills in the common name from your species list.
- **The RAW tab shows the camera's own picture when the RAW cannot be read.**
  On Windows a Nikon *High Efficiency* NEF (Z 8, Z 9, Z50II), or a RAW from a
  camera that came out after this version, cannot be decoded. Instead of
  *Could not decode full resolution*, the large viewer's RAW tab now shows the
  full-size JPEG the camera stored inside the RAW. The tab then reads
  **RAW: camera JPEG**, and a note in the corner says so. When a later version
  can read the RAW itself, the tab shows the RAW again.
- **A trip's picture is chosen like an album's, and you decide the crop.**
  Browse beside the trip or album picture shows the best picture of each
  species; *Choose a file…* takes any other picture, of any size. The next
  window has a 4:3 frame to move and size — the whole picture or just the bird
  — with the 600×450 result beside it.
- **The web banner is chosen the same way.** Browse beside the banner opens the
  same pictures, then the banner window: drag the band, see the 2000×270
  strip. When the RAW sits beside the picture, the banner is cut from the
  camera's full-size picture, so a small JPG does not give a small banner.
- **A new trip or album picture goes to the website straight away** when the
  trip or album is on it; the trip list is written again when it still named
  an older picture. *Update Album Settings* now also updates the website of a
  published album, as *Update Trip Settings* already did.
- **Fixed:** the Editor stayed empty for pictures read from a plain list of
  files. A new album picture did not show on a website on this computer (the
  browser showed its old copy). Retiring a trip again now gives an album that
  still had the default picture the trip's own picture, and a trip you keep
  after retiring it no longer puts its own picture and text over the
  album's on the website. Exported JPGs whose sidecar is named after the RAW
  now arrive with their names, colours and stars. On a Mac, the hidden `._`
  files on an external drive are no longer taken for pictures. Website links
  to Nature, Trips and All species follow the master's own web folder. The
  Trip to Master board shows every finished step as Done.

## 0.6.4 — test version, beta 3 (December 2026)

New since beta 2:

- **The focus distance, for Canon, Sony and Nikon too.** The Editor shows how
  far away the camera focused, next to the focal length, as it did for Olympus.
  It also works for pictures you copied earlier and for pictures that are only
  a JPG, as long as the camera wrote a distance (Panasonic does not). ∞ means
  focused at infinity. Canon and Sony pictures on a website now show the
  distance too, after their day has been read and frozen again.
- **Crops from Canon's Digital Photo Professional.** A crop you made in DPP sits
  inside the CR2 or CR3. SpeciesViewer takes it over when it copies pictures
  from a folder, so the picture shows as you cropped it, and PhotoLab and
  Lightroom find the crop too. For pictures you copied earlier: select them in
  the culling viewer and choose **Get crop from the RAW file…** in the
  right-click menu. A picture that has a crop already keeps it, unless you tick
  the box to replace it, and the RAW is never changed. A horizon
  you straightened in DPP comes over with the crop. Not yet: crops from the old
  DPP 3.
- **Straighten the horizon.** The CROP section of the Editor has a **Turn**
  slider, and **Draw horizon**: draw a line along the horizon, or along something
  that should stand upright, and the picture is turned to fit it. The crop keeps
  its place and never shows an empty corner. Make JPG uses it, PhotoLab and
  Lightroom get it with the crop, and a picture you straightened and cropped in
  PhotoLab or Lightroom now shows that way here.
- **Crops from Sony's Edit (Imaging Edge Desktop).** The same for an ARW: crop in
  Edit and choose **Save**. Edit also replaces the JPG inside the ARW by the cropped
  picture, so SpeciesViewer decodes the RAW of such a picture to show it whole when
  you crop; its colours can differ a little from the camera's. Make JPG still uses
  the camera's colours as long as the crop is the one from Edit. Not yet: a horizon
  straightened in Edit, and on Windows the A7 V, whose RAW files cannot be decoded
  there.
- **A crop you change in PhotoLab counts.** When a picture was cropped here first
  and then again in PhotoLab, SpeciesViewer kept showing its own older crop, and
  **Open in PhotoLab** could put that one back. Now the crop you made in PhotoLab
  is shown and stays. Only a crop you made here while PhotoLab was running is
  handed over. *Sync Lightroom & PhotoLab Metadata* goes by the same rule, instead
  of by the newer file.
- **You see the crop you made last.** With a JPG from Make JPG beside the picture,
  the Editor kept showing that JPG after you cropped again, here or in PhotoLab.
  Now it shows the new crop, and says **JPG out of date** until the JPG is made
  again: the website uses the JPG. Where PhotoLab's export lies beside ours, the
  Editor shows PhotoLab's, as the website does.
- Pressing Enter in the crop tool without changing the crop saves nothing and asks
  nothing.
- **Open in PhotoLab** always starts the PhotoLab from **File ▸ Settings**. On
  Windows it opened the program Windows had for that kind of file, which could be
  Photos.
- **Refresh reads the day again.** Pictures that came into a trip day after its Read &
  Summarize were missing in the Image Viewer, and nothing said so. The **Refresh**
  button (or `F5`) now runs Read & Summarize and shows the result in the same window,
  with your filter and place kept. When the folder holds pictures the window does not
  show yet, the button says how many: **Refresh (3 new)**.
- **Pictures follow the size of the window.** When you made the Image Viewer or a
  Species Viewer larger or smaller, or chose another number per row, cards could be cut
  off or too tall. They now fit at once.
- **Fewer buttons in the Image Viewer.** **Browse** and **Cancel** at the top did
  nothing, and the small square beside them only changed the window size, which
  maximizing the window does as well. The path is still there to copy.
- **Vertical JPGs stand up.** A JPG from a phone, a camera or Sony's Edit that was
  taken with the camera on its side, or upside down, lay that way in the viewers and
  among the small pictures of the website. RAW files were right already. Small
  pictures already on your website change when they are made again.
- The size shown for the crop of a vertical picture was wrong, and so was the
  snap to 100 %. Both count the upright picture now.
- **Read & Summarize and the culling viewer are much faster.** Reading a day
  again took about 8 seconds even when little had changed; the reading part now
  takes a fraction of a second. Reopening a day in the culling viewer took 3½ to
  5½ seconds and now takes ½ to 1 second. The first time a day is opened it still
  takes as long as before.
- **A crop you remove in PhotoLab stays removed.** SpeciesViewer kept showing its
  own crop after you took the crop away in PhotoLab.
- **Name a species' pictures in one step.** In the **AI…** window, **Name** on a
  species row (or **N** for the selected row) gives all its pictures the AI's
  name at once. It never replaces a species you set yourself, and **Undo the last
  accept** puts it back.
- **F1 in every window.** Press F1 in a dialog, a viewer or a Settings tab, and the
  manual opens at the part about that window. On a Mac the manual tab already open
  in Safari or Chrome is used again and comes to the front; the first time, macOS
  asks whether SpeciesViewer may control the browser.
- **Your name and copyright in your pictures.** **File ▸ Settings ▸ Author &
  rights** holds your name, a copyright line (`{year}` becomes the year the
  picture was taken), the licence in words and a link to it. Tick **Add these to
  new pictures when reading a card or folder** and each RAW you read gets them in
  its sidecar; a name or copyright your camera wrote is kept. For older pictures,
  open **AUTHOR & RIGHTS** at the bottom of the Editor and choose **Fill empty
  from my defaults**. PhotoLab shows them as *Author* and *Copyright*; Lightroom
  and Photo Mechanic read all four. Make JPG carries them into the JPG.
- **A day you already copied is no longer grey.** When you read a card into a
  trip, days outside the trip's dates are grey and not ticked. A day among them
  that already has pictures copied is now shown normally, and says *Copied, but
  outside the trip's dates*.
- The camera's model is recorded for every picture again. For a RAW without a
  sidecar, Read & Summarize left it empty.
## 0.6.4 — test version, beta 2 (December 2026)

New since beta 1:

- **Choose before copying.** Read a card as a catalogue: a preview of each
  picture stays on this computer, nothing is copied. Choose with the card out —
  colours, names, the AI — then **Copy the keepers**: blue and purple stay on the
  card and can still come back while it is not formatted. The trip's **On card**
  column shows what is still on a card. Off unless you tick it in Read Card or
  Folder; **File ▸ Settings ▸ Cards** sets the preview size and whether blue and
  purple stay in sight.
- **Only the trip's days are ticked.** Reading a card or a whole year folder
  into a trip ticks only the days within the trip's dates; the others are shown
  in grey and can still be ticked.
- **Pictures on your disk get the day they were taken.** A folder that is not a
  camera card is sorted by the date in each picture, not by the file date (which
  Canon's Digital Photo Professional changes when it saves an edit).
- **Your own day-folder names.** `30_10_2026`, `10-30-2026` …: Create Trip reads
  how your day folders are named, asks when days and months could be swapped, and
  keeps your names.
- **Where the camera focused, for Canon and Sony.** The Sharpness tab shows the
  autofocus points of CR2, CR3 and ARW files, like it did for Olympus and Nikon.
- **Crop in any shape.** A CROP section in the Editor: the camera's shape, free,
  1:1 … 2:1, your own shapes, and print sizes such as 3840×2160; Make JPG then
  makes exactly that size. The culling viewer's crop draws on the RAW itself.
- **On a Mac**, Make JPG lets macOS develop the RAW when the camera's own JPG is
  small.
- **The AI is ready before you ask.** A few seconds after the start the AI
  loads in the background, so the first AI…, **AI: name a part** or card read
  with the AI no longer waits half a minute for it. It uses about 4 GB of
  memory; switch it off in **File ▸ Settings ▸ AI models**.
- **No more pause after a card read.** Looking for tracklogs no longer holds up
  the window, and days without a tracklog are not read for it at all.
- **The Read Card window has no empty space** where the camera-clock warning
  goes when there is none, and a day's row no longer stays tall after the AI
  has worked on it. A trip folder inside the folder you read is not read twice.
- **The manual says where your pictures live**: the five places a picture passes
  through, what each holds, and how a trip's folders are laid out.

From beta 1:

- **The AI takes your word for it.** When you set a species on one picture while
  AI… is open, the other pictures of that animal in the same pose get your name
  too, and so do the table and Accept. Where the AI had said something else, the
  name on the grid says *yours*, and Set species shows what the AI said. Picking
  a name with **AI: name a part** works the same way, even before you press Set
  species.
- **A giraffe in the US is no longer a marabou stork.** When nothing on a
  country's list fits, the AI names the animal from everything it knows. It now
  also does so when the list's best name is a different kind of animal that it
  is in fact far less sure of: a bird for a mammal.
- **The AI's US lists are really from the United States.** A US list fetched
  before 0.6.3 could still come from the US Virgin Islands, even after fetching
  it again. SpeciesViewer now checks the place once and fetches those lists
  again by itself.
- **Folders that are not sorted by day.** When the folder you choose in
  **Trips ▸ Create Trip…** has no day folders, SpeciesViewer offers **Copy these
  pictures into the trip…**: they are copied into one folder per day. Your own
  folder is only read.
- **Folders with only JPGs** open like any other day: name the species, give
  colours and ratings, and let the AI look at them.
- **On a Mac**, pictures named `.JPG` or `.jpeg` are found in every view.
- The light theme stays light when Windows or macOS is set to dark mode.
- The AI's English names are shown in lower case, like your own.
- The Quick Start explains how SpeciesViewer expects your folders.

## 0.6.3 — December 2026

A Quick Start to get going, and a first look at what the AI can do for your
pictures. The AI is still young: it works, but it has not been tested on many
cameras and countries yet. Try it on a day of your own and tell us what it gets
right and wrong.

- **Help ▸ Quick Start** takes you from your first master to your first merged
  trip, in one page. The keyboard keys now have their own appendix in the manual.
- **AI…** suggests a name for each animal in a pose, chosen from the species seen
  in that country. An animal under 250 pixels is marked purple and gets no name.
- Until your own master has enough pictures to compare against, the sharpness is
  judged against a **built-in yardstick**, and AI… says which one it used.
- **One setting** for how sure the AI must be before it names a day: in AI…, in
  the Editor, and in **Settings ▸ AI models**.
- AI… remembers its settings, copies a scientific name, and closes with its viewer.
- **United States**: the AI's species lists now hold the whole country, not 20
  species. If you made a US list before, fetch it again in **Settings ▸ AI
  species lists**. An animal that is clearly not on the list is no longer forced
  into a name from it.
- The Editor's AF point line says why there is no AF point.
- **On a Mac**: Create JPG of a small crop starts from the RAW file, so the result
  is much sharper.

## 0.6.2 — December 2026

SpeciesViewer for the Mac: from this version there is a download for a Mac with
Apple silicon (M1 or later), next to the one for Windows. The card read and the AI
got a number of fixes on the way.

- **The Mac download**: install ExifTool first, drag SpeciesViewer into
  Applications, and allow the first start in System Settings ▸ Privacy & Security —
  see *Read me first.txt* in the download, or [Installing SpeciesViewer](install.md).
- **On a Mac**: the AI uses the Mac's graphics (the day's AI is about 8 times
  faster), HEIC and RAW pictures are read by macOS itself, and menus, keys and
  wording follow the Mac (⌘, Finder, Trash, a Window menu).
- **Read SD Card**: Cancel now works while the capture dates are read, there is a
  Stop for the scan, and a running scan is no longer cut short. A folder on a large
  drive can be read like a card.
- **The AI asks the country** of a day that has no places, so it can choose names
  from the right list. A species without an English or Dutch name shows its
  scientific name instead of an empty row.
- **Backups**: a folder of your own on the backup drive is no longer taken for a
  trip's folder, and the hidden files a Mac leaves on a drive are skipped.
- **The Sharpness tab** no longer hangs.

## 0.6.1 — December 2026

A small update to 0.6.0: two fixes in the AI and drawings in more windows.

- **The AI keeps a sure name.** When it named the species of a day, a bird it was
  sure of (95 % or more) could be outvoted by look-alike pictures taken just before
  or after it: a buzzard became a grey heron. A sure name now always stays, and two
  pictures each sure of a different species are never counted as the same bird.
- **Accept the AI's suggestion**: the explanation no longer gets squeezed when the
  progress bar appears.
- **Drawings in 18 more windows**, each the same one you see while that job runs:
  New Master, Clean Up the Master, Get Wikipedia Texts, Manage Publication, the
  Album steps, Export and Import Album, and more.

## 0.6.0 — December 2026

The AI release: SpeciesViewer can now look at a day of pictures for you, say which ones
could go, and name the species in the ones that stay. The AI runs on your own computer,
also without internet; nothing about your pictures is sent anywhere.

### The AI (optional)

- **Get it once** in *File ▸ Settings ▸ AI Models…*: a download of about 2.3 GB that
  carries on where it stopped if the connection breaks. Without it everything works as
  before.
- **AI… for a whole day** in culling: it marks the pictures that are out of focus, cut off,
  too small or show no animal, suggests the best picture of each species per encounter
  (Yellow), and names the species in every pose. You look it over, change what you
  disagree with, and **Accept**. Undo puts everything back.
- **Names from your country's list.** The AI only chooses among the species of the
  picture's country: birds from eBird (needs a free eBird key), other groups — mammals,
  butterflies, dragonflies, plants and more — from iNaturalist. Tick the groups you
  photograph in *Settings ▸ AI species lists*.
- **During the card read.** Read SD Card can run the AI on each day while it copies the
  next, and open the pictures with the AI's suggestion ready to accept.
- **AI: name a part** — draw a square around an animal and the AI names just that.
- **Sharpness tab** in the Editor: where the animal is, how sharp it is, and the AI's three
  best guesses. Nikon pictures also show the focus point.
- **Clean Up the Master…** — the same suggestion for every species in your collection:
  which pictures could go, with your own say per picture.
- **AI…** also in the Trip and Album Species Viewers.

### Species names

- **Split a Species…** (Master menu): when one species becomes two, move its pictures by
  place, keyword or other name, check the result, and update only the web pages involved.
- **Move to another species** now also fixes the keyword fields Lightroom keeps, and Undo
  puts them back. Pictures with JPGs can be moved too.
- **Type a short genus**: "D. jimela" finds *Damaliscus jimela*.
- **Uncertain identifications**: mark a picture *probable* or *possible*; only certain
  pictures count as a species seen. Group names such as "Oplurus sp." are allowed.
- **Local names**: remember a guide's local name as another name for a species.
- **Other Species Names…** shows, filters, adds and removes the extra names of a species.
- Typing any name — Dutch, English or scientific — finds the species in every species
  picker.

### Trips, albums and the master

- **Export Trip** and **Import Trip** — take a trip to another computer and bring it home.
- **Check the Master…** — every repair in one window, with a report first.
- **Master Trash…**, **Empty Master Trash…** and **Days ▸ Trash…** — see and restore what
  was deleted before it goes for good.
- **Place and time fixes**: remove a wrong GPS position, set a date for pictures without
  one, move pictures to another day of the trip, place master pictures on the map.
- **Albums**: count species, choose pictures and a picture per day for the blog, and make
  the banner inside SpeciesViewer.
- **Wikipedia on the species page** of the website: text, range map and IUCN status.
- **Countries** appear in your own language everywhere.
- **Map** in a window of its own.
- **Help ▸ Reference Manual** (F1).

### Fixes worth knowing

- The camera-clock warning after a card read no longer mistakes summer time for a time zone.
- Translations of blog texts are remembered once per computer and requested at a steady
  pace, so a website rebuild no longer leaves texts untranslated.
- Saving the species list can no longer empty it.
- An error inside one window no longer closes SpeciesViewer.
- Every day of a multi-day card shows in the Trip Overview right after the read.
- Pictures whose preview Capture NX replaced are shown correctly again.

The licences of the AI models and the services they use are in [NOTICE.md](../NOTICE.md).

## 0.5.0 — October 2026

The second public beta: a website on your own computer as well as on a server, multiple
masters, the Setup Checklist, and the fixes from a release test on a clean computer.
