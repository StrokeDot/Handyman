Written by: HENRY II · Date: 2026-12-11

# HANDOFF-011
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-010

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, everything in HANDOFF-005..010 plus `6db39f3` (+ this handoff).
- Installed (backup `MotionCraft-0.31.0-backup-20261211-1740`). Owner has not tested the new Animation tab.
- SPEC-001 items 1-5 built (item 4 strip under the play bar: owner said "not now").

## What I did (`6db39f3`, owner said yes to Q1-Q4)
- `timeline_panel.py` rewritten: "What happens in the video", steps as "2. Turn a page · 3.4 s → 5.0 s",
  add buttons (+ Turn a page, + Turn back, + Fast flip…, + Close the book ▾, + Open the book ▾),
  Delete step / Duplicate step, "This step" box (Starts at s, Takes s, Speed ×, Smoothness %) applied as
  you type. Panel Undo/Redo/Trim removed (app Ctrl+Z covers it). `panel.fps` set in `_init_timeline` and
  `_update_summary`.
- `app.py` Animation tab: panel on top; folding sections `_fold()`: "Timing (for new steps)" (start closed,
  opens at, the seconds), "How the pages move" (opening style, turn style, smoothness, curl), "Hand" (all
  hand settings). `_add_turn` (+ Turn a page, adds blank pages if the book needs them, via
  `_insert_clips(make, before_commit)`). `_timeline_changed` now uses the 0.4 s undo debounce.

## Open problems
- Hand section starts folded even if the hand is on after loading a project (folds open only at start).
- Not seen by me in the app. test_sheet_layout pre-existing failure. Many backups (owner decides).

## Next steps
1. Owner tests the Animation tab and the earlier fixes.
2. Fix what the owner reports. On OK: push branch, merge to main.
