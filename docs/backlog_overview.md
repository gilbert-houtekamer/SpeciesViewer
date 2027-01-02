    # Backlog overview — what is still open

*Made 27 Oct 2026 from `SpeciesViewer_Backlog.html` (ch. 1–24), checked against the code
on SpeciesViewer04; completed items removed 19 Nov 2026. The HTML stays the full record;
this is the short list to choose from. Item numbers are kept, so old references still fit.*

Size: **S** = an hour or two · **M** = a day · **L** = several days or a design decision first.

**Closed on 2 January 2027: kept as an archive, no longer updated.** What is still open moved to one new list,
which Gilbert keeps outside GitHub. Wishes from users go to GitHub Issues.

---

## 1. Found while writing the manual (19 Nov)

Writing the manual means describing the program as a user meets it; these are the places
where the description came out awkward. None loses data; each makes the program harder
to understand than it needs to be.

| # | What | Size |
|---|------|------|
| 1.18 | **DONE 18 Dec** (F1 in every window; on a Mac the open manual tab in Safari/Chrome is reused). **Help in every window.** A *Help* button (or F1) that opens the manual at the section for that window. Builds on Help ▸ Reference Manual (done 21 Nov). | M |
| 1.20 | **Sex / age / plumage is weak.** Fine for most birds, but no age classes for large birds (1st–4th year) and nothing for insects (larva, pupa, adult…). Settle the vocabulary per group, then document it. | M |
| 1.24 | **DONE 8 Dec:** links to the technical manual, the settings inventory and the source code are gone; code pointers stay as `<!-- -->` notes in the .md, which the builder leaves out. **Dead links in the shipped manual.** Help ▸ Reference Manual opens the copy shipped with the program, but its few links into the technical manual (`docs/technical/`) go nowhere there, because the technical manual is not shipped. Either point them to the online copy (GitHub) or leave them out of the built page. | S |
| 1.25 | **7 species lost their pictures before July, and nobody knows how** (investigated 21 Nov). The master list has 11 species with 0 pictures, all names from the shipped starter list. **4 are explained:** old names of split species, their pictures re-filed in Oct to the new name (*Rallus longirostris* 70 → *R. obsoletus*, *Cecropis daurica* 50 → *C. rufula*, *Cistothorus platensis* 6 → *C. stellaris*, *Gymnopithys leucaspis* 7 → *G. bicolor*). **7 are not:** sheep *Ovis aries* (5), red junglefowl *Gallus gallus* (3), Spanish imperial eagle *Aquila adalberti* (3), marsh owl *Asio capensis* (5), yellow canary *Crithagra flaviventris* (2), *Empis opaca* (6), *Sympetrum meridionale* (2) — (n) = the count they claimed until the recount. No master picture list since July (13 Jul, 24 Jul, 24 Sep backups), no current trip and no folder on disk holds them. Deleted before July when deletes did not lower counters — or lost (ghost-row incident?). Older backups or retired trips might tell. Keep the rows: they carry the Dutch and English names. | S |
| 1.26 | **DONE 29 Nov:** logged + short message, the program keeps running (not while starting up). **A programming error closes SpeciesViewer without a word** (found 22 Nov). When something goes wrong inside a button, menu or key handler, PyQt6 ends the whole program on the spot — no message, nothing in the log, possibly halfway through an action. Twice today during development. Catch such errors in one place: write the full error to the log, show a short message ("Something went wrong in …; the details are in the log"), and keep the program running. | S |

## 2. Built, waiting for a live test

| # | What | Size |
|---|------|------|
| 2.1 | **DONE 29 Nov** (4b9e889: import now also merges names into the master). **Local names** — the laptop → BigBoy round trip (ch. 6). | S |
| 2.2 | **DONE 19 Dec** (tested by hand, also in PhotoLab). **Author & rights** (`docs/plans/author_rights_plan.md`). Settings ▸ Author & rights (author, copyright with `{year}`, usage terms, licence URL; fill new pictures on card read) and the Editor's folded AUTHOR & RIGHTS section with *Fill empty from my defaults*. Test: a card read with the box ticked, then PhotoLab shows Author/Copyright after *import sidecars*. | S |

## 3. Small features (S–M)

| # | What | Chapter |
|---|------|---------|
| 3.4 | **AVI lists: choose the sheet** of a workbook with several sheets. *Skipped for now (15 Nov).* | 9 |
| 3.6 | Filter a viewer by camera (wishlist; typing `img` in Find file works today). *Skipped for now (15 Nov).* | 9 |
| 3.7 | **DONE 18 Dec** (AI…: *Name N* on each species row, or N; names only, also a name not in your list yet, never over a species already set; Undo the last accept puts it back). **Accept the AI's name for a species in one step** (8 Dec, from the Quick Start). Now: select the pictures, *Set species…*, click the suggestion, *Commit*. One button or key on the species row in the AI table would do it, without the dialog; Undo puts it back. | 1 |
| 3.8 | **DONE 11 Dec** (19f9929, shipped in beta 1; closed 19 Dec). **Show the AI's English names in lower case** (11 Dec). Your own names are stored in lower case (*pygmy cormorant*); a species not in your list shows the AI's own name, which usually starts with a capital (*Pygmy cormorant*), so one list mixes both. Display only: a click passes only the scientific name, so nothing else changes. | 1 |
| 3.9 | **Fill author & rights in pictures already in the master** (19 Dec, idea only). Not in the program: a `tools/` utility with a dry run first, the same fill-only rule as a card read (never replaces a value, also not one the camera wrote). Only when the need is real. | 3 |
| 3.10 | **Copyright on the website** (19 Dec, idea only). If ever: one line in the site footer (not per picture), possibly a link to a page with the usage terms. | 7 |
| 3.11 | **The files of one picture** (DONE 29 Dec, f4270dc; plan: `docs/plans/files_of_one_picture_plan.md`). A picture is one RAW with its sidecars and its JPGs, and the viewers show it as one thumbnail — on purpose. Some users will want to see all JPGs of a picture (PhotoLab exports, Make JPG, the camera's own JPG) and remove the ones they no longer need. Idea: right-click ▸ *Files of this picture…* (with a key) opens a small window listing the RAW, the sidecars and each JPG with a thumbnail, size, date, who made it, and which one the website uses; open two side by side; *Delete this JPG* → `.trash`, never the RAW, never the website JPG unless another is chosen first. The grid stays one picture. Comparing the RAW with the crop stays in the Editor. A bulk version could follow in Clean Up the Master (pictures with more than one JPG). | 3 |
| 3.12 | **DONE 30 Dec** (also for trips with their own day-folder names). **Colour deletes after a card read go to a trash no window shows** (Mac test of beta 6, 29 Dec). The Editor that a card read opens puts blue/purple deletes in `.trash` beside the pictures: inside the day for a one-day read, in the trip's pictures folder for a longer one. The trip's *Trash* window looks in `.trash/<day>/` only, so it shows none of them. Nothing is lost (the RAW backup and *Empty a card* find them). Fix like *Files of this picture* (fixed 29 Dec): a read into a trip puts each picture in the trash of its own day. A read of several days can be reviewed one day at a time. Days outside a trip keep their own trash. | S |
| 3.13 | **Mac: a crop in PhotoLab without ⌘F** (31 Dec, idea only). PhotoLab on the Mac does not notice a changed `.dop` in the folder it already shows. Opening a picture from another folder and then yours makes it read the crop; tested by hand, it works, but it is slow and ugly to watch. *PL, then ⌘F* is reliable and in the manual. First wait for DxO's answer: a check when a picture is opened would solve it. **Second route** (2 Jan, not tried): let SpeciesViewer choose *File ▸ Sidecars ▸ Import* in PhotoLab itself, through the Mac's accessibility control (System Events). The user must allow this once in System Settings; to test: does Import act on the right picture, and how do we know PhotoLab is ready? The idea comes from Dan on the DxO forum, who works PhotoLab's sliders on Windows through UI Automation (https://forum.dxo.com/t/photo-lab-editor-controller-app-windows/56958); his code is to come on GitHub. | 10 |

## 4. Bigger features and decisions (L)

| # | What | Chapter |
|---|------|---------|
| 4.11 | **Correct the Time… for days already read** (22 Dec). The camera-clock warning only helps during a card read; a day read with the camera on another zone (2026 najaar: Brazil time in the Netherlands) keeps the wrong time. Day-level, before → after, sidecars only, frozen days refused. Check first that everything reads the time from the sidecar; midnight moves pictures to another day. Details: backlog HTML ch. 17. | 17 |
| 4.1 | **Decide how capture time is stored** — A (camera's own, today), B (normalise to local), C (add a UTC column). Touches sidecars, data_files, website and master; the backlog leans to C. | 17 |
| 4.4 | **DONE 29 Nov** (Master ▸ Get Wikipedia Texts…; shows after the next website build). **Wikipedia on the species page** — the English article's opening paragraph (CC BY-SA credit + link), range map, IUCN status, Observation.org link; English only (the pages are the same in both languages, Dutch articles are mostly one-line stubs). Fetched by its own step into a local store, never during a build; maps downloaded so the site works offline. **Trial 29 Nov** (`tools/svr_wiki_trial.py`, Brazil 2026, 327 species): English text 326, range map 292, IUCN 301, Observation.org 229. Approach agreed 29 Nov. | 6 |
| 4.5 | **Aliases elsewhere** — reading a tour operator's list, the waarneming.nl import, search by a remembered name. | 6 |
| 4.6 | **DONE, in 0.6.4 beta 6.** **Another language *instead of* Dutch** — English stays; the second language becomes the user's own (French, German, …), so the program suits every user. Design together with the species list (ch. 6). | 24 |
| 4.8 | **Complexes, defined in SV** — species a photo can't separate, with their own Dutch and English names and members. Parked until a real case; needs a short design first (phase 5 of `docs/plans/uncertain_ids_plan.md`). | 6 |
| 4.9 | **SQLite as the working store, CSVs as the record** — keep a transaction log of changes instead of rewriting the master CSVs on every edit. To discuss after the manual review; it touches the "CSVs are canonical" rule and the backup/restore story. | — |
| 4.10 | **Newer animal finder: MegaDetector V6, Apache variant** (11 Dec, idea only). *MDV6-apa-rtdetr-c*: Apache-2.0, ~7× smaller than our v5a, 81% animal recall. Most other V6 models are AGPL — avoid. Needs our own ONNX conversion, a DirectML/CoreML check, and a box comparison with v5a on our pictures (`tools/svr_box_agreement.py`) before any switch. | 1 |

## 5. Refactors

| # | What | Size |
|---|------|------|
| 5.2 | Mac: the default PhotoLab path is a Windows `.exe`; `projectlib.py` lowercases whole paths for website output (wrong on a case-sensitive disk); relativise the master's stored paths. | M — waits for a Mac |
| 5.3 | `rating_editor.py` (4,756) and `map_view.py` (3,264) — leave unless working in them hurts. | watch only |

## 6. Documentation

- **Manual v2** — your review (chapters 5–10 never reviewed); `GH:` notes, then `tools/svr_manual_build.py --feedback`.
- **Capabilities Added**: still no write-up for ch. 17–22.
- **The intro page of the website ("Biota: what is it?") needs rewriting** (23 Dec). It no longer says
  what you want it to say, and what it should become is open. At least it should mention SpeciesViewer,
  the program that made the site. It is the one page kept as a full copy per language
  (`HTMLtemplates/intro-nl.html`, `intro-en.html`), so a new text also means new copies for other languages. **M**
- **DONE 19 Dec: Release checklist** — technical manual chapter 5 (`docs/technical/05-release-checklist.md`).
  Before every test version or release: check rawpy (LibRaw), ExifTool and pi-heif for camera
  support, rerun the camera checklist (Appendix B), then tests, notes, builds, publish. Known gaps
  today: Nikon High Efficiency NEF and the Sony A7 V do not decode on Windows (the RAW tab shows the
  camera's JPEG instead); rawpy 0.28 did not help.

## 7. Species names that went out of date (collected 29 Nov)

The main master was converted to the new species list on 17 Oct (ch. 6). Trips, albums and
outside lists still carry old names here and there. **Parked on purpose:** functionality and
bugs come first; this is the place to drop each new case as it turns up, so they can be done
together in one sweep later.

| # | What | Size |
|---|------|------|
| 7.1 | **Old trips on the old list** — e.g. Gambia and South Africa. Reset Trip gives a trip the new list; a trip still on the old one cannot publish into the converted master. | M |
| 7.2 | **Albums with old names** — most albums probably; their pages and blogs show names the master no longer uses. Check per album, then rebuild its site. | M |
| 7.3 | **AFTER release 0.6.4** (30 Dec: exact and renamed names already match, and a name you do not have is marked and needs its own tick). **The AI's lists use their own names** — eBird's (birds) and iNaturalist's (others) names can differ from the master's after a split or lump. Seen 29 Nov: the AI says *southern giraffe* (0 days in the master, no Dutch name) on a ZA day; the master may file giraffes under another name. Accepting such a name could start a new species beside the existing one. Map AI names through the alias table before showing them. | M |
| 7.4 | **Names the checker cannot settle** (`tools/svr_trip_names_check.py`, 28 Nov): 6 "two meanings" — one old name now covers two species (black-eared wheatear, blonde tapuit, common chaffinch, intermediate egret) — and 6 "contested" split names. Decide per name, by place. | S |
| 7.5 | **Splits still to re-file in the master** — 58 split names exist; only 6 were re-filed (21 Oct). Re-file the others as soon as pictures use them (folder move + Refresh + Recount). | S each |
| 7.6 | **Subspecies, step 2** — still open since the conversion. | M |
| 7.7 | **Links from blogs and trip pages** to species pages that moved — planned as an automatic upgrade, low priority. | M |
| 7.8 | **Brazil's house wrens filed as *Troglodytes aedon*** (northern house wren) — South American birds are now *T. musculus* (southern house wren). Seen 29 Nov on the published Brazil 2026 page (Aymara, Poconé). | S |
| 7.9 | **One species, two spellings in the AI's names** (observation, 11 Dec — leave it). BioCLIP's list holds *Microcarbo pygmaeus* (eBird's spelling) and *M. pygmeus* (IOC/BirdLife), both "Pygmy cormorant"; in *AI: name a part* ▸ *Among everything the AI knows* the AI split its answer 69 % / 31 % over the two. The country lists hold one spelling, so only the open list shows it. Merging by English name is not safe (~2,800 groups of different species share an English name within a genus, e.g. "leech"). | — |

## 8. Found while building the demo master (19 Dec)

| # | What | Size |
|---|------|------|
| 8.1 | **DONE 29 Dec** (38c040b; also the blog title of a single day). **Days without a blog are only reported at the last moment.** The demo trips' days had no `blog.ini`; the bulk run (all steps) went through without a word, and the problem surfaced only when the trip was moved into an album (*nothing to carry over*), when the trip's blog could no longer be recreated. Warn in the bulk run, and in the trip's readiness check, when a day has no blog text or only the placeholder ("Nederlandse Titel" / "English title"). | S |
| 8.2 | **SOLVED 21 Dec** (the new picture did reach the website; the browser showed its saved copy. 7a9d685: the local website now tells the browser to ask again, and a.o. cd588ea: re-retiring a trip replaces the album's default picture). **Changing an album's cover picture does not update its website.** The change itself is smooth, but the published site keeps the old picture until the site is rebuilt by hand, which is easy to forget. Either rebuild the affected page(s) after the change, or mark the site as out of date and say so. Wider question: which album edits leave the website stale, and should each say "website needs updating"? | S–M |
| 8.3 | **A JPG on its own shows no species, colour or stars** (found 20 Dec, small demo set on the Mac). The day's picture grid reads these only from a sidecar `.xmp`; only HEIC and PNG are read from inside the file (`utils/raw_extensions.py`, `SELF_DESCRIBING`). A folder of finished JPGs without RAWs or sidecars (Paul's way of working) therefore shows blank names, although PhotoLab, Lightroom and DxO put name, colour, stars and GPS inside the JPG. Proposal: a JPG with no RAW and no sidecar in its picture group describes itself, like HEIC. Decide first: a colour or name change is then written INTO the JPG, which for such a user is the original. The demo set works around it by shipping the master's sidecar beside each JPG (`tools/svr_demo_small.py`). | M–L |
| 8.4 | **Low priority. Say WHY the AI names another species.** The tag now reads "your name · AI: its name" (20 Dec). The differences are of different kinds: a subspecies against its main species (yellow-billed kite / black kite), a possible split, a look-alike, or a real mistake on either side. The app could tell the kind and suggest a standard answer ("same species, other subspecies — keep yours"). The decision stays a human call; this only helps to judge, and is good for learning what the AI can and cannot do. | M |
| 8.5 | **BUILT 30 Dec, waiting for a look** (plain texts for all waits; a wait window where the website or many pictures are involved; six Firefly drawings that lay unused). **Word a long wait kindly** (idea from the DxO PhotoLab 10 installer, 21 Dec: *"Optimizing AI models, please wait"*: it was a long wait, but it read as care, not as a delay). Look at our own long waits, the first AI start above all, and say what is being done for the user rather than "loading…". | S |
| 8.6 | **A few optional questions at first start** (also from the PhotoLab 10 trial, 21 Dec: it asks a few questions before the trial starts, all skippable). For us, e.g.: which camera(s), RAW or JPG only, do you use PhotoLab or Lightroom, cards or folders, website yes/no. The answers set sensible defaults and point to the right part of the Quick Start. Optional, and never in the way of a first look. | M |

---

*Done and removed 19 Nov: 1.1–1.5 (wrong coordinates, trip dates vs days, Read-Card
re-centre, master sidecar colours, XMP repair tool retired), 2.2–2.3 (Overview parity,
🛰️ row action), 3.1–3.2 (Local name… in the Species Editor, "all N files are here"),
4.3 (album Count Species), 4.7 (uncertain identifications), 5.1 (`trip_process.py` split).
Removed 29 Nov: 4.2 (Create JPG size for a RAW — already decided 24 Sep, b248522: one rule for every format, longest edge over 3200 → 2000 after the crop). Since then also: free-space check before Freeze (d29f030), unreadable `.hif/.pef/.srw`
named on card read and blocking Empty a Card (927bad7), manual v2 (b30b9aa).*
