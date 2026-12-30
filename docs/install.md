# Installing SpeciesViewer

## Windows — the download

1. Download `SpeciesViewer-<version>-windows.zip` from the
   [latest release](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/latest).
   Windows may warn "Windows protected your PC" when you start it: SpeciesViewer has no paid
   code-signing certificate. Click *More info*, then *Run anyway*.
2. Unpack it to any folder, for example `C:\Programs\SpeciesViewer`. Keep the folder together:
   the program needs the files beside it.
3. Start `SpeciesViewer.exe`.

ExifTool, which SpeciesViewer uses to read and write picture metadata, is included. Nothing is
written to the program folder; your settings go to `%LOCALAPPDATA%\SpeciesViewer`.

**Optional: the AI models.** For culling advice and species suggestions (the AI… button in
culling and the Sharpness tab of the Editor), download the AI models once with
*File ▸ Settings ▸ AI Models…*: about 2.3 GB, into `%LOCALAPPDATA%\SpeciesViewer\ai`. A broken
download carries on where it stopped. After that the AI works without internet. Without the
models everything else works as before.

To update, unpack the new ZIP over the old folder or next to it. Your settings stay where
they are.

To remove SpeciesViewer, delete the program folder. To remove your settings too, delete
`%LOCALAPPDATA%\SpeciesViewer`. Your pictures and your master collection are never inside
either folder.

## Mac — the download

For a Mac with Apple silicon (M1 or later). The same steps are in `Read me first.txt` inside
the download.

1. **Install ExifTool first.** On the Mac it is not included. From
   [exiftool.org](https://exiftool.org) choose the **MacOS Package**
   (`ExifTool-<version>.pkg`), not the *Perl distribution*; double-click it and follow the
   installer.
2. Download `SpeciesViewer-<version>-macos.zip` from the
   [latest release](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/latest) and
   double-click it to unpack. Drag `SpeciesViewer.app` into your **Applications** folder; do not
   start it from Downloads.
3. Double-click SpeciesViewer in Applications. The first time the Mac says *"SpeciesViewer" Not
   Opened — Apple could not verify it is free of malware*: SpeciesViewer is free software from a
   single author and is not registered with Apple. Click **Done** (not *Move to Trash*), open
   **System Settings ▸ Privacy & Security**, scroll down to *Security* and click
   **Open Anyway**; the Mac asks once more — **Open Anyway** and your Mac's password. After
   that it starts with a normal double-click (once again after each update).

Your settings go to `~/Library/Application Support/SpeciesViewer`, never inside the app. Make
your master collection in your home folder or on an external drive, not in Documents or on the
Desktop: on many Macs those are kept in iCloud, and a master is too big for that.

The AI models are optional, as on Windows: *File ▸ Settings ▸ AI Models…*. On a Mac the AI
runs on the Mac's own graphics.

**With DxO PhotoLab: give *Import* a key (recommended).** PhotoLab on the Mac does not notice a
crop or exposure made in SpeciesViewer while it shows that folder; *File ▸ Sidecars ▸ Import* in
PhotoLab reads it. You will use it often, so give it a key, for example ⌘F:

1. Open **System Settings ▸ Keyboard ▸ Keyboard Shortcuts… ▸ App Shortcuts** and click **+**.
2. *Application*: your PhotoLab. *Menu title*: `File->Sidecars->Import`, exactly so. *Keyboard
   shortcut*: press ⌘F. Click **Done**.

The key belongs to that one version: set it again when you install a newer PhotoLab.

To update, drag the new `SpeciesViewer.app` into Applications and choose *Replace*. To remove
SpeciesViewer, move the app to the Trash; to remove your settings too, delete
`~/Library/Application Support/SpeciesViewer`.

## macOS and Linux — from source

SpeciesViewer is Python with Qt, both of which run on macOS and Linux. It is developed on
Windows and on a Mac; Linux has not been tried, so expect rough edges there — and reports of
what does or does not work are very welcome.

You need:

- **Python 3.12** — on macOS from [python.org](https://www.python.org/downloads/) or Homebrew
  (`brew install python@3.12`).
- **ExifTool** — on macOS `brew install exiftool`; on Debian/Ubuntu
  `sudo apt install libimage-exiftool-perl`.
- **git**, to fetch the source.

Then, in a terminal:

```sh
git clone https://github.com/gilbert-houtekamer/SpeciesViewer.git
cd SpeciesViewer
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python speciesviewer/SpeciesViewer.py
```

Settings go to `~/Library/Application Support/SpeciesViewer` on macOS and to
`~/.local/share/SpeciesViewer` on Linux.

To update: `git pull`, then `pip install -r requirements.txt` again in case something new is
needed.

## Windows — from source

The same as above, with Python 3.12 from [python.org](https://www.python.org/downloads/)
(not the Microsoft Store version) and ExifTool from [exiftool.org](https://exiftool.org) on
your `PATH`:

```bat
git clone https://github.com/gilbert-houtekamer/SpeciesViewer.git
cd SpeciesViewer
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python speciesviewer\SpeciesViewer.py
```

## First start

SpeciesViewer opens with **Help ▸ Setup Checklist** when there is nothing set up yet. Follow it
from the top:

1. **Create a master collection** (Master ▸ Masters) — the folder where your best pictures of
   every species will live. Choose a disk with room to grow.
2. **Add pictures** — from a memory card or a folder of a day's pictures — and name the
   species.
3. **Trips, albums and a website** are optional; the checklist shows what each one needs when
   you get there.
