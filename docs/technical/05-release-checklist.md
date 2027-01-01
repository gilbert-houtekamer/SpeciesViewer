# 5. Release checklist

*The steps for a test version (beta) or a release, in order.* Written 2026-12-19,
from how 0.6.0 to 0.6.4b3 were actually made.

---

## Before you start

- **Releases and test versions.** A test version (`0.6.4b3`) is published on
  GitHub as a **pre-release**: the `releases/latest` link that the README and the
  website use skips it. A release (`0.6.4`) becomes "latest", and `main` moves to it.
- **What GitHub keeps.** Only the current release and the one before it keep a
  release page; that is the way back if a release has a bad bug. Older pages are
  deleted, but **every git tag stays**: it is the GPL record of the source behind
  a download.
- **Nothing is released that has not been tested on a real machine** from the
  built ZIP, not only from source.

## 1. Check camera support in our libraries

New cameras arrive all the time, and three libraries decide whether we can read
their files. Check them before every release, not only when a user reports a
camera.

| Library | What it decides | How to check |
|---|---|---|
| **rawpy** (LibRaw) | The RAW tab's decode on Windows and Linux (on a Mac, Apple decodes) | `pip index versions rawpy`; release notes on [libraw.org](https://www.libraw.org/news) |
| **ExifTool** | Dates, sidecars, the camera's embedded JPEG, every tag we read | the version in `tools/exiftool_pin.json` against [exiftool.org](https://exiftool.org/history.html) |
| **pi-heif** | HEIC/HEIF on Windows and Linux. Never `pillow-heif`: it needs an encoder we may not ship | `pip index versions pi-heif` |

If one is newer:

1. Upgrade it on the build machine. For ExifTool: download the new package,
   test it, and update all three fields in `tools/exiftool_pin.json`
   (`svr_build_zip.py` refuses any other file).
2. Run `python tools/svr_camera_checklist.py` and compare Appendix B
   (`docs/manual/appendix-b-camera-support.md`) with the version in git.
   Commit it when it changed. On a Mac, run it there too: only a Mac fills the
   macOS decode column.
3. Raise the minimum in `requirements.txt` when the new version is what makes a
   camera work.

**Known gaps to look for** (state of 2026-12-19, rawpy 0.28.0 / LibRaw 0.22.2,
which fixed none of them):

- Nikon **High Efficiency** NEF (Z 8, Z 9, Z50II): LibRaw cannot read it.
- **Sony A7 V** ARW: LibRaw cannot read it.
- **A camera newer than LibRaw** may decode without its colour matrix: the RAW
  tab is then sharp but flat (about 20 % less saturated than the camera's JPEG).
  Compare the RAW tab with the Camera JPEG tab on a new body's sample.

In the meantime the RAW tab shows the camera's own JPEG when a RAW cannot be
decoded (`gui/fullres.camera_jpeg_instead`). A Mac decodes the first two through
Apple.

Only put samples in the checklist that may be published: no pre-release or NDA
files, even when they are on the internet.

**The checklist's samples.** The test files live beside the repository in
`../camerafiles` (not in git). Pictures from beta testers are listed in its
`beta_testers.txt`: they are measured, but Appendix B calls them "beta tester
file" and never shows their names.

## 2. Tests and version

1. `python -m pytest`: everything passes.
2. Set the version in `speciesviewer/utils/version.py` (`0.6.4b4` or `0.6.4`).
3. **Run the tests again after the version change**: `test_smoke` checks the
   version's form, and it has rejected a new version once already.
4. Commit: `chore(version): 0.6.4b4, …`.

## 3. Release notes

- **`docs/release_notes.md`**: the running notes, in the program and on the
  site. A section per version, newest first, written for users (plain words, no
  module names).
- **`build/release-notes-<version>.md`**: the text for the GitHub release page.
  For a test version it starts with what testers should do first.

## 4. Build

- **Windows:** `python tools/svr_build_zip.py` → `build/SpeciesViewer-<version>-windows.zip`.
  It contains the pinned ExifTool.
- **Mac:** build on the Mac from the same tag, with `python tools/svr_build_zip.py --sign`
  (signed and checked by Apple; `docs/plans/mac_signing_plan.md`) → `SpeciesViewer-<version>-macos.zip`
  (no ExifTool inside: the read-me sends Mac users to its own installer).
  The lowest macOS is set in `tools/SpeciesViewer.spec` (`LSMinimumSystemVersion`) and named in the
  installation texts. The libraries decide it (OpenCV needs 15.0, Qt 14.4, measured 2026-12-31):
  check it again when one of them is upgraded.
- **Sample pictures:** `SpeciesViewer-sample-pictures.zip`, unchanged unless the
  samples changed.
- **Test the ZIP itself** on a machine where it was not built: unpack, start,
  read a folder of pictures, open the Editor and the RAW tab, and open a HEIC picture.

## 5. Tag and publish

1. Tag the version commit: `git tag -a v0.6.4b4`, then push the branch and the tag.
2. Create the GitHub release as a **draft** from
   `build/release-notes-<version>.md`, with the Windows ZIP and the sample
   pictures (`gh release create … --draft`, ticked as a pre-release for a test
   version).
3. Add the Mac ZIP to the draft, then publish it. That way nobody sees a page
   with one ZIP missing.
4. Delete the release page that is now two versions old (a test version's page
   once the next test version is up). **Keep its tag.**
5. **A release only:** fast-forward `main` to the tag and push it. `main` is
   always exactly the last release.

## 6. Afterwards

1. Set the version back to development (`0.6.4.dev`, or `0.6.5.dev` after a
   release), run the tests, and commit.
2. Tell the testers what changed and what to try.
3. Record what users report in `docs/user_feedback.md`.
