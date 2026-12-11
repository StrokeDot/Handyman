Written by: HENRY II · Date: 2026-12-11

# HANDOFF-006
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-005

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, everything in HANDOFF-005 plus `767cb2a` (+ this handoff).
- INSTALLED after the owner closed the app (backup `MotionCraft-0.31.0-backup-20261211-1540`; the 1539 one is from the failed first try).
  MotionCraft was open (MotionCraft.exe locked; the script's own "is it running" check missed it).
  Nothing in the installed app was replaced. It left an extra backup `MotionCraft-0.31.0-backup-20261211-1539`.
  To install: close MotionCraft, run `build\install-local.ps1` in a real terminal.
- Owner has not tested the gutter fix.

## What I did
- Owner's screenshot: dark slot between the two middle pages (open book). Measured (scratch script,
  owner's book: 9 cm page, 0.4 mm paper, 2 mm board, 10 sheets): the two top pages' seams were one
  "slot" apart on the spine hump (half a slot each side of the crest) = ~0.008 page widths, i.e.
  ~2.2 sheet thicknesses, so you looked straight down to the spine.
- Fix `journal_geom.py` `open_seam`: the top-left and top-right seams sit 0.55 x SHEET_T either side of
  the crest (mid-surfaces 1.1 sheet thickness apart = the pages touch). Only when there is a page on
  both sides (not next to a cover). All other seams unchanged. Shared by render and live view.
- Test `test_journal.py::test_the_two_open_pages_touch_at_the_gutter_with_no_gap_to_see_through`
  (fails on old code, passes now; default book, owner's book, 25 sheets).
- Safety check (scratch): owner's book, 10 and 25 sheets, every page shape x turn style, during turns:
  closest adjacent pages = 1.057 sheet thickness (never through each other). All 29 journal tests pass.

## Decisions and why
- Move only the two visible seams: minimal change; pages under them are hidden beneath and keep the
  existing no-cut-through guarantees.

## Open problems
- `test_sheet_layout.py::test_first_visible_right_sheet_stays_above_the_resting_block` fails also
  without this change (classic book_model, not the journal). `test_app_smoke.py` known failure (HANDOFF-005).
- install-local.ps1 `Get-Process MotionCraft` check did not see the running app.
- Backups in `%LOCALAPPDATA%\Programs` are piling up (6+); ask owner before pruning.
- The light/grey bands either side of the gutter (page walls curving into the spine) are unchanged.

## Next steps
1. Owner closes MotionCraft; run install-local.ps1; owner checks the middle of the open book, live view and render.
2. On OK: push branch, merge to main (release only if asked).

## Key files
journal_geom.py (`open_seam`), test_journal.py, build\install-local.ps1
