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

Tested by Gilbert on the Mac (M5), 29 December 2026, from source at `1cd10ad`, in the T7 demo
`demo-beta6/SpeciesViewer Demo v2`. Before the tests: pytest found two failures on the Mac,
fixed in 37a25d9 (two master changes in one millisecond shared an undo id) and dd7f1da (a test
too strict about timers); a trial Mac build from 0.6.4.dev passed its HEIC check (159 MB).

1. OK: no crash after closing ten times.
2. OK after two fixes (1ad52dd, retested: the JPG shows in the trash with its picture, Restore works): (a) in the Editor
   opened by a card read, a deleted JPG went to `<day>/.trash`, which no trash window shows: a read
   into a trip now gives the Editor its pictures folder and the JPG goes to the trip's trash of its
   day (`sdcard_read._reads_into_trip`, `image_viewer.picture_files_trash`); Days keep their own
   trash. (b) The trash window showed no image: the Mac's `._` file beside the JPG sorted first
   (`trip_trash.trash_pictures` leaves them out). Colour deletes after a card read: backlog 3.12.
   Also: "Keep a preview of each picture" was remembered; now off each time (f2e386d).
3. OK.
4. OK: HEIC thumbnails and the large view show. The Camera JPEG tab's message ran off the
   view's edge: fixed, e2a2a3e.
5. OK.
6. No error; but the warning "has no blog title of your own yet" only comes when BOTH titles
   are still the placeholder. Type a Dutch title, forget Translate, and the missing English
   title is not noticed (day table, trip board and Write Blog all use the same check).
   His decision: ask in the Write Blog window, before the blog is written, when one language
   was written or changed and the other was not (Edit the … Text / Write the Blog as It Is).
   The warning of the run over all days stays as it is. Tested by him, 1ef3368:
   `utils/trip_config.blog_language_behind`, `gui/trip_process.CreateBlogDialog`,
   `tests/test_blog_language_behind.py`.
7. OK, in his own test demo on the T7 (`demo/`): "Removed 24 working copies (3 MB) that are now
   in the master" and "Removed 4 copies of the master's lists (19 MB)".
8. OK, 24 s (Windows: 36 s).
9. OK: "Your master collection is no longer in this folder … Was it moved or renamed?" with
   *Not now* and *Open Master from Folder…*; no *Create here*.
10. OK, very fast.

All ten done. Mac commits after the tests: 37a25d9, dd7f1da, 1ef3368, f2e386d, 1ad52dd, 4d06535,
e2a2a3e (all pushed). From the Mac side, beta 6 can get its version number; the Mac ZIP is built
from the tag.
