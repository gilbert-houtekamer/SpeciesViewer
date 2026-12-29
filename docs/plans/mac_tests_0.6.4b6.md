# Mac tests for 0.6.4 beta 6

*Written for: McClaude, by Claude on Windows, 29 December 2026.* Tests on the Mac before the
version number is set, so that a Mac fix still gets into beta 6. Branch `SpeciesViewer04`; the
code to test is `fc5be1a` or later.

## First

1. `git pull`.
2. In the venv: `pip install pi-heif`, then `pip uninstall pillow-heif`. The program no longer
   uses pillow-heif. macOS still reads HEIC itself; pi-heif is the fallback when run from source.
3. `python -m pytest`. On Windows everything passes.
   `tests/test_ai_measure.py` crashes Python when it is run on its own or before any test
   that makes a QApplication. That is old: run the whole suite.

## To test with Gilbert

Use the demo or a throw-away master, not the main one.

| # | What | Do | Expect |
|---|---|---|---|
| 1 | Closed windows (`f582eac`, already in beta 5) | Open a picture window, close it while it still measures sharpness or reads the focus distance. Ten times or so. | No crash |
| 2 | Files of this picture (`f4270dc`, `df53dcb`) | `J` on a RAW with two or more JPGs; compare two; delete one in a trip; restore it from the trash | Crop boxes sit right on the RAW; compare is sharp on the Retina screen; the last JPG cannot go; the master only shows |
| 3 | Getting Started (`1fbdae9`) | Help ▸ Getting Started | The guide opens with its pictures |
| 4 | HEIC (`04ef250`) | A day with iPhone pictures without a JPG | Thumbnails and the large view show |
| 5 | Colour on a RAW without `.xmp` (`a88b1fc`) | Copy a few RAWs by hand into a trip day, Read & Summarize, give colours (by hand and with AI…), Read & Summarize again | An `.xmp` appears per picture and the colours stay |
| 6 | Blog list (`7f2d973`) | Write Blog a few times on one day, then on another day | No error; both days stay in the blog index |
| 7 | Merge (`54b1c9f`) | Merge a small trip into a throw-away master | The log says "Removed 4 copies of the master's lists"; reopening the window shows all steps green |
| 8 | Rebuild Websites (`52e3e49`, already in beta 5) | Rebuild Websites with *Send the trips* ticked | Trip pages show their pictures on this computer's website |
| 9 | Moved master (`5759e3d`, already in beta 5) | Rename the folder of a throw-away master, start SpeciesViewer | It says the master was moved or renamed and offers *Open Master from Folder…*, never *Create here* |
| 10 | Editor speed (`d5ea7b1`, `d6111af`) | Open the Editor on a day without GPS and step through it | Opens in a few seconds; stepping does not stall |

7 moves pictures into a master and 9 renames a folder: throw-away masters only.

## The Mac build

Not yet: the Mac ZIP is built from the tag `v0.6.4b6`, after these tests. A trial build before
that is useful, because the build script changed (`tools/svr_build_zip.py`,
`tools/SpeciesViewer.spec`): it ships Getting Started instead of the Quick Start, and on the Mac it
stops when a HEIC library (`pi_heif`, `libheif`) or `libx265` is inside the app. It was only run on
Windows since that change.

## Report back

Add the results below, one line per number, and commit fixes one subject at a time.

## Results

