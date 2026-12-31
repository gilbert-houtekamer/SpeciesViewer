# Mac port — status and open items

**ONE JOB:** the shared list of what works on macOS and what still needs fixing, so work on
Windows and on the Mac starts from the same picture.
**Started:** 2026-12-02, the first run of SpeciesViewer on a Mac (Apple chip, macOS 27.2.1,
`arm64`), from source on branch `SpeciesViewer04` (0.6.2.dev).

## What works

The app starts from source and from VS Code (F5): splash, Welcome, Setup Checklist, a new
master, the main window with its log, and the AI model download (both models, fast).
Settings and caches go to `~/Library/Application Support/SpeciesViewer`, as
`utils/cache_paths.py` intends.

## Setup that worked (for someone new to the Mac)

1. **Developer tools** (for git): in Terminal `xcode-select --install`, then *Install*.
   Not Xcode itself.
2. **Python 3.12.10** from python.org: `python.org/ftp/python/3.12.10/` →
   `python-3.12.10-macos11.pkg`. At the end, double-click `Install Certificates.command`
   in the Finder window the installer opens — without it, HTTPS (GBIF, AI download) fails.
3. **The source:**
   ```
   mkdir ~/code && cd ~/code
   git clone https://github.com/gilbert-houtekamer/SpeciesViewer.git
   cd SpeciesViewer && git checkout SpeciesViewer04
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
   Everything installed, `bm3d` included. Each new Terminal needs
   `source .venv/bin/activate` once.
4. **ExifTool** from exiftool.org: the **MacOS Package** (`ExifTool-<version>.pkg`), not
   the *Perl distribution* (`.tar.gz`, which Safari unpacks into a folder of sources).
   ExifTool needs Perl; macOS 27 still ships it (5.34). Check with `exiftool -ver`.
5. **Run:** `python speciesviewer/SpeciesViewer.py`.
6. **The master folder:** make it in the home folder (e.g. `~/svdata`), **not** in
   Documents or on the Desktop — on a new Mac those are often synced to iCloud, and
   SpeciesViewer data stays out of cloud-synced folders (the same rule as Dropbox).
7. **VS Code:** download from code.visualstudio.com, drag it into *Applications*. Extensions
   *Python* (Microsoft); *File ▸ Open Folder* on `~/code/SpeciesViewer` (that folder, not
   `~/code`); *Python: Select Interpreter* → `.venv`. F5 may need **fn + F5**.
8. **Pushing to GitHub:** run `git push` once in VS Code's own Terminal (*Terminal ▸ New
   Terminal*). VS Code offers to sign in to GitHub through the browser; allow it, and pushes
   work from then on — no Homebrew, no `gh`, no token needed. (Outside VS Code, the Mac's
   Terminal app asks for a user name and a *token* as password: github.com/settings/tokens/new,
   scope **repo**; the Keychain remembers it.)

## Open items

| # | What | Where to look | Notes |
|---|---|---|---|
| 1 | **Welcome looks bare.** On Windows the splash photo is up long enough to frame it; on the Mac the splash shows only 1–2 s. Welcome wants a picture of its own. | `gui/welcome.py` | FIXED 2026-12-03 (6062998): the jay (`assets/` drawing) on the Welcome window. To check as a fresh user with the packaged app. |
| 2 | **AI Models window clips its text.** The paragraphs at the top are cut off ("With the AI models…", "The download is about 2.3 GB…"): the window is too low for its text with the Mac's font. | `gui/ai_models_dialog.py` | FIXED (76440e3): the paragraphs through `wrapped()`. |
| 3 | **The menu bar says "Python".** Run from source, macOS names the app after the interpreter. | `SpeciesViewer.py` | FIXED, TESTED 2026-12-04: the packaged app (`/Applications/SpeciesViewer.app`) says SpeciesViewer. |
| 4 | **ExifTool from a packaged app.** An app started from Finder does not get the Terminal's `PATH`, so `/usr/local/bin/exiftool` may not be found there. | `utils/exiftool_path.py` | FIXED, TESTED 2026-12-04: `utils/exiftool_path.py` tries both places; the packaged app started from the Dock set colours. |
| 5 | **⚠ Master paths wrong on the Mac** (two tests failed on the Mac only). Two separate causes, neither the `/var` link first suspected. **(a)** Stored paths relative to the master start with `/` (`/biota/…`); on the Mac a *full* path does too, so a full path written by a master move was read back glued onto the master folder: `…/master/Users/…/master/biota/…`. **(b)** Refresh/heal lower-cases paths for comparing; the Mac's `relpath` is case-sensitive, so a master folder with a capital in its path gave `../../t/…/biota/…` as a species folder. | (a) `utils/paths.py` `to_fs_path`; (b) `engine/admin_rebuild.py` `_relative_species_dir` | FIXED (awaiting review): (a) a stored path that already starts with the master folder is kept as it is (`tests/test_paths_to_fs.py`); (b) both sides lower-cased. All 439 tests pass on the Mac. Still open: the master moves write *full* paths into `data_files.csv` (on Windows too), so those rows break if the master folder moves; writing them relative is the lasting fix. |
| 8 | **Import Trip step 3 crashed SpeciesViewer** (not Mac-only). Steps 1–2 worked (trip and SV INDEX metadata restored); step 3 opened *Read card* on the whole T7 (3.6 TB, 106,387 "pictures"), the window was closed mid-scan and opened again, and Python dropped the still-running scan thread: "QThread: Destroyed while thread is still running". | `gui/sdcard_read.py` `on_scan`, `_stop_worker` | FIXED, TESTED 2026-12-03: a running scan is kept alive until it ends (`_LIVE_SCANS`), a second scan is not started while one runs, and Close no longer freezes 5 s. Test `tests/test_scan_thread_kept_alive.py`. **Card or drive** (`utils/storage_kind.py`, by size: under 750 GB a card, from 750 GB a drive — the largest card is 512 GB, the smallest drive 1 TB): step 3 now reads from the trip's folder on a backup *drive* (`T7 Shield/2026 najaar`); the top of a drive chosen as source gets a warning, no automatic scan, and a manual Scan asks first. Cards unchanged. Still open: a scan cannot be stopped half-way. |
| 9 | **AI slow on the Mac** (0.8 s a picture in a card read). The downloaded models are 16 bit (1.9x faster on a Windows laptop's graphics); CoreML hardly takes them and 16 bit on the Mac's CPU is slow: detector 1,790 ms, BioCLIP 600 ms a picture. | `engine/ai_fp32.py`, `engine/ai_models.py` `_session` | FIXED, TESTED 2026-12-03: on a Mac a 32-bit copy is made beside each model the first time the AI loads (1.6 s each, ~1.8 GB on disk; needs the `onnx` package, now in requirements). Detector on CoreML: **60 ms**; BioCLIP on the CPU: **164 ms** (CoreML slower or crashing for it). Same boxes and names. CoreML compiles the detector once (~30 s), kept in `ai/coreml-cache`. Windows and the download unchanged. On a day: 473 pictures in 49 s (was ~0.83 s a picture), names as good. Test `tests/test_ai_fp32.py`. |
| 10 | **Species names on the Mac's graphics.** BioCLIP ran on the CPU (164 ms a picture); CoreML crashed on it because of its open batch size. With the batch size fixed at 1 it runs on the GPU in **58 ms**, same names, but CoreML needs ~3 minutes to compile it once. | `engine/ai_coreml.py`, `engine/ai_models.py` `_bioclip_session` | FIXED, TESTED 2026-12-03: a helper process (low priority, so the window never waits and an Apple crash cannot end SpeciesViewer) makes the batch-1 copy, compiles it, checks it against the CPU and marks it ready — a minute after start-up, and after a model download. Used from the next start; until then, and after any failure, names stay on the CPU. A failure is not retried until the model changes (`ai/coreml-cache/*.failed`). Same day, cold: sharpness 8 / cameras 1 / animals 24 / names 24 s on MacBoy before this; BigBoy 16 / 1 / 35 / 13; SmallBoy (Z13) 47 / 4 / 220 / 49. After: 9 / – / 25 / **10 s**. Test `tests/test_ai_coreml.py`. |
| 11 | **The menu bar fell back to "Python"** now and then. macOS shows the menu of the window in front; SpeciesViewer's menu belonged to the main window, so with another SpeciesViewer window in front (Biota Browser, a viewer, Read card) only the empty "Python" menu was left. A rebuilt menu was also swapped for a new bar, which the Mac did not always show until the window was left and entered again. | `gui/menu.py` `create_menubar`, `fill_menubar`; `gui/mainwindow.py` | FIXED, TESTED 2026-12-03: on the Mac the menu bar has no parent — Qt's app-wide menu, shown for every window without its own; a rebuild refills the same bar (all platforms). Test `tests/test_menubar_refill.py`. |
| 12 | **PhotoLab (Mac) does not show a crop handed over while it shows that folder.** SpeciesViewer writes the crop into the `.dop` (in place, stamps advanced; log: "handed over"), but PhotoLab 9.15 on the Mac reads a folder's `.dop` files only when it enters the folder: switching to another folder and back shows the crop, and so does restarting PhotoLab. Ruled out (2026-12-03): the `.dop` format (same as Windows, PhotoLab 8.16), a swapped file (it is edited in place), and a folder change — a hidden and a visible file created and removed beside the picture did not wake it. | `engine/sidecarlib.py` `write_dop_edits`; `gui/large_image_view.py` handover | OPEN — workaround: in PhotoLab **File ▸ Sidecars ▸ Import** (PhotoLab confirms it), or click another folder and back; the log says so after a handover on the Mac. PhotoLab's own "automatically import and export sidecars" setting is on and does not help. A key of your own: System Settings ▸ Keyboard ▸ Keyboard Shortcuts ▸ App Shortcuts, app DXOPhotoLab9, menu title `File->Sidecars->Import` (here ⌘F). Import before editing that picture in PhotoLab: its database wins otherwise. **31 Dec 2026, measured with `tools/svr_photolab_watch.py`: PhotoLab 10.4.1 reads a changed `.dop` at start, on entering the folder and on Import; never by itself in the folder it shows (0 of 5, one left for 12 minutes). On the Mac SpeciesViewer now writes the `.dop` BEFORE it opens the folder (it wrote 5 s after, too late): from another folder the crop is there at once and colours stay (C1-C3); in the same folder Import is still needed (C4, 2 of 2). Asked DxO.** **PhotoLab 10 (30 Dec 2026): the same, automatic import on; Import by hand works. The Editor's orange line now names the step, and install.md recommends the key.** ⚠ DxO says `.dop` files are not compatible between Windows and macOS — to test: a crop made on the Mac, seen in BigBoy's PhotoLab after Export/Import Trip, and back. Also fixed on the way: SpeciesViewer did not see PhotoLab running (process `DXOPhotoLab9`), and Settings said the `.app` was not there. |
| 13 | **Forms narrow and centred on the Mac** (Configure Blog Post: the explanation and the title field in a narrow column in the middle). The native macOS style keeps form fields at their natural size and centres the form; Windows (and Fusion, in dark mode) let them grow and keep the form left. | `gui/form_style.py`, `SpeciesViewer.py` | FIXED, TESTED 2026-12-03: on the Mac, in light mode, a thin style layer gives QFormLayout the Windows answers (fields grow, form and labels left); nothing else of the look changes. All 14 forms. Test `tests/test_form_style.py`. |
| 14 | **HEIC through macOS; the Mac build and libx265.** On the Mac pillow-heif's libheif is linked to libx265 (GPLv2 encoder, licence rule 2), so it cannot be left out of the build without breaking HEIC. Qt's `macheif` plugin (Apple ImageIO) comes with PyQt6. | `utils/heic_read.py`; preview extraction, preview cache, sharpness score | FIXED, TESTED 2026-12-03 (iPhone HEIC): macOS first, pillow-heif as fallback; 2x faster. 2026-12-04: 26 test files (heic.fyi, CC0: 10-bit 4:2:2 camera style, 4:4:4, HDR PQ, P3, all orientations) the same through both; no camera .HIF to be had (the Sony sample link is dead). DECIDED: the Mac package leaves pillow-heif out whole (licence rule 2, its libheif is linked to libx265); macOS is the reader there. Tested in the release app: iPhone HEIC read, grid and Editor. `--internal` still keeps them for own builds. |
| 15 | **Two Quits on the Mac**, both on ⌘Q: macOS's own in the app menu closed the windows one by one in Qt's order, past File ▸ Quit's shutdown (grids flushed first, no question). | `gui/menu.py` `role_for` | FIXED, TESTED 2026-12-04 (a9a1af8): our Quit is the app menu's "Quit SpeciesViewer ⌘Q"; the close question points to ⌘Q. |
| 16 | **No Window menu**; the Dock's window list leaves out dialogs (the AI window). | `gui/mac_window_menu.py` | FIXED, TESTED 2026-12-04 (55b14a0): every open window, Minimize ⌘M, Show All Windows ⌘⌥W (the Dock's App Exposé notification; starting Mission Control did nothing). |
| 17 | **The packaged app named species on the CPU** though the GPU version was ready; and each app's **first** start of a model took long (macOS compiles its own copy per app: 151 s names, 23 s detector) with the bar still at 100 % — looked hung. | `engine/ai_coreml.py` `can_prepare`; `engine/day_measure.py` `slow_note` | FIXED, TESTED 2026-12-04 (ff3b9d4, d20306b): the app uses the GPU version (names 1 s); after 5 s the window says it is getting the model ready, only the first time. 2026-12-04 later: no helper process any more — the first AI run that needs the names prepares the GPU version inside SpeciesViewer (172 s on the new user, the window says so; a preparation cut short is given up, not looped). Works the same from source and packaged; no double compile. |
| 18 | **Spinning ball ~12 s on the first AI…** of a day without places: finding the country read every picture's place from its file on the GUI thread. | `gui/day_ai_dialog.py` `country_sample`; `gui/day_country_dialog.py` | FIXED 2026-12-04 (74ffcc3): at most 24 pictures; when none has a place, AI asks the country once per day (4 recent as buttons). Not Mac-only. |
| 19 | **The 100 % view on the Mac: macOS's own RAW decoder.** LibRaw (Decode Quality "Fast with denoise") took 3.2 s an OM-1 picture, lifted and flattened by auto brightness; it cannot read Nikon High Efficiency NEF. | `gui/fullres.py` `decoder`, `_decode_macos`; `settings/rawsettings.py` | DONE, TESTED 2026-12-04 (c88abd0): Decoder choice on the Mac, macOS by default (`sips`, converted to sRGB — it writes Display P3 otherwise): 0.9 s, close to the camera JPEG, feather detail kept; reads HE NEF; each decoder the other's fallback. |
| 20 | **Cancel during a whole-drive read crashed SpeciesViewer** (new-user test): the capture-date stage did not hear Cancel; the window let go of the running copy and Qt ended the program. The day scan could not be stopped at all. | `batch/sv0ReadSDCard.py`; `gui/sdcard_read.py` | FIXED, TESTED 2026-12-04 (11522b0): Cancel heard between batches; a copy or card AI still running is kept alive, never destroyed; Scan reads "Stop scan" while scanning. Not Mac-only. |
| 21 | **Windows words on the Mac** (audit 2026-12-04): messages said Ctrl+V, "Explorer", "Windows recycle bin"; shown paths had hand-written `\`; the Avibase checklist opened on Windows only; a new trip fell back to `E:\Dropbox\naturedb`. Also: ⌘C/⌘V in a grid showed its message in the log only. | `utils/keynames.py`, `utils/open_path.py` `first_of_group`, `gui/note_flash.py` | FIXED, TESTED 2026-12-04 (72b9df6, 412cd85): ⌘/⇧ key names, Finder selects the picture's file, Trash, the Mac's own separator, checklist opens everywhere, no E: default; a note in the grid's corner. Still Windows words: the reference manual (Ctrl in ch. 01, 10) — his to write. |
| 7 | **Settings "forgotten" after a restart** (master, paths, SmallMaster install). The settings file is named after the computer (`sv_config_<name>.ini`); on a Mac `platform.node()` is the *network* name, which changed from `macbook-pro.home` to `mbp-van-gilbert.home`, so a new empty file was started. | `utils/config.py` `_machine_name()` | FIXED, TESTED 2026-12-03: on the Mac the **Local Hostname** is used (System Settings ▸ General ▸ Sharing; here `MacBoy` → `sv_config_macboy.ini`). Windows unchanged. The settings were copied to the new name; the two old files are left as they were. |
| 6 | **Help ▸ About and Help ▸ Setup Checklist… missing.** macOS moved them into the app menu ("Python") because of their wording. | `gui/menu.py` | FIXED, TESTED 2026-12-03: every menu item keeps its place (`NoRole`). |

## The Mac's role, and the next test

**Decided 2026-12-03:** the full master stays on Windows (BigBoy, `E:\Dropbox\naturedb`).
The Mac becomes a **travel laptop**: it works from a **SmallMaster** made on Windows, and
trips go back and forth with *Export Trip* / *Import Trip*. So what must survive a
different drive letter or operating system is the SmallMaster and the trip transfer — not
the full master.

Checked on paper (2026-12-03):

| Piece | Paths | Verdict |
|---|---|---|
| `smallmaster.zip` (T7 `work/`, 28 Nov) | all 177,065 file rows relative (`/biota/…`) | moves anywhere |
| *Utilities ▸ Install Small Master* | unpacks into the master folder (`~/svdata`); ZIP entries use `/` | fine on the Mac |
| *Trips ▸ Export / Import Trip* | picture folder stored relative to each machine's CurrentPictures; each machine keeps its own master and picture folder | built for this |
| A trip from BigBoy naming `E:/…` as its master | used only when the machine has no master configured, and only if the folder exists | ignored on the Mac |

The full master stores **full** paths in all 172,581 file rows (`tools/svr_fullpath_rows.py`,
2026-12-03). That only matters if the full master itself moves (e.g. to a new SSD); see item 5.

**Round-trip test** — DONE 2026-12-03: 7 pictures changed on the Mac (colours and species), exported to the T7 and imported on BigBoy; everything arrived. Step 5 (`._` files) not checked separately; nothing odd was seen. The steps, for the next time:

1. **Mac:** *Utilities ▸ Install Small Master*, ZIP `T7 Shield/work/smallmaster.zip`. Restart;
   the master database is rebuilt on launch. Check a species in the Biota Browser shows its
   pictures.
2. **BigBoy:** *Trips ▸ Export Trip…* a small trip to the T7; copy its day folders along.
3. **Mac:** *Trips ▸ Import Trip…*; copy the day folders as the import window says. Work one
   day: Read & Summarize, name a species, cull a few pictures.
4. **Mac:** *Trips ▸ Export Trip…* to the T7. **BigBoy:** *Trips ▸ Import Trip…*; the names,
   the culling and the trip's identity (title, dates, banner) must have arrived.
5. **Watch:** the T7 is formatted for Windows, so the Mac leaves `._<name>` shadow files next
   to what it writes there. Card read and the EXIF scan skip dot-files; check BigBoy shows no
   `._` pictures in the day after step 4.

## Not tried yet

Tried 2026-12-03 and working: reading a real SD card with the AI (Eempolder, 384 pictures), DxO PhotoLab 9 (open a day, crops via Sidecars ▸ Import, item 12), publishing to the local website and over SFTP to houtekamer.com (Eempolder, 2 days).

Tried 2026-12-03/04 and working: PhotoLab's export speed (a few seconds, far faster than the
Windows laptop); colours and a crop made on the Mac seen in BigBoy's PhotoLab; a packaged
`.app` (`python tools/svr_build_zip.py --internal`, installed in Applications, kept in the Dock).

New user with the packaged app (2026-12-04, `HOME=~/sv-fresh`): Setup Checklist with all
defaults, local website, ExifTool and PhotoLab found, AI models downloaded, SmallMaster
installed, a card read — fine apart from item 20. Seen in passing: matplotlib builds its font
list on the very first start (a few seconds, once); something asks for the Windows font
Consolas (Qt substitutes it). Yes/No order follows macOS (No left, Yes right): kept.

Tried 2026-12-05 and working: a second Mac → BigBoy export of *2026 najaar* over the T7. The
T7 is full of `._` files, but none reached BigBoy. Colours and crops arrived, including crops made
in Mac PhotoLab without SpeciesViewer (`.dop` and `.xmp` written by PhotoLab 9.15 on the Mac).
Export to a folder of your own on the drive (`T7 Shield/work`) now works (85db4cd).
Two things that looked like faults and were not: BigBoy ran PhotoLab 9.12 (now 9.15, the Mac's
version; keep PhotoLab at one version on every computer — SmallBoy still runs 8, which cannot read
a `.dop` from 9); and three pictures that PhotoLab hid on BigBoy were hidden by a colour-label
filter left on in PhotoLab's image browser (they were Blue).

Still to try: a camera HEIF (.HIF) from Nikon, Canon or Sony (none in `~/code/camerafiles` yet).
