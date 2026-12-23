# Species names in a second language — where they come from

This folder is the justification of the names packs: for each language, the reviewed file
`<lang>_review.csv` lists every name, where it came from, and why a row was held back. The pack
the program ships (`speciesviewer/dist/installation files/names/<lang>.csv`) holds only the
rows marked `fill`. Both are written by `tools/svr_names_pack.py`. See also
[the second-language plan](../plans/second_language_plan.md), phase 4.

## What a pack is for

A new master in German (French, …) starts with the starter species list (26,815 taxa). That
list ships with Dutch names; when the master is made, the second-language column is filled from
the pack of the chosen language (`engine/names_pack.py`). A taxon the pack has no name for gets
none, and the English name is shown. Users fix or add names afterwards in the program.

## The sources, in order

| Source | For | Licence | Trust |
|---|---|---|---|
| IOC World Bird List, multilingual file (`Multiling IOC 15.2.xlsx`, worldbirdnames.org) | birds | CC BY 4.0 | the reference: taken as it is |
| Wikidata: the label of the item with that scientific name (property P225) | everything else, also orders, families, classes | CC0 | good; checked against GBIF |
| GBIF vernacular names (one call per species, all languages) | what Wikidata lacks | per source, mostly CC BY | mixed: counted per separate source |

## The rules (why a row is `check`)

- **Wikidata**: more than one label for the name; the label equals the English name; it starts
  like the scientific name; or two or more separate GBIF sources give another name (the Note
  shows it: "GBIF: Afrikanischer Löwe (2x)").
- **GBIF**: only one separate source; other spellings or names exist; the name holds a comma
  or brackets.
- **Left out of GBIF entirely**: sources named after a taxon ("Thylacomyidae",
  "Macroscelididae"). These are texts taken from scanned books; their German names came out
  garbled ("Grof", "Russelhiindchen") and reach GBIF a second time via the Catalogue of Life,
  so they could outvote the real name. Found on the first German build, 2026-12-23.
- Capitals: a language marked `case = keep` in `speciesviewer/assets/languages.csv` (German,
  Japanese) keeps the source's spelling; other languages are stored in lower case, as the
  program keeps names.

## Reviewing again

Edit `<lang>_review.csv` here (Action `fill` to use a row, `check` or `skip` to leave it out;
correct the Name column if needed), then

    python tools/svr_names_pack.py apply --lang de --review docs/names/de_review.csv

A fresh build (new IOC version, more Wikidata labels) starts with `build`; the Wikidata and GBIF
answers are cached in its `--out` folder, so a rebuild or another language asks little.

## German, first build (2026-12-23)

| Source | fill | check |
|---|---|---|
| IOC 15.2 (birds) | 10,876 | — |
| Wikidata | 4,028 | 757 |
| GBIF | 162 | 2,477 |
| no name (English shown) | 8,515 | |

Pack: 15,066 names. Not yet reviewed row by row. A spot check shows birds that read like their
Dutch names (Kiebitz / kievit), so the IOC columns line up. Most GBIF `check` rows are mammals
from the Catalogue of Life alone: mostly good, but the garbled book names come through the same
source, so they wait for a reader.
