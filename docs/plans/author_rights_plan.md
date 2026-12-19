# Author & rights — plan

*19 Dec 2026. Status: built and tested by hand, also in PhotoLab (backlog 2.2, done).*

## Why

There are dozens of IPTC fields (see Photo Mechanic's IPTC template); this
plan adds only the few with a real use. PhotoLab shows *Author* and *Copyright*
as ordinary fields, and Paul fills them in. A licence field makes it clear how
others may use a picture.

## The four fields

All four are standard XMP, so PhotoLab, Lightroom and Photo Mechanic read them
without help.

| In SpeciesViewer | Written as | Also known as |
|---|---|---|
| **Author** | `XMP-dc:Creator` | PhotoLab *Author*, IPTC *Creator*, EXIF *Artist* |
| **Copyright** | `XMP-dc:Rights` | PhotoLab *Copyright*, IPTC *Copyright Notice*, EXIF *Copyright* |
| **Usage terms** | `XMP-xmpRights:UsageTerms` | IPTC *Rights Usage Terms* (the licence in words) |
| **Licence URL** | `XMP-xmpRights:WebStatement` | IPTC *Copyright URL* |

Decided:
- **Author and IPTC Creator are the same field.** Every standard stores them
  in one place, so there is no separate Creator field.
- **The licence uses the two standard IPTC fields** (Usage terms and Licence
  URL). Creative Commons recommends these same two. The PLUS *Licensing* block
  (Image Creators, Licensors) is for stock agencies and is left out.
- **`{year}` in a default** becomes the picture's capture year, so
  "© {year} Name" is right for a 2013 picture too.
- **`{author}`** becomes the picture's author: the one already there (also a
  camera's), else the default author. Settings offers **Automatic: “© year
  author”** (`STANDARD_COPYRIGHT = "© {year} {author}"`). With no author at all
  the copyright is left empty rather than written without a name.

## What a camera already wrote

A camera set up with its owner's name writes EXIF Artist / Copyright into the
RAW. The sidecar recipe (`sidecar_opts`, `-xmp:all<all`) carries those across
as `XMP-tiff:Artist` / `XMP-tiff:Copyright`, not into `dc:creator` /
`dc:rights` (checked on a Sony ARW, 19 Dec). These camera values **count as
set**: a default never covers them. The Editor shows them greyed, marked
*(from the camera)*, and typing over one writes your own value to `dc:*`.

## Where it lives

| Part | Where |
|---|---|
| Fields, defaults, read / write / fill | `engine/picture_rights.py` |
| Settings ▸ Author & rights | `settings/rightssettings.py` (a tab after Cards; config section `[picture_rights]`) |
| Fill on card read | `batch/sv0ReadSDCard.py`, `_fill_author_rights`, right after the sidecars are made |
| Editor section | `gui/large_image_view.py`, *AUTHOR & RIGHTS*, folded below DESCRIPTION |
| Make JPG carries the licence | `gui/preview_extract.py` `_FROM_SIDECAR` (author and copyright were already carried) |
| Manual | `01-file.md` *Author & rights*; `10-viewers.md` *The Editor*; F1 on the tab |

## Rules

- **Fill never overwrites.** A default only goes into a field that is empty in
  the file and has no camera value.
- **Card read fills the sidecar of every RAW it reads**, both the one it
  makes and one carried across from the card. *Fixed 19 Dec:* at first only
  new sidecars were filled, so a card that already had its `.xmp` files (the
  2016-07-25 test read, 243 RAWs) got nothing. A carried sidecar is copied only
  when it is missing at the destination, so filling the copy is safe; the
  card's own `.xmp` is never touched. This does not depend on the "write XMP
  sidecars" box.
- **The pictures themselves (RAW, JPG, HEIC, PNG) are not changed by a card
  read.** A re-read recognises a picture only when it is byte-identical to the
  card (`_already_copied`), so writing into a copied JPG would make the next
  read copy it again. JPG/HEIC/PNG pictures get the fields from the Editor.
  This is a gap for JPG-only users (Paul); closing it needs the copy check to
  allow for our own metadata writes.
- **The Editor writes to the files a place name goes to**
  (`location_targets`): the `.xmp` and the JPG(s), never a RAW or `.dop`. In a
  view-only window (an Album) the fields are shown, not changed.
- **Writes are checked.** A refused write (ExifTool can exit 0 on one) is
  reported in the section in red. A batch fill reads the files back and counts
  what really landed.
- **Read only while unfolded**, so stepping through pictures costs nothing
  while nobody looks at the section. One stay-open ExifTool call per picture.
- **No CSV columns.** The fields live in the sidecars and pictures; nothing in
  the pipeline needs them yet.

## Not now (backlog)

- **3.9** Fill pictures already in the master: a `tools/` utility with a dry
  run first, not in the program.
- **3.10** Copyright on the website: if ever, one footer line, possibly linking
  to a usage page; not per picture.
- More fields, or a separate dialog opened by right-click: only when there is a
  real need.

## Test (by hand)

1. Settings ▸ Author & rights: fill all four, tick *Add these to new pictures…*.
2. Read a card or folder with RAWs (one camera with Artist set, if there is
   one) → open a picture in the Editor, unfold AUTHOR & RIGHTS: defaults filled,
   the camera's name kept and shown greyed.
3. Change a field, step to the next picture and back: the change is kept.
4. *Fill empty from my defaults* on an older picture with empty fields.
5. In PhotoLab, *import sidecars* → *Author* and *Copyright* show the values.
