# Documentation index

Start here when you are looking for "which file explains X".

## For using the application

| Document | Answers |
|---|---|
| [manual/](manual/) | **The reference manual.** One chapter per menu, every item explained, plus the Day/Trip/Album/Master concepts, the viewers and their filters, and a "why is this greyed out" table. Build it into one browsable/printable page with `python tools/svr_manual_build.py --open`. |
| [manual/getstarted/](manual/getstarted/get-started.md) | **Getting Started**: why SpeciesViewer works the way it does, then a walk through the demo set, from a card to the master. Opens with *Help ▸ Getting Started*; it replaces the Quick Start. Preview it with `python tools/svr_md_preview.py docs/manual/getstarted/get-started.md --cover images/gs-cover-pygmy-goose.jpg`. |
| [release_notes.md](release_notes.md) | What is new in each release. |
| [SpeciesViewer_Capabilities.html](SpeciesViewer_Capabilities.html) | What the application can do, chapter by chapter — the capability history. |
| [SpeciesViewer_Backlog.html](SpeciesViewer_Backlog.html) | What is planned, in progress, or parked, and why. |
| [user_feedback.md](user_feedback.md) | What outside users report — bugs, suggestions, our answers, and their status. |
| [manual/appendix-b-camera-support.md](manual/appendix-b-camera-support.md) | Which cameras have actually been tested, and what works on each — measured, not asserted. Regenerate with `tools/svr_camera_checklist.py`. |
| [manual/appendix-d-keys.md](manual/appendix-d-keys.md) | Every key that works in the picture viewers (Appendix D of the manual). |
| [manual/howto_create_render_procedure.md](manual/howto_create_render_procedure.md) | Getting a DxO PhotoLab render as far as the website — the order of steps matters. |
| [manual/howto_refresh_master_database.md](manual/howto_refresh_master_database.md) | The admin reconcile: when the master's CSVs drift from what is on disk. |

## How the pieces fit together (for developers)

| Document | Answers |
|---|---|
| [technical/](technical/README.md) | **The technical manual**, for people who work on the code. 1 Architecture and dataflow (where pictures live, how a trip flows into the master, what must never break — **read this first**) · 2 the four CSVs · 3 menu items and their batch modules · 4 page freshness. |
| [configuration_inventory.md](configuration_inventory.md) | Which `.ini`, `.json` and `.csv` files exist, which are per-machine, which travel with a trip, which are throwaway — and where a new setting belongs. |
| [manual/howto_trip_index_publication.md](manual/howto_trip_index_publication.md) | How a trip gets *listed* on the website — the web slug's seven homes, why the live index is always the base, and how to repair a listing by hand. |
| [SpeciesViewer architecture pictures.pptx](SpeciesViewer%20architecture%20pictures.pptx) | The hand-drawn architecture slides (PDF alongside). |

## Working documents

| Folder | Holds |
|---|---|
| [plans/](plans/) | Design plans, one per feature arc. Committed deliberately, so they travel between machines. |
| [design-docs/](design-docs/) | Rendered style and layout studies for the GUI. |
| `Specs GUI 2024-05-23.txt`, `bugs en ideeen.txt` | Older free-form notes, kept for reference. |
| [install_linux.md](install_linux.md) | Flet on Linux — historical, from the pre-Qt experiment. |
