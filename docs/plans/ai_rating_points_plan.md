# AI points in the picture score — plan

Status: steps 1–4 done (2026-12-26), penalty step 1.5 % (24df375). Step 5 written: tools/svr_ai_measure_master.py (dry run = measuring, report in app-data; --apply writes the AI columns and Rate via MasterDB.apply_ai_measurement, backup first, only for the active master). The decisions below are Gilbert's.

## Why

The picture score (`Rate`) is made almost entirely from stars: every star is
15 points, `15 × (1 + stars)`, times a size multiplier (small JPG penalty,
×1.5 for a cropped JPG), plus +8 for a PhotoLab edit and +15 for a description.
A day culled with colours only therefore gets two or three values: in the demo
set every yellow picture is 67 and every green one 45. The score cannot tell the
best of ten yellow pictures, yet that is what the website uses to pick a
species' best picture.

The AI already measures, per picture, how big the animal is and how sharp it
is on the animal (`engine/ai_measure.py`). That view is now thrown away
between computers: it lives only in an app-data cache. This plan saves it with
the picture and adds it to the score as a tie-breaker inside a star level.

## The AI points: 0 to 14

| Part | Points | Rule |
|---|---|---|
| Size | 0–9 | the animal's share of the frame, `f = max(box width / frame width, box height / frame height)`: `10 × f` up to 90 % (= 9 points); **above 90 % penalty points**: 1 point less per 1.5 % more, so a frame filled to the edges (100 %) gives about 2 |
| Sharpness | 0–5 | `5 × sharp_pct / 100`: the percentile against your own pictures from the same camera; no cap |
| Not measured | 7 | no AI measurement saved (older pictures, or a day the AI did not see): neutral, so measured pictures do not push out older ones |
| No animal found | 7 | the AI looked but found no animal (a landscape, a plant): neutral as well, so plants and landscapes are not ranked below animals (MegaDetector finds animals only) |

The 90 % rule replaces a separate "touches the edges" rule: an animal that
fills more than 90 % of the frame along a side is usually cut off or cramped,
while a tall bird that just fits the height is not punished by an edge test.
The penalty step started at 1 point per 2 % and was set to 1.5 % in step 4.

The maximum, 14, stays below one star (15): the AI orders pictures within a
star level, it never lifts a picture past one with a star more.

The points are added **after** the size multiplier, next to the +8 and +15.

Sharpness measures edge contrast, so a dull bird on bright gravel scores lower
(decided 2026-12-10: leave the measure as it is).

Not in this plan: what a person sees beyond size and sharpness (a warbler at
30 % pleases more than a swan at 30 %; a small bird well placed in a
landscape; a V of geese). That is for a later version.

## Saving the AI's view

**What:** the measurement, not the points, so the formula can change without
measuring again. Per picture (UPN):

| Column | Meaning |
|---|---|
| `AIBox` | the animal's box as fractions of the upright frame, `x0 y0 x1 y1`; empty when no animal was found |
| `AISharpPct` | sharpness on the animal, percentile 0–100 |
| `AIMeasured` | the model and score version, e.g. `md5b/4`; empty = never measured |

These are appended at the **end** of `data_pictures.csv` (frozen CSVs are
re-headed by position).

**How it travels:** the AI runs at card read and in culling, often on the
laptop, while the pipeline step that writes `data_pictures.csv`
(`sv3WritePictures`) may run on another computer. So the AI step writes its
measurements to a small file **in the day folder**, which moves with the
pictures, and `Project.UpdatePicture` copies them into the picture row. From
there they go with the trip into the master, like every other column.

**The day file** (step 2, `engine/ai_saved.py`): `<day folder>/.sv_ai.csv`,
`Picture;AIBox;AISharpPct;AIMeasured`, keyed by the picture name (as the
pipeline derives it from the file name). Measuring again replaces that
picture's row; the file is replaced through a temp file. `AIMeasured` is
`MDV5A/4` today (the animal finder / the score version). The columns sit just
before `Headline`, which stays the last column. `UpdatePicture` only adds:
without a day file (a master) the values a picture has stay.

**Gap:** a picture measured while still **on its card** (its preview is
measured, not a file in a day folder) is not saved; it counts as neutral until
it is measured again in culling, or by the master run of step 5. A failed
measurement is not saved either (it is not "no animal").

## One score, three places, kept apart on purpose

The score is computed in three places, and they differ for a reason:

- `projectlib.computeRating`: per **picture** (UPN), over all its files;
- `websupport.computeRatingFile`: per **file**, for the website;
- `rating_editor._compute_rate`: per picture, live while you edit.

They stay separate. Only the AI part is shared: one small function,
`ai_points(row) -> int`, in a module of its own, that all three call. The
per-file score uses the measurement of the picture the file belongs to.

The size is measured on the **camera frame**, also for a cropped JPG: the
animal's real size in the picture as taken, not in the crop.

## Steps

1. **`ai_points`**: the pure function and its tests (the size curve and its
   penalty above 90 %, sharpness, not measured / no animal = 7). Changes nothing yet.
2. **Save the measurement**: the AI step writes the day file;
   `UpdatePicture` fills the three columns. Check that a trip moved from the
   MacBook to BigBoy keeps them.
3. **Use it**: the three score functions add `ai_points`. Rebuild the demo
   set and the showcase; compare the spread of `Rate` before and after
   (today: 45 and 67), and look at which picture each species' page now shows.
4. **Tune** the neutral 7 and the penalty step above 90 % on that result.
5. **Later**: measure the master's existing pictures in one run on BigBoy
   (overnight; a tool with a dry run that writes the columns, backup first).
   Until then they count as neutral.

## Tuning (step 4, Madagascar trip, 1,389 pictures measured on the RAWs)

- **Neutral 7 kept.** The measured animals score a median of 7 (mean 6.9), so
  an unmeasured picture sits in the middle. The neutral value decided no
  species' best picture (tried 4 to 9): the 4 species won by a picture without
  a found animal won on stars. Three of them are a dragonfly, a butterfly and
  a plant, which the animal finder does not see; 7 keeps them from dropping.
- **Penalty step 1.5 %** (was 2 %). 26 pictures were above 90 %, nearly all upright
  frames where the animal fills the height (owls, lemurs, chameleons) at 35–50 %
  of the width. With 2 % they get 9–11 points, and the truly cramped ones
  (a lemur cut off on three sides, a blurred false find) 4–8. With 1 % a good
  owl portrait dropped to 4; with 5 % there was hardly a penalty. Gilbert
  chose 1.5 %: the owl that just does not fit (and often an elephant) should
  lose a little more than with 2 %.

**After the master trial (500 pictures, all dragonflies and two spiders):** the
animal finder found the insect in 300 of 498; a miss scored the neutral 7 and so
beat the found ones (median 6) in 2 of 20 species. Gilbert's rules since:

- **No animal found = 3**: an animal (or a picture not named yet) where the
  finder saw nothing is most likely a below-average picture.
- **Plants and fungi = 7**, always: their Kingdom is known and not Animalia,
  so the AI never ranks them. The master tool does not measure them.
- **Not measured = 7**, as before.

The website recomputes `Rate` when it builds a page, so the effect shows on
the next website build; no separate recompute is needed.
