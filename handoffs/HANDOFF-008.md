Written by: HENRY II · Date: 2026-12-11

# HANDOFF-008
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-007

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, everything in HANDOFF-005..007 plus `41efa07` (+ this handoff).
- Installed (backup `MotionCraft-0.31.0-backup-20261211-1611`). Owner has not tested items 1-3 yet.
- SPEC-001: items 1, 2, 3 done. Not started: 4 (open/close blocks), 5 (friendlier timeline).

## What I did
- SPEC-001 item 2, `41efa07`: Export tab, new box "What to export" at the top (`app._build_part_box`):
  "The whole animation" / "Only some page turns" (From turn / To turn) / "From one time to another (seconds)"
  (From s / To s, each with "Use slider"). A line shows the resulting length. `_render` passes
  frames=range(first, last+1) to the job; frames are numbered from 0, so encoding is unchanged.
- Logic in `clips.export_range(tl, mode, a, b)` + `clips.turn_starts`: from turn 1 = from frame 0 (keeps the
  opening); to turn b = until the next turn starts (page settled), or the end after the last turn.
  Test `test_timeline_marks.py::test_export_part_by_turns_and_seconds`.
- RenderWorker: a part longer than 20 frames also uses the side-by-side Blenders (was: only whole videos).
- The range uses `self.live.timeline` (same as the marks); without a live view, `_timeline(values)`.

## Decisions and why
- Range not saved between sessions (KISS); always starts on "The whole animation".
- I did not open the app (owner's rule); the UI was not seen by me.

## Open problems
- Same as HANDOFF-007 (test_sheet_layout pre-existing failure, many backups).
- If the live view is off and the clips were edited, the fallback `_timeline(values)` ignores edited clips.

## Next steps
1. Owner tests: gutter, marks, Export this picture, What to export.
2. SPEC-001 item 4 (biggest): close blocks (riffle back + close / close as is), open at page N.
3. Item 5: make the timeline blocks obvious.

## Key files
app.py (`_build_part_box`, `_part_*`, `_export_timeline`, `_render`), clips.py, test_timeline_marks.py
