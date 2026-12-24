# Second language: any language in the place of Dutch

**Status:** phase 1 built 2026-12-23 (see its section). Decisions in §2 answered on 2026-12-23, except D4
(open until phase 6). Work happens on its own branch, `SecondLanguage`, so it stays apart from
the support work on `SpeciesViewer04`.

## 1. The idea in one paragraph

SpeciesViewer has two languages for content: English, plus one more, and that other one has always
been Dutch. The program window stays English. What changes is what fills the Dutch slot: the
species names, the trip and album texts, the translated descriptions, and the second half of the
website. A master chooses its second language once (`nl` stays the default, so nothing changes for
an existing master). That covers German, French, Spanish, Portuguese and Italian with little more
than tables. Japanese needs a few more fixes. Korean and Arabic are not feasible for now (the IOC
list has few names in them), and an Arabic website (right-to-left) would be a project of its own.
There is also an "English only" choice, with no second language at all.

What the survey found (numbers from `speciesviewer/`, 23 Dec 2026):

| What | Where | Size |
|---|---|---|
| `'nl'` as a string literal | 57 files; websupport 39, translatelib 12, name_profile 10 | ~220 |
| `_nl` names (`title_nl`, `message_nl`, `titel_nl`, `sci_nl`…) | trip/blog/album dialogs, ini, blog_admin.csv | ~180 |
| `DutchName` column (species collection, species.csv) | 25 files | ~100 |
| `NLSoortNaam` column (data_pictures.csv) | 22 files | ~50 |
| `dutch_dict` (typed name → species) | speciesclassification + 6 files | ~20 |
| `"Dutch"` on screen (labels, tooltips, hints) | gui/, settings/ | ~70 strings |
| `for language in ('nl','en')` loops | sv1, sv5, sv7, svv4, svMasterRebuildWeb, regenerate_species, trip_site_send | 11 |
| `if language == 'nl'` branches holding Dutch text | websupport 32, projectlib 4, bloglib 2, webwiki 1, webmap 1 | ~40 |
| Website templates in `-en` / `-nl` pairs | HTMLtemplates/ | 10 pairs, 1350 lines on the nl side |
| `.capitalize()` on names | everywhere names are printed | 101 |
| "Dutch" in the manuals | docs/manual, technical, README | 17 files, ~35 mentions |

Your reading holds: almost every test for `'nl'` really means "the other language", and the
data already has one slot for it. The difficult parts are not the code branches. They are:
**(a) the names themselves** (a new language needs a names list), **(b) the translation memory**,
which assumes only two languages exist, **(c) the website templates**, which hold Dutch prose, and
**(d) German capital letters**, because every name goes through `.capitalize()`.

## 2. Decisions (answered 2026-12-23)

| # | Question | Decision | Why |
|---|---|---|---|
| D1 | Where is the second language set: per master, or once per machine? | **Per master**, in its own small file in the master's collection folder, `speciesviewer-language.ini` (it goes with the master's folder; see §3 for why not the export file). Trips and albums take it from their master. | The names in `DutchName` belong to the master. Two masters on one machine (yours in Dutch, a demo master in German) must both work. |
| D2 | One extra slot, or a column for every language? | **One slot.** | The data already has one slot. More columns means every CSV, dialog and page grows. If more languages are ever needed, they can be added later as alias rows (`speciesnames.csv` already has a `Language` column). |
| D3 | Rename `DutchName`, `NLSoortNaam`, `title_nl` … in the data? | **No.** The column and key names stay; they now mean "second-language name". In code, the slot gets one constant and one function (see §3). | Frozen CSVs are re-headed by position, trip exports, old ZIPs and every published site use these names. Renaming them risks data for no gain to the user. |
| D4 | Website texts: one template copy per language, or one template plus a word list per language? | **Word list + copies** (decided 2026-12-23): one template with words per language; a page that is mostly prose (the intro) keeps a full copy per language, and any page can be overridden by a copy. Was: Concern raised: sentence order differs between languages. See the answer to that below this table. | Copies are safe but multiply maintenance (70 files for seven languages). A word list is one file per language, but it must not force English word order. |
| D5 | Offer "English only" (no second language)? | **Yes, but not first.** In Europe most users want their own language plus English; "English only" is mainly for American users (who may want Spanish as the second language instead). Built as phase 3 because it is small and falls out of phase 1. | — |
| D6 | Can a master change its second language later? | **No.** The language is chosen **before the master is created** (part of the Create Master steps). Changing it later is very unlikely to be needed, so no tool is built now. If the need ever comes, it goes to the backlog as a dry run → review → apply tool. | A changed language would leave stale pages on the server and mixed names in frozen trips. |
| D7 | First languages to support | **German, French, Spanish, Italian, Portuguese (Brazilian), and Japanese.** Korean and Arabic: **not feasible** for now. In IOC 15.2 everything after Ukrainian in the column order (which includes Korean and Arabic) is mostly empty. | Spanish: see the note below this table. |
| D8 | Is English always the first language? | **Yes**, because the window is English. | Supporting "German + French without English" would touch every `'en'` as well. Out of scope. |
| D9 | Page file names on a German site: `turdus merula-de.html`, or keep `-nl.html`? | **`-de.html`** (decided 2026-12-23), done in phase 6 with the templates. | The suffix is written in ~300 places (123 in the templates, 124 literals, 54 built from the language). For a Dutch master nothing changes either way. Keeping `-nl` saves about a session, but a German visitor would see "-nl" in every address. |

**D4 and word order.** In a word list, each entry is a **whole sentence or heading with named
gaps**, never a word to glue onto others. For example:

```ini
; words/en.ini                          ; words/de.ini
[blogindex]                             [blogindex]
title = Trip blogs from: {trip}         title = Reiseblogs von {trip}
photos = {n} photos                     photos = {n} Fotos
seen_at = {species} at {place}          seen_at = {species} bei {place}
```

Each language then puts `{trip}` or `{n}` wherever its grammar wants. The remaining risk is a
sentence that today is pieced together in Python, for example `name + " bij " + place` in
websupport (line ~1133). Those places must become one sentence with gaps, and that rewrite is where
mistakes could happen. Two safety nets: the golden test (§7), and a **fallback**. If
`blogindex-de.html` exists as a full template, it wins over template + word list. A language that
does not fit the word list can still have its own copies.

**Spanish is not the same everywhere.** Bird names differ between Spain, Mexico, Argentina and
others, sometimes a lot. IOC has **one** Spanish column, so that is the standard. eBird has regional
Spanish lists (Spain, Mexico, Argentina, Chile and others, as far as I know), which a later version
could offer as a choice. A user who knows the local name can already add it with *Local name…*
(the alias table), so nothing is lost meanwhile.

## 3. The core: one language slot, named once

Module `utils/languages.py` (built in phase 1). **ONE JOB:** say which language fills the second
slot and everything about that language.

```python
EN, L2 = "en", "nl"             # L2 is the NAME of the slot in data and code (never changes)

second(master_dir=None) -> str  # the real code: "nl", "de", "ja" … or "" = English only
site_languages() -> list        # the SLOT languages content is made in: ["nl", "en"] or ["en"]
code(lang) -> str               # slot → real: code("nl") == "de" in a German master
info(code) -> Language          # one row of the table below
language_name(code) -> str      # "German" — for the window (which stays English)
write_setting(master_dir, code) # for a NEW master only
```

A table of languages (a CSV in `assets/`, so a language can be added without code):

| code | name | native | GBIF (639-3) | IOC column | eBird locale | Wikipedia | MyMemory | script | rtl | case | min letters |
|---|---|---|---|---|---|---|---|---|---|---|---|
| nl | Dutch | Nederlands | nld | Dutch | nl | nl | nl-NL | latin | no | lower | 3 |
| de | German | Deutsch | deu | German | de | de | de-DE | latin | no | **keep** | 3 |
| fr | French | Français | fra | French | fr | fr | fr-FR | latin | no | lower | 3 |
| es | Spanish | Español | spa | Spanish | es | es | es-ES | latin | no | lower | 3 |
| it | Italian | Italiano | ita | Italian | it | it | it-IT | latin | no | lower | 3 |
| pt | Portuguese (Brazil) | Português | por | Portuguese (Lusophone) ¹ | pt_BR | pt | pt-BR | latin | no | lower | 3 |
| ja | Japanese | 日本語 | jpn | Japanese | ja | ja | ja-JP | cjk | no | keep | **1** |

¹ IOC 15.2 has "Portuguese (Lusophone)" and "Portuguese (Portuguese)". Lusophone should be the
Brazilian usage. Check that with a few Brazil birds you know before building the pack (for example
*Turdus rufiventris*, sabiá-laranjeira).

IOC 15.2 has more columns that are well filled (Catalan, Chinese, Croatian, Czech, Danish,
Esperanto, Finnish, Lithuanian, Norwegian, Polish, Russian, Serbian, Slovak, Swedish, Turkish,
Ukrainian). Any of them can be added later as one row in this table plus a names pack. The columns
after Ukrainian (Afrikaans … Thai, including Korean and Arabic) are mostly empty.

**The setting** is `<collection>/speciesviewer-language.ini` → `[language] second = nl` (`none` =
English only). A missing file means `nl`, so your master and every existing trip read exactly as
today. It is a file of its own, not a section of `speciesviewer-master.ini`. Export rewrites that
file completely, and a master that has never been exported has none. Open from Folder treats a
present file as the full description of the folders, so a partial one written at creation would
break its fallback. A trip opened on its own (laptop, export ZIP) gets the code in `trip.ini`. That
comes with the trip export work (phase 8).

**The rule for code (revised 2026-12-23, phase 1).** The first idea was to replace every `'nl'` by
`L2` or `l2()`. That is ~220 edits in 60 files that change nothing, because `L2 == "nl"`. Instead:
- **`'nl'` in code is the slot.** It stays as it is wherever it is a key (`row["nl"]`,
  `NLSoortNaam`, `title_nl`, profile `en_nl`, `setLanguage('nl')`), just like the column names (D3).
- **Where the language leaves the program, convert at the border** with `code(lang)`: translation
  calls and the translation memory, language detection, GBIF/eBird/Wikipedia codes, `<html lang>`,
  `accept-language`, page file names (D9). There are a few dozen such places, each in a
  module that talks to the outside. They are converted in the phase that touches that subject.
- **Which languages exist is never written out:** loops use `site_languages()`.

**Guard tool:** `tools/svr_language_audit.py` (built). It counts per kind what still names Dutch or
the pair, as the progress report, and fails when a kind that a finished phase brought to zero comes
back. `tests/test_language_audit.py` runs it. After phase 1 the rule is: no loop over a hard-coded
`('nl', 'en')`.

| kind | after phase 1 | brought to zero by |
|---|---|---|
| loop over `('nl','en')` | **0 (rule)** | phase 1 |
| test against the pair | 6 | phase 5 (translation), phase 8 (checklists) |
| `'nl'` string | 194 | stays mostly: the slot. The border ones go in phases 4–8 |
| `"Dutch"` in a string | 79 | phase 2 |
| `'nld'` | 2 | phase 4 |
| `-nl.html` | 71 | phase 6 (D9) |
| `.capitalize()` | 100 | phase 4 (names) and 6 (site words) |

## 4. Work packages

Each package can be tested and committed on its own. For a Dutch master, phases 1–5 must produce
**exactly what they produce today**. That is the main test (see §7).

### Phase 1 — The slot and the setting (no visible change) — BUILT 2026-12-23
- Done: `utils/languages.py` + `assets/languages.csv`; the setting file (§3); a new master gets
  `second = nl` written by `engine/master_create.make_collection`; the 10 loops over `('nl','en')`
  (sv1, sv5, sv7, svMasterRebuildWeb ×2, svv4 ×3, regenerate_species, trip_site_send) use
  `site_languages()`; audit tool and tests (`tests/test_languages.py`, `tests/test_language_audit.py`);
  the golden tool `tools/svr_site_golden.py` (§7).
- Checked: the golden build after phase 1 is identical to the one before it. A build with the
  setting on English only drops exactly the loop-made Dutch pages, which shows the setting reaches the
  builds. The Brazil album's Dutch species summary then became a "no photos yet" page; phase 3 must
  cover that. Full pytest: 987 passed.
- Moved out of phase 1: the literal replacement (see the revised rule in §3) and the page suffix
  (D9). **The "Second language" choice in Create Master moves to phase 3.** Offering a choice before
  English only and the names lists work would be a misleading affordance.

### Phase 2 — The window says the right language name
- **BUILT 2026-12-23, tested.** `languages.second_name()` ("Dutch", "German") for
  labels made while a window opens. `languages.words()` fills `{L2}` / `{L2S}` into labels kept as
  data (class-level column and option lists), at the place they are shown, so nothing is read at
  import. Name profiles build their label from the chain ("English / German", short "DE/EN").
  Report and Excel columns (Count Species, album species table, trip registry) are headed with the
  language name. The Netherlands Biodiversity API button shows only in a Dutch master. The search
  threshold comes from `min letters` (`gui.widgets.species_search_min()`). The audit rule
  "'Dutch' on screen" now holds: docstrings and lines marked `# lang-ok: why` are skipped, and
  `engine/websupport.py` waits for phase 6. Golden build identical; pytest 992 passed.
- Visible change in a **Dutch** master: the blog text tab said "Titel (NL):" / "Beschrijving (NL):"
  (Dutch words in an English window). It now says "Title (NL):" / "Description (NL):", the
  same form as the English tab's "Title (EN):" ("Title (DE):" in a German master).
- Left for later phases: the translate buttons still translate as Dutch (phase 5).
- About 70 on-screen strings: "Dutch" → `language_name(l2())`. The biggest are
  `gui/trip_process.py` (trip text tab, "Translate to Dutch", the species-names dialog columns),
  `gui/virttrip_process.py`, `gui/blog_day_tab.py`, `gui/species_editor.py` (`name_type`
  "Dutch"), `gui/species_names_dialog.py`, `gui/name_copy.py`, `gui/day_ai_dialog.py` columns,
  `gui/species_split_window.py`, `gui/avibase_columns.py`, the "Type a Dutch, English or scientific
  name" hints (rating_editor, map_view, master_ops, culling_species).
- Name profiles (`utils/name_profile.py`): keys stay (`en_nl`, `nl_sci`… are stored in config);
  the labels are built from the language name: "English / German". With English only, the profiles
  that contain the slot are hidden.
- The **Netherlands Biodiversity API** lookup (`engine/nabortalib.py`, "Fill missing names"
  button) knows Dutch only: hide it when `l2() != "nl"`.
- Search boxes: the "type at least 3 letters" threshold comes from `min letters` (Japanese names
  are often 2–4 characters).
- **Size: 1 session.**

### Phase 3 — English only
- **BUILT 2026-12-23, tested.**
  - New Master and Create Master Collection ask the language: Dutch or English only
    (`languages.offered()`). It is written before the starter pages are built, so an English-only
    master starts with no Dutch pages.
  - The page builders skip the Dutch pass by themselves (`project.makes(lang)`), and the language
    button is left out of the templates (`project.has_second()`). The upload loops and the
    first-page links ("intro-nl.html") follow `site_languages()` / `first_page()`.
  - The window: the second-language text tabs (trip, album, blog, blog day), the translate
    buttons, the name column in the species-names window, the second-language row/column in the
    Biota Browser panel, and the profiles that contain the slot are hidden. A stored profile with
    the slot reads as English / Scientific; the per-computer setting is not rewritten. Title
    columns (Manage Blogs, Manage Site Publication) show the English title
    (`languages.shown_columns`). Search hints: `languages.typed_names()`.
  - Found on the way: breadcrumbs on English pages linked to the Dutch pages
    (`engine/breadcrumb.py`). This is fixed, and the live site shows the fix after a rebuild.
  - Checks: golden Dutch build = before, except the breadcrumb lines in 1,092 `-en.html` pages.
    English-only build: no English page links to a Dutch page. The same pictures are built. The
    only Dutch files come from the demo's own old folders.
  - Left: the starter species list still carries Dutch names in an English-only master (hidden;
    phase 4 empties the column). Old trees copied whole (frozen, web) may hold old `-nl` pages
    in a master that once had Dutch; an English-only master made new never has them.
- **The "Second language" choice in the Create Master steps** (`engine/master_create.py`,
  `gui/master_switch.py`, moved here from phase 1). It is written once with
  `languages.write_setting` and shown read-only afterwards. It offers Dutch and English only; each
  further language appears once its names list exists (phase 4).
- The single-language calls `setLanguage('nl')` + `makeIntro(…, 'nl')` / `makeAllSpeciesPage(…, 'nl')`
  / `makeRunSummaryPost(…, 'nl')` / `updateTripIndexPage('nl')` (sv1, sv4, sv5, sv6, svr4, svr9,
  svv3, svv5, svv6, svrRepublishTripList, publish_index, site_publication_dialog) are skipped when
  the slot is empty. Then no Dutch stand-in page appears in its place (seen in the phase 1 check).
- `second_language = none`: build only `-en` pages, leave out the language button, hide the
  second-language tabs in Create Trip / Album / Blog Day, and hide the second-language column in
  the species dialogs. The data columns stay and are left empty.
- Who it is for: mainly American users. Most European users will want their own language plus
  English, and an American user may choose Spanish instead. It is in the plan because it is small
  and comes almost for free after phase 1.
- **Size: ½–1 session.**

### Phase 4 — Names for a new language (the real work per language)
- **BUILT 2026-12-23** (packs not yet reviewed by readers).
  - `tools/svr_names_pack.py` builds a review file from IOC (birds), Wikidata and GBIF; `apply`
    writes the pack (`dist/installation files/names/<lang>.csv`) and keeps the reviewed file as the
    justification in [docs/names/](../names/README.md): the sources, the rules and the counts.
  - GBIF (Gilbert's idea): one call per species gives every language, cached once for all. It is
    counted per separate source, leaving out the scanned-book sources named after a family (their
    names are garbled and came in twice).
  - German: 15,066 names (10,876 IOC, 4,028 Wikidata, 162 GBIF); 3,234 rows wait on `check`.
  - New master: `engine/names_pack.localise` gives the starter list the pack's names (English
    only: none) right after sv1 copies it, before any page is built. Dutch aliases are dropped.
    Create Master offers a language once its pack exists.
  - Capitals: `languages.display_name` (websupport via `project.shown`), `stored_name` (GBIF and
    the species-names window), `gbif_code` (GBIF no longer asks for Dutch); the name index is
    keyed in lower case. A Dutch build is unchanged.
  - Packs for fr, es, it, pt, ja built the same day, applied as built (counts in
    [docs/names/](../names/README.md)). All six are offered in Create Master.
  - Existing master: `svr_names_pack.py fill --master … [--apply]` (dry run, review, backups).
    A leftover Dutch starter name without a name in the pack is cleared; a replaced name of
    the user's own stays an alias.
  - The window prints names as stored, so it needs no change for capitals. The 66
    `.capitalize()` calls left are colours, scientific names and labels.
  - Left: a menu item for the fill (today a tool); review of the packs by readers of the
    languages.
A language is only usable if the species list has names in it. Today's sources, generalised:

| Source | Covers | Tool today | Becomes |
|---|---|---|---|
| IOC multilingual list (CC BY 4.0) | birds | `tools/svr_names_from_ioc.py` (Dutch column hard-coded) | `--lang de`: column taken from the language table |
| Wikidata labels (CC0) | everything else, and orders/families/classes | `tools/svr_names_from_wikidata.py` (Dutch label) | `--lang de` |
| GBIF vernacular names | everything, mixed quality | `speciesclassification.getCommonVernacularNames` (`'nld'`) | GBIF code from the table |
| eBird taxonomy, `locale=` | birds, many languages and regional Spanish | — (eBird key already used for AI lists) | optional extra source, later |
| CLDR (Babel) | country names | `tools/svr_make_countries.py` (en+nl) | one column per language, added at the end of `countries.csv` |

- **A names pack per language:** `dist/installation files/names/<lang>.csv`
  (`ScientificName;Name;Source`). It is built by one tool from the sources above, with the usual
  dry run → review CSV → apply. The pack is plain, reviewable data, kept apart from the starter
  list.
- **New master:** the starter list (`initial_speciescollection.csv`, 26,800 rows with Dutch names)
  gets its `DutchName` column from the pack of the chosen language when the master is created.
  English only: the column stays empty.
- **Existing master:** "Fill species names in <language>" uses the same pack: dry run, review,
  apply, backups first. A replaced name goes to the alias table with its language code (as the IOC
  tool does today), so keywords typed with the old name still find the species. Never write a CSV
  down to 0 rows.
- **Typed names resolve in any language:** `dutch_dict` becomes the slot's index (only its name
  changes). The alias table (`speciesnames.csv`, `Language` column) already takes `de`, `fr`…
- **Capital letters — German.** Names are stored in lower case and printed with
  `.capitalize()`, which also lowers the rest of the string. For German that breaks every
  multi-word name: "Großer Brachvogel" becomes "Großer brachvogel". Fix: one helper
  `display_name(name, lang)` replaces the 101 `.capitalize()` calls on names. Languages marked
  `case = keep` are stored as the source writes them and printed unchanged. Matching stays
  case-insensitive (it already uses casefold).
- AI naming needs nothing: BioCLIP gives the scientific name, and the names come from your list.
- **Size:** code 2 sessions. Per language: one build run, plus review by someone who reads the
  language. Allow ~1 hour of review per language for the birds; the rest is spot checks.

### Phase 5 — Translation memory for more than two languages
- **BUILT 2026-12-23 (awaiting your test).** Changed from the plan below: **one memory file per
  language pair** instead of a `target_lang` column. `TransCache.csv` stays English ↔ Dutch,
  untouched (no migration, no guessed targets, nothing at risk for verified translations);
  a German master uses `TransCache-de.csv`, in each repository's admin and in app-data. Inside
  a file `source_lang` keeps its slot meaning ('en' or 'nl' = the second language).
  - `CachedTranslate(…, second=)`: the services get the real codes (`de`, `pt-BR` for MyMemory
    from the language table); the Project follows its own master (`use_pair` once the master is
    known). English only: nothing is translated.
  - Detection is limited to the pair (langdetect's candidates, the higher of `en` and the second
    language); it returns slot keys, so callers did not change.
  - Trip export/import carries and merges every pair file (verified entries kept); the master
    backup gzips them; the trip overview counts the pair of the open master; the translation
    check window shows "EN → DE".
  - Checks: tests for pairs, detection, regions and the trip merge; a Dutch build is identical.
- **Problem 1, the cache key.** `TransCache.csv` is keyed by `crc32(source text)` alone, and the
  target is "the other one". The app-data cache is **shared by all masters**. A Dutch master and a
  German master would then read each other's translations of the same English sentence. Fix: add
  a `target_lang` column **at the end**. The key becomes (crc, target). For old rows the target is
  inferred (source nl → en, source en → nl), so nothing is lost.
- **Problem 2, direction.** `cachedTranslate` hard-codes nl→en / en→nl; this becomes en ↔ `l2()`.
  `_MYMEM_REGION`, `getBothLanguages`, `getOneLanguage` and the `in ('nl','en')` checks
  (translatelib 587–624, translation_validate 180) all use the pair (`'en'`, `l2()`).
- **Problem 3, detection.** langdetect can choose from 55 languages, and on short texts it confuses
  Dutch with Afrikaans and German. Restrict detection to the master's two languages: take
  langdetect's probabilities and keep the higher of `en` and `l2()`. This is better than today's
  behaviour, for Dutch too.
- Google (official and page) and MyMemory support all D7 languages.
- **Size: 1 session.** Tests extend `tests/test_translation_memory.py`.

### Phase 6 — The website in another language
- **6a BUILT 2026-12-23 (templates, D4 = word list + copies).** `tools/svr_templates_unify.py` merged the
  nine `-nl`/`-en` pairs into one `HTMLtemplates/<page>.html` each, with gaps filled from
  `HTMLtemplates/words/<code>.ini` (50 words). It checked that every page renders back to both old files
  before writing. `engine/webtemplates.py` picks the template: a full copy `<page>-<code>.html` first
  (the intro stays a copy per language; any page can be overridden this way), then the template plus
  words, then the English copy. `words/de.ini` is machine-translated by `tools/svr_words_translate.py`
  (from the Dutch list, with a fixed glossary for rank names and the search-box script) and is marked
  NOT CHECKED. Golden build: only white space differs (and times in `blog_admin.csv`). pytest 1017 passed.
  Still to do: 6b websupport texts, 6c `webwiki.WORDS` and small tables, 6d `-de.html` names (D9) and
  `<html lang>`; word lists for fr/es/it/pt/ja; intro copies for new languages (English until then).
- **Templates (D4):** merge each `-en` / `-nl` pair into one template that gets its words from
  `HTMLtemplates/words/<lang>.ini` (`%%w:blog_index_title%%`). In the pair I compared (blogindex), the two
  files differ in words, link suffixes and the nl/en token numbers (`%%150%%` vs `%%151%%`), so the
  merge should be mechanical. The other nine pairs are not compared yet.
  `<html lang="en">` (wrong today in the nl templates) becomes the real code. The hard-coded
  `NL | EN` buttons become one token that lists `site_languages()`.
- **6b BUILT 2026-12-23 (texts the page code writes).** 69 texts moved from `websupport.py`, `webmap.py`,
  the breadcrumbs (`projectlib`, `bloglib`, `triplib`) and the stand-in pages to the word lists, read with
  `Project.word(key, language, **gaps)`. Sentences are whole, with `{name}` gaps, so each language keeps its
  own word order (German: "Das Foto wurde{details} aufgenommen."). The Dutch and English picture texts
  became one builder (`pictureText`). Place names use the real language (countries fall back to English).
  Stand-in pages are recognised by their title in any language. Golden build: identical apart from five
  intended fixes ("Trip Soorten" → "Trip soorten", "All Species" → "All species", "a immature" → "an
  immature", "The vogel" → "The bird", and a space). German build: no Dutch left except text written by the
  user. `tools/svr_words_translate.py --add` appends missing words; a glossary fixes ranks, dates and the
  short sentence pieces for German. Still English on every site: "Blog Index", "Click to open …".
  Left for 6c: `webwiki.WORDS`; 6d: `-de.html` (D9) and `<html lang>`.
- **6c + 6d BUILT 2026-12-23/24 (not yet tested by hand).** 6c: the Wikipedia block's words, the blog
  navigation sentence (Top / Previous / Next), the blog index tooltips (now Dutch on a Dutch site too:
  "Klik om … te openen") and "Blog Index" come from the word lists. 6d (D9): `languages.page_suffix` gives
  the real code, so a German site has `-de.html`; every place that names a page file or link asks
  `Project.sfx()`, `site_suffixes()` or `first_suffix()` (template NAMES stay slot-based: they are keys).
  Hand-written copies (the intro) have their `-nl.html` links and NL button rewritten to the real code.
  `<html lang>` gives the real language (the templates all said "en"). The menu filter that hides groups
  without pictures now recognises any language code. Checks: Dutch golden build differs only in
  `<html lang="nl">`, the Dutch tooltips and "Blogs Index" → "Blog Index"; a German build and a new
  German master (sandbox) have only `-de`/`-en` pages and no broken links beyond those the Dutch build
  also has (and stand-in pages a Dutch demo copy was created with).
  Still open: intro copies for new languages (English until then; the intro is to be rewritten anyway,
  backlog §6), word lists for fr/es/it/pt/ja (`svr_words_translate.py --write`, then the short pieces by
  hand), country names in German (countries table has nl/en only).
- **websupport.py:** the ~32 `if language == 'nl'` branches with Dutch text (determination
  "waarschijnlijk/mogelijk", "Rijk/Stam/Klasse/Orde/Familie", "Ondersoorten", " foto's", " bij ",
  "Titel", table heads), the `ClassificationGroupNameNL*` tables, and `webwiki.WORDS` all move to
  the same word lists. Plurals: one/other forms in the word list. That covers the European
  languages, and Japanese has no plural.
- **Paired tokens** (113/114, 121/122, 148–153 … "nl if tokenno == X else en") stay as they are:
  the even/odd half means "slot / English".
- **Wikipedia block:** the article stays English (as today); only the frame words come from the
  word list. Using the second-language Wikipedia is an option for later.
- **Word lists for new languages:** machine-translated once from the English list, then checked by
  a native speaker (a first user?). Until then the list is marked "not checked".
- **Existing sites:** for nl, file names and URLs stay the same, so published sites and links are
  not affected.
- **Size: 2–3 sessions.** This is the biggest phase, and the one where the golden test matters most.

### Phase 6e — Word lists for French, Spanish, Italian, Portuguese — BUILT 2026-12-24
Written by hand (not machine-translated: the machine gave "Thysanoptera" for Trips), NOT CHECKED by
native readers. Same rules as German: gaps from the Dutch list; articles inside the `kind_*` words;
sentences around `{name}` and rank words avoid the noun's gender ("un individu juvénile : {name}");
numeric dates (Python prints month names in English). Also: "Home" and "Links" became words (were
English on every site), the photo tooltip in `vogelfoto.html` (a template without a language) became
token 188 in the page's language, and two German faults went (token 60 put a Dutch article in a
German sentence; a full stop broke "… Arten, davon …"). Dutch golden build: only the photo tooltip
changed (English → Dutch); the four new builds have no unfilled gaps and no English sentences.

### Phase 7 — Japanese — ON REQUEST (decided 2026-12-24)
**Not offered until a first user of such a language asks** (it will be a while). Japanese is taken out
of the Create Master choice (`languages.ON_REQUEST`); its names pack stays, so the work done is kept.
**Support will be more limited** for languages in other scripts (Japanese, Chinese, Ukrainian, Russian
…): an English website and window, with only the **species, families, orders and other group names**
in the local language. **No sentences:** those depend on the language's structure and need a reader to
get right. The bird names exist already (IOC has Chinese, Japanese, Russian … columns); mammals and the
rest come from Wikidata. The notes below stay for when it happens.

- **Japanese:**
  - Search threshold (phase 2).
  - Font stack in the site CSS (system CJK fonts; no download needed).
  - If accent folding (`countries._fold` style) is ever applied to names, it must not strip marks
    from non-Latin text: NFKD + "drop combining marks" turns が into か.
  - The `display_name` helper (phase 4) leaves the names as they are. Qt and ExifTool already handle
    UTF-8 (`-charset utf8` is passed everywhere).
  - Sorting by name falls back to taxonomic order, which is better anyway.
  - **Size: ~1 session + review.**
- **Sources:** IOC 15.2 has a filled Japanese column; Wikidata covers the rest.
- **Not now (D7):** Korean and Arabic. IOC has few names in them. If a real user ever asks, eBird
  `locale=` and Wikidata are the sources. Arabic (and Hebrew) would also need right-to-left pages
  (`dir="rtl"`, mirrored bars, slider arrows, breadcrumbs, the photo grid) and Unicode isolation
  for mixed lines such as "name (scientific)". That is a project of its own, 2+ sessions.

### Phase 8 — The rest of the program — BUILT 2026-12-24 (not yet tested by hand)
- **Country names:** `countries.csv` has a column per language (de, fr, es, it, pt, ja; CLDR, at the
  END). English and Dutch names unchanged (three newer CLDR spellings pinned, kept as aliases). A
  German spelling ("Niederlande") resolves too. The windows' country language follows the slot.
- **Keyword files:** `<trip> de.snap` for a German master; an English-only master gets only `en.snap`.
- **Checklists:** header `No;English;DE;Scientific` (was `Engels;NL;Wet`); an English-only master puts
  English first. Reading a list: the header guess knows "deutsch"/"german" for a German master.
- **Place lookup:** Portuguese and Japanese added to its languages.
- **Trip export/import:** the manifest carries `second_language` (old ZIPs = Dutch). Into a master
  with another language: the master's names win (trip's own, else the master's list, else none);
  the ZIP's Dutch alias rows stay out of a non-Dutch master; the user is told once. Simpler than
  planned: the other language's names are NOT made aliases (they are still in their own master).
- **Bug found:** Import Trip into a non-Dutch master kept the Dutch starter list's 26,800 names in the
  trip. A restored trip's starter list now gets the master's language (sv1MakeReposity).
- **SmallMaster:** the ZIP carries `speciesviewer-language.ini`, always (an old master = Dutch).
- Not changed (already right): map pin tooltips, the trip registry (`second_name()` heading), the
  index pages (6d).

#### The original list
Places that name the two languages and must follow the slot:

| Place | What |
|---|---|
| `batch/svu2avibase.py`, `engine/avibaselib.py`, Excel checklists | "Dutch" column role, `first_column_lang` setting (nl/en), header words ("nederlands") |
| `batch/svu8PhotoMechanic.py` | one keyword file per language |
| `gui/map_view.py` pin tooltips | "<n>× <Dutch name>" |
| `engine/trip_registry_html.py`, `publish_index.py` | registry/index pages per language |
| `gui/geolocate.py` | `accept-language` for place names → the master's languages |
| `engine/countries.py` | `LANGS = ("en","nl")` → `site_languages()`; `gui_language()` |
| Trip export / import, SmallMaster, card restore | carry the trip's `second_language`; **on import into a master with another language** the master's names win (by scientific name). The trip's names become aliases with their own language code, and the user is told once. |
| Frozen trips | keep their names; their pages are rebuilt with the master's word list |

**Size: 1–2 sessions.**

### Phase 9 — Documentation
- Manual: the ~35 mentions of Dutch become "your second language (Dutch, German, …)". A short new
  section: *Choosing your second language* (chosen when the master is created; English only; it
  cannot be changed afterwards).
- Getting Started: the demo master in English only, or with a second language. One sentence; you
  decide when you write the skeleton.
- Technical manual: 02-data-structures (`DutchName` = the second-language name; `second_language`
  in the master manifest), 01-architecture (the slot rule, the audit tool).
- **Size: 1 session.**

## 5. Order and total

| Order | Phase | Sessions | What you can see afterwards |
|---|---|---|---|
| 1 | Slot + setting + audit | 1–2 | nothing (on purpose) |
| 2 | Window words | 1 | "German" where it said Dutch, on a test master |
| 3 | English only | ½–1 | a master with one website language |
| 4 | Names packs + fill tool + capitals | 2 + review | a German test master with German names |
| 5 | Translation memory | 1 | German blog texts translate both ways |
| 6 | Website words | 2–3 | a German/English website |
| 8 | Rest of program | 1–2 | checklists, keyword files, exports |
| 9 | Docs | 1 | — |
| 7 | Japanese | 1 | a Japanese/English test master |

**About 10–13 sessions for the five European languages, plus one for Japanese**, plus a review of each names pack and word
list by someone who reads the language. Phases 1–3 alone (3–4 sessions) already give you the
"English only" master and a correct window.

## 6. What changes for your own master

Nothing should. `second_language` is missing → `nl`; file names, URLs, CSV columns, ini keys,
translation memory and profiles stay the same. The phases are built so that your Dutch output
is the reference that proves them right.

## 7. How we test it

- **Golden website test (built):** `tools/svr_site_golden.py` copies the demo set once
  (`copy --demo "K:/SpeciesViewer Demo" --work D:/sv-golden`). Each `build <name>` rebuilds the master
  site and all four album sites (pages and blogs) with fresh settings in `<work>/appdata-<name>` and
  the network switched off, in about 40 s, and keeps every file of the local website (4,754, of
  which 2,373 are text). `compare <a> <b>` lists added, removed and changed files. Build times inside
  files are masked; two builds of the same code are identical. Reference snapshot: `before` (the
  code at 99b2fac). After every phase the build must be **identical**, apart from a short, listed
  set of intended fixes (for example `<html lang="nl">`). Not covered: trip sites (a rebuild only
  re-sends them). This is the guardrail for the whole plan.
- **Unit tests:** `languages` table and setting, `display_name` (German multi-word, Japanese
  unchanged), translation cache with two masters of different languages, detection restricted to
  two languages, `page_suffix`, the audit tool as a test.
- **Hand test per language:** new throw-away master in German → read a card → name species in
  German → write a blog → build the local website offline → check the pages. Same for English only.
- **Mac:** nothing here depends on the platform, except fonts for Japanese. McClaude checks
  those on the Mac.
  **Tested on the Mac 2026-12-24** (French and English-only throw-away masters): naming, blog,
  local website in Safari, trip import from a Dutch master: all good; 1042 passed. Fixes in
  cfa69fa: accented names compared in one form (NFC: macOS can pass "é" decomposed), the AI
  dialog's column heading in an English-only master, Publish Day / Read & Summarize sized to
  their text and worded plainly. Word lists now read with `read_ini`.

## 8. Risks

- **A slot/real mix-up** (writing `l2()` where `L2` was meant) shows only on a non-Dutch master.
  Every phase is therefore also checked on a German test master, not only on yours.
- **Names quality** decides whether a German user trusts the program. A pack that is not reviewed
  is marked "not checked", and the fill tool shows the count.
- **Scope creep:** a GUI in other languages is a separate question and **not** part of this plan.
