# Split a Species, step 5 — update only what the split touched (plan A)

*Written 2026-11-30. Status: BUILT 2026-11-30, awaiting the test. Belongs to
[species_split_procedure.md](species_split_procedure.md).*

**As built:** `svMasterRebuildWeb.main` takes `only_species` (`touched_pages`,
`_render_partial`, staging tree `metadata/review/master_partial/frozen`,
emptied before each run) and `putAllPictures(folders=…)`;
`svrRebuildAllWebsites` takes `album_names` (exact) and passes `only_species`;
`species_split.albums_naming`; step 5's "Update the websites for this split…"
(`_Web` worker). Checked on the real master: the giraffe pages (2 species,
6 parents, all-species page) rendered in 3.4 s, **byte-identical** to the full
rebuild's. The old species' own page is skipped when no picture stayed (open
question 1: skip).

## Why

After a split, step 5 sends you to Master ▸ Rebuild Websites…, which
re-renders **every** master species page and **every** album to correct a few
pages. Measured on 2026-11-30 (giraffe + hornbill splits, master + all albums
with blogs): **15 minutes**. That is acceptable because the upload is cached
(few pictures move). The waste is in rendering and in having to remember the
rebuild at all. Plan A makes step 5 do it with one button, in a few minutes.

Plan B (every rebuild writes and uploads only changed files) stays in the
backlog. The upload cache already gives most of its gain.

## What a split changes on the websites

| Site | Pages | Today made by |
|---|---|---|
| master | the page of each **new** species, and of the **old** one if pictures stayed | `engine/regenerate_species.regenerate_species_page` (one species, both languages, render + upload) |
| master | the **parent pages** (genus/family/order…) of those species: their lists and best-pick thumbnails | `Project.makeWebLevel` inside `makeWebDirectories`; **not** in regenerate_species (its stated caveat) |
| master | the **all-species page** (nl/en) and the **species count** | `Project.makeAllSpeciesPage('biota', lang)`, as in `batch/svMasterRebuildWeb.py` |
| albums | only the albums the check lists in step 5 (pictures of the old species in their date range) | `batch/svrRebuildAllWebsites.py --only <album>` (species pages; `--blogs` for the blog HTML) |

The old species' page folder stays on the server. Nothing links to it once
the pages above are rebuilt (decided: no issue).

## The steps of the build

1. **Master species pages.** For the old species (if pictures stayed) and each
   new species, call `regenerate_species_page(sci, db, upload=False)`. This
   renders into `web/`, as today.
2. **Parent pages.** A new small function, for example
   `regenerate_species.regenerate_parents(scis, db)`. It walks up the tree of
   each species (`TargetPath` / the species classification), with the same
   master load as step 1, and calls `makeWebLevel` for each ancestor. The
   ancestors are shared, so each one is rendered once, in both languages.
3. **All-species page and count.** `makeAllSpeciesPage('biota', lang)` for nl
   and en. It needs the whole species tree with counters. Load
   `species.csv`, not `data_files.csv`, which the regenerate path avoids on
   purpose; check that this is enough for the counts.
4. **Upload.** Use one SFTP session for the species subtrees
   (`_upload_species`), the parent pages and `summaries/`. The local website
   (publish to this computer) is copied instead of uploaded, as today.
5. **Albums.** Run `svrRebuildAllWebsites` with `apply`, `blogs`, and `only`
   set to exactly the albums step 1 found. `--only` is a substring match today,
   so pass the exact names: add an exact list (`--albums a,b`) instead of
   reusing `--only`.
6. **Check again.** Step 6 shows the album lines as OK.

Before steps 1–5, step 5 shows **what it will do**: the pages, the albums, and
whether you publish to the server or to this computer. It runs after an OK,
with progress and Stop, like step 3. When the publish target cannot be
reached, the render goes ahead and the upload is skipped, with a clear message.

## The rules it keeps

- **The same render code** as the full rebuild. No second page renderer: the
  pages from plan A must be identical to those from a full rebuild.
- **Only HTML and the species' own pictures.** No master CSV is written.
- **The count shown on page 5 equals the count on the all-species page.** If
  they differ, say so: that is a bug signal.
- A full rebuild stays available, and stays right, for template changes.

## Tests

- Parent pages: in the small test master, a species moved to a new genus or
  family re-renders both the old and the new parent, each one only once.
- The all-species page contains the new species, and not the old species when
  none of its pictures stayed.
- Album choice: only the albums found, and an exact name match (`costa`
  must not also rebuild `costarica2`).
- The window: step 5's button is disabled while the move is running, and its
  summary names every page group.

## Open questions

- Should the old species' **own** page be re-rendered when no picture stayed?
  It will show no pictures and nothing links to it. Suggest: skip it.
- Does a split usually happen inside one genus (as giraffe and hornbill did)?
  If so, step 2 is often just one genus page and one family page.
