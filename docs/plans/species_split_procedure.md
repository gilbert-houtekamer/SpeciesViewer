# Splitting a species — procedure

*Written 2026-11-30, after the giraffe split. For developers and agents: this is
one of the easiest things in SpeciesViewer to get half right.*

## What a split is

One species becomes two or more. *Giraffa camelopardalis* (one giraffe) is now
four: northern, reticulated, Masai and southern. Your pictures were filed
under the old name; each must go to the species it **really** shows.

- That is almost always decided by **place**, not by the keyword: the South
  African giraffes are southern, the Tanzanian ones Masai. The same keyword
  ("giraffe", "noordelijke giraffe") was on all of them.
- The old name often **stays a valid species** (*giraffa camelopardalis* is
  now the northern giraffe only). So "remove the old species" is wrong; "move
  the pictures that are not it" is right.
- Bird splits from the species-list conversion are the same problem
  (October 2026: *butorides striata* → *atricapilla* for Oman, Gambia and South
  Africa, while Brazil stayed *striata*). Lists like Gambia's will bring more.

## Where a species lives — everything a split touches

```mermaid
flowchart LR
    LIST["species list<br/>speciescollection.csv<br/><i>names, place in the tree</i>"]
    ALIAS["other names<br/>speciesnames.csv<br/><i>'giraffe' → which?</i>"]
    FOLDER["picture folders<br/>biota/…/&lt;scientific name&gt;/<br/><b>the truth</b>"]
    XMP["sidecars (.xmp)<br/>dc:subject + lr:… keywords"]
    ROWS["picture rows<br/>data_pictures.csv<br/><i>species + names copied in</i>"]
    COUNT["species.csv<br/><i>counters, names copied in</i>"]
    MSITE["master website<br/>web/biota/…"]
    ALBUMS["album sites + blogs"]
    TRIPS["trips under way<br/><i>own keywords, own list copy</i>"]
    FOLDER -->|Refresh — Apply| ROWS
    LIST -->|names, at Apply only| ROWS
    ROWS -->|Recount| COUNT
    ROWS --> MSITE
    ROWS -->|read by date at build| ALBUMS
    ALIAS -.->|resolves keywords of| TRIPS
```

| Place | What it holds | After a split |
|---|---|---|
| `metadata/active/speciescollection.csv` | every species, its Dutch and English name, its parent | the new species must be there, **with both names**, before anything moves |
| `metadata/active/speciesnames.csv` | other names → a scientific name | a general name ("giraffe") that meant the old species now means any of them: point it at all (the reader then refuses it — "two meanings") or remove it |
| `biota/<tree>/<scientific name>/` | the pictures' files (RAW, `.xmp`, `.dop`, JPGs, `-small.jpg`) | **the folder decides the species** — move the files |
| sidecars `.xmp` | keywords: `dc:subject`, and Lightroom's `lr:hierarchicalSubject`, `lr:weightedFlatSubject` | `dc:subject` is what SpeciesViewer reads; the `lr:` fields keep the old name unless changed too, and PhotoLab / Photo Mechanic / Lightroom show them |
| `metadata/active/data_pictures.csv` | per picture `WetSoortNaam`, `NLSoortNaam`, `EngSoortNaam`, `TargetPath` | Refresh — Apply re-files a moved picture and **copies the names from the list at that moment** — names added later do not follow (open point 1) |
| `metadata/active/species.csv` | per species counters and names | Recount Species Counters; names are copies too |
| `web/biota/…` (master site) | one page folder per species | rebuilt pages for the new species; the old species' folder **stays** (no rebuild removes it, here or on the server) |
| albums (`virttrips/<album>/web`) | blog and species pages | an album reads the master **by date** when built, so a rebuild fixes it; its old `metadata/review/<day>` CSVs are leftovers and need nothing |
| trips under way | their own keywords and their own copy of the list | a trip's keyword is its truth until it reaches the master: change it in the trip |

## The procedure

**0. Before you start.** SpeciesViewer closed for the moves. A fresh backup of
the master's CSVs. Know the rule: which pictures become which species, by
country, location or trip.

**1. The new species in the species list.** Add each one (through GBIF) and
give it a **Dutch and an English name** now, in the window "Provide English
and/or Dutch species names" — these are copied onto the pictures in step 3 and
not again afterwards.

**2. Move the files.** For every picture that is not the old species: move all
its files (RAW, `.xmp`, `.dop`, every JPG, `-small.jpg`) from
`…/<old>/` into `…/<new>/` (a sibling folder named exactly the new scientific
name). Decide by place; list the pictures you could not place (no country)
and look at them.

**3. Let the master follow the folders.** Master ▸ Refresh Master Database —
Review… (check the species-change count = the pictures you moved), then
Refresh Master Database — Apply… (it recounts the species counters itself;
Master ▸ Recount Species Counters… does it on its own). A folder naming no
known species makes Apply refuse before it writes.

**4. Other names.** Master ▸ Other Species Names…: every name that pointed at
the old species — keep the ones that still mean it ("noordelijke giraffe"),
give a general one to all the new species or remove it ("giraffe").

**5. Keywords in the sidecars.** Change `dc:subject` and the `lr:` keyword
fields from the old to the new name, or the other programs keep showing the
old one (open point 2).

**6. Websites.** Master ▸ Rebuild Websites… — the master, and every album,
**with the blogs** (that is what fixes a blog that linked to the old page). The
old species' page folder stays on the site; nothing links to it any more.

**7. Trips under way.** In a trip that still uses the old keyword, change it
there before the trip goes to the master; otherwise its pictures arrive under
the old species again.

**8. Check.** Run the check until it says nothing is left:

```
python tools/svr_species_split_check.py "giraffa camelopardalis" \
    --new "giraffa giraffa" --new "giraffa tippelskirchi"
```

It reads everything above and writes nothing: the species list and names
(1), where the pictures are per country and whether their names are current
(2), files left in the old folder and sidecars still naming the old species
(3), other names (4), the master's old page folder and album pages (5), trips
(6). Each line is OK or TO DO, with the menu that fixes it.

## The giraffe split, 2026-11-30 — what was left after doing it by hand

The pictures themselves were right (South Africa → *giraffa giraffa* 112,
Tanzania → *giraffa tippelskirchi* 18). The check found nine things:

- the Dutch names, added to the list (Edit Species List) after the move, are
  not on the 130 picture rows nor in `species.csv` → the Dutch pages show no
  name (open point 1, now fixed);
- 29 southern giraffes have no country — placed by hand, worth one look;
- one `-small.jpg` left in the old folder;
- 5 sidecars still name *giraffa camelopardalis* in their `lr:` keyword fields;
- "giraffe" (English) still points at *giraffa camelopardalis* — a new keyword
  "giraffe" from Tanzania would land there again;
- the master site still has the old species' page folder;
- the Safari (22) and Tanzania (14) album pages still name it — the broken South
  Africa blog.

## Open points

1. **Names did not follow the list — FIXED 2026-11-30.** The Dutch and English
   names are copied onto every picture row and species row, and nothing copied
   them again when the list changed (2,082 pictures in 86 species, mostly the
   October list's new Dutch names). Now Edit Species List offers to update the
   copies of the names you edited (with the count), and
   `tools/svr_species_name_copies.py` (dry run, `--apply` with SpeciesViewer
   closed) repairs the rest. Both go through `engine/species_name_copies.py` →
   `MasterDB.apply_species_names` (only the four name columns, one journal
   entry, never blanks a name). The pages show the new names after a rebuild.
2. **Sidecar keywords** are changed by hand today. Decided: the move must change
   them itself — `dc:subject` and the `lr:` fields, through the shared
   ExifTool with a read-back, and **keeping the qualifiers** ("giraffa
   camelopardalis, juvenile" → "giraffa giraffa, juvenile"; parsed with
   `specieslib.getBirdInfo`, the parser of record).
3. **Ambiguous names are not kept.** Once the keywords are right, each other
   name that pointed at the old species is decided by where its pictures went:
   all to one species → point it there (often a 100 % match); to several →
   remove it; to none → remove it, or keep it when it still names the old
   species. Never "two meanings" as an end state.
4. **The species count and the all-species page.** Refresh — Apply recounts;
   the count and the all-species page on the website (one species more, one
   less) change only with a master rebuild. The procedure must say so, and show
   the count before and after.
5. **The old page folder** on the site is never removed — no issue (decided).

## Master ▸ Split a Species… (one large window, with progress) — BUILT 2026-11-30

Like Clean Up the Master: the steps down the side, each a look first and
applied after an OK, with a progress bar. Code: `gui/species_split_window.py`
on `engine/species_split.py` (the check, pictures by place, the moves as one
undo group via `master_mutate.move_picture_to_species`, Lightroom keyword
fields, name suggestions, the species count). The tool
`tools/svr_species_split_check.py` runs the same check.

Found while building it: a move to a species NEW to the master left the
picture's Dutch and English names empty (the giraffe symptom) — the move now
takes them from the species list.

| Step | What it does |
|---|---|
| 1 What is there now | the old species and the new ones; the check (`svr_species_split_check`) |
| 2 Where each picture goes | a rule per country (or location, or trip); the pictures it cannot place shown to decide by hand |
| 3 Move | files, keywords (qualifiers kept), the names on the rows, Refresh + Recount — verified writes |
| 4 Other names | point 3 above, one decision per name |
| 5 Websites | the master (species pages, all-species page, the count), and the albums step 1 found — with the blogs. Today: a full Rebuild Websites (15 min, upload cached); plan to update only the touched pages: [split_website_update_plan.md](split_website_update_plan.md) |
| 6 Check again | step 1 once more, until only OK |
