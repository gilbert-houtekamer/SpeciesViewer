# 5. To Master

The whole "into the master" phase, in one menu: the real merge, then winding the
trip down once it lives in the master and an album.

These items are one arc — stages 5 to 7 of a trip's life (see
[Concepts](00-concepts.md#how-the-four-fit-together)) — and they run in a strict
order that the menu enforces by greying out whatever is not yet due.

| Item | Needs |
|---|---|
| Trip to Master Dashboard | An active trip |
| Publish Species Names | An active trip **and** a master |
| Merge Pictures into Master | Every JPG-bearing day published, and at least one day published |
| Retire Trip to Album | A full master, an active trip, **and** the merge done |
| Delete Local Files Backed Up in Master… | The merge done |
| Delete Retired Trip… | The merge done **and** the trip retired |

The gating is the useful part of this menu: **you cannot get the order wrong**.
Each item unlocks only when its predecessor has genuinely happened, checked
against real evidence — a marker file the merge writes, a flag the retire stamps
into `trip.ini`, a scan of which days have been published.

```mermaid
flowchart TB
    P["Publish Species Names<br/><i>names into the master</i>"]
    M["Merge Pictures into Master<br/><i>the real copy</i>"]
    R["Retire Trip to Album<br/><i>the website carries on</i>"]
    D1["Delete Local Files<br/><i>reclaim CurrentPictures</i>"]
    D2["Delete Trip<br/><i>remove the repository</i>"]
    P --> M --> R --> D2
    M --> D1 --> D2

    classDef warn fill:#f6dcdc,stroke:#b00020,color:#5a0010;
    class D1,D2 warn;
```

---

## Trip to Master Dashboard

*Needs: an active trip.*

A board view of exactly this arc, showing four columns — **Trip**, **To Master**,
**Album**, **Clean up** — with the state of each stage and a card per action.

It is a *view over the same menu items*, not a separate mechanism: the same
gating rules apply, and clicking a card does what the menu item does. Each column
carries a gate line telling you what becomes impossible once you pass it —
"no edits possible", "no more changes", "changes now happen in the album".

Each card shows its state in its colour and in the word at its top right:

| State | Looks like | Means |
|---|---|---|
| **Done** | green, with a ✓ | This step has been done for this trip. |
| **Enabled** | white with a blue edge | You can run it now. Click the card. |
| **Enabled** (a delete) | white with an amber edge | You can run it now, and it deletes something. |
| **Locked** | grey | Not yet: an earlier step has to happen first. |

The states are worked out again each time the dashboard opens, from what is on
disk. So a card is never stuck on Done: add a day to the trip and Read &
Summarize goes back from *8 / 8 days* (Done) to *8 / 9 days* (Enabled). When a
step finishes, its card turns green straight away, also for Retire Trip to
Album, which runs on in the background.

| Card | Done when |
|---|---|
| Read & Summarize, Write Blog | every day of the trip has the step |
| Publish Day | every day with JPGs is published |
| Publish Species Names | the master knows every species name of the trip |
| Merge Pictures into Master | the trip's pictures are in the master |
| Retire Trip to Album | the album has been made |
| Delete Local Files | the trip's local files that are in the master are deleted, or there were none left to delete |

The first column, **Trip**, shows how far the trip's days are: Read & Summarize,
Write Blog, Publish Day. These cards do not run a step; they take you to the
[Trip panel](04-trips.md#the-trip-panel), where you choose the day. Their
progress bars show how many days each step has reached.

Use the dashboard when you want to see where a trip stands. Use the menu when you
know what you want to run.

---

## Publish Species Names

*Needs: an active trip and a master.*

Merges the trip's species list into the master's, showing you the result before
committing. Identical to the entry in [Trips](04-trips.md).

Names first, pictures second: the master should know what a species is called
before it receives pictures of it.

---

## Merge Pictures into Master

*Needs: at least one day published, and every day that has JPGs published.*

**The real merge.** It copies every picture of the trip that has a species
name into the master — RAW, JPG and sidecars alike. Opens a four-step dialog. **Run** takes the steps in order
and stops at a step that fails; the next Run continues there. The line under
the steps says which step is running; while it runs, the wait box shows how far
it is (for step 3, the number of files copied so far).

| Step | Does |
|---|---|
| **1. Count Species (final verdict)** | Counts the trip's species and archives the verdict — including which species were **lifers**. |
| **2. Read & Summarize** | Reads the pictures and writes their summary *into the master*. |
| **3. Build Master Website & Freeze** | Builds the master's species pages and the all-species index, then freezes. |
| **4. Commit to Master** | Commits the frozen data into the master's active CSVs. |

Two things about this dialog are worth understanding.

**Why Count Species goes first.** It runs against the *trip's* data, deliberately
without master mode, and it goes first because the master is still pre-trip at
that moment. That is what makes the lifer verdict true: a species is a lifer if
the master had no picture of it *before* this trip.

**Steps 2 to 4 are the trip's own steps, run once more for the whole trip.**
Read & Summarize and Publish Day do for one day what the merge does for the
whole trip, with the master as the destination instead of the trip — the same
code, so the same checks. The merge pulls developed files from the trip's frozen metadata *and* undeveloped
RAWs straight from local, so the master ends up holding every identified species
file, not just the ones that got a JPG render.

Before step 4 copies anything, it checks that the master's drive has room; if
not, it stops with nothing copied.

Merging a trip a second time is safe. If the master already holds every file of
the trip's published pictures, Run says **Nothing to add** and does nothing. A
trip you continued later (new days published) merges the new pictures.

When it completes, a marker is written to
`<master>\admin\master_commits.csv` keyed by the trip's picture root. That marker
is what unlocks the next two items.

> **Why the gate is strict.** Merge stays greyed until every day holding JPGs has
> been published, *and* at least one day actually has been. A half-published trip
> would merge a half-collection, and the delete steps that follow would then be
> operating on a false picture of what the master holds.

---

## Retire Trip to Album

*Needs: a full master (not a SmallMaster install), an active trip, and the merge done.*

Turns the finished trip into an [Album](07-albums.md), in one action. It runs the
whole arc:

1. Create the album repository with the trip's name, date range and texts
2. Extract the album's days from the master
3. Migrate the trip's day blogs across
4. Write the album blogs
5. Build the album website
6. Make the blogs clickable
7. Add the album to the master

It also copies the trip's banner and cover picture from the trip root into the
album root, so the site keeps its imagery.

The result: `/trips/<slug>` carries on being served exactly as before — but now
generated from the master's own files. **Nothing is copied back into the master.**

It runs in a worker thread with a progress spinner and stops on the first error.
Completed steps are safe to repeat, so a failed retire can simply be re-run.

> **A rebuild of an existing album does not clear old blog pages.** If you are
> re-retiring over an album that already has pages, run *Write Album Blogs* with
> "Clear old" manually.

After this, editing happens in the album, not the trip.

---

## Delete Local Files Backed Up in Master…

*Needs: the trip merge done.*

Deletes the trip's local originals **that the master already physically holds**.
This is the step that reclaims the space in `CurrentPictures`.

It is driven by **ground truth**: it walks the actual files on disk under the
trip's picture root and classifies each one against the master. A file is
deletable only when a byte-identical copy is confirmed present in the master —
both its UPN and its exact filename. Files classified `keep` (not in the master)
and `held` (the species is in the master but this particular local render is not)
are never touched.

**Keep landscapes on this computer** (ticked by default) leaves your landscape
pictures in the day folders, for instance for a photobook beside the trip's other
pictures. The master keeps its copy either way, so nothing is at risk; untick it
to reclaim that space too. The report says how many of the deletable pictures are
landscapes, and the button counts what goes with your choice.

You get the full report first, and a per-file detail CSV at
`<trip>\metadata\trip_delete_dryrun.csv`. The red **"Delete N files"** button is
the confirmation; there is no other.

Comparing with the master and deleting can take a while on a big trip; a wait box
stays up meanwhile. Afterwards the trip remembers that this step is done (in its
`trip.ini`), and the dashboard shows the card green.

> **Why it looks at the disk, not the lists.** A row in the master's lists says a
> file *should* be there; only the disk says it *is*. So the merge checks every
> copy it makes (and refuses to commit a row for a file that did not land), and
> this step decides what may go by looking at the master's actual files — never
> by reading a list.

If the report mentions files kept *with a species*, those are identified pictures
the master does not have. Rescue them with **Add Pictures to Master** before
retiring the whole trip, or they stay local forever.

---

## Delete Retired Trip…

*Needs: the merge done and the trip retired.*

Permanently deletes the trip **repository** — its metadata copy. It does *not*
touch `CurrentPictures`, the master, or the album.

It reuses the vetted retire flow: a pre-flight scan, blockers, and an explicit
confirmation. The blockers are overridable behind a checkbox, logged by name,
for legacy trips that predate the retirement flag.

Because a trip cannot be deleted while it is the active one, the dialog
**de-selects the active trip first** — clearing the trip config, repainting the
overview and rebuilding the menu into the no-trip state — and then proceeds.

This is the normal, intended end of a trip's life.
