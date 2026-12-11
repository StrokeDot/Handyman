Written by: HENRY II · Date: 2026-12-11

# HANDOFF-007
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-006

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, all of HANDOFF-005/006 plus `767cb2a` (gutter), SPEC-001 commit,
`c512f0b` (marks + picture) and handoffs.
- Installed in `%LOCALAPPDATA%\Programs\MotionCraft` (backup `MotionCraft-0.31.0-backup-20261211-1558`).
- Owner has not tested the gutter fix, the marks or the picture button yet.
- Feature plan agreed: specs/SPEC-001.md (items 1-5). Done: 1 and 3. Not started: 2, 4, 5.

## What I did
- Gutter gap fix installed (HANDOFF-006).
- SPEC-001 written from the owner's answers (all suggested answers accepted).
- Item 1: `marked_slider.py` (MarkedSlider: ticks + labels under the play slider), `clips.timeline_marks(tl)`
  ('Open', 1, 2, 3..., '<' turn back, 'Close'); `app._live_frame` sets the marks. Test `test_timeline_marks.py`.
- Item 3: "Export this picture" button beside the time on the play bar -> `app._export_picture` renders
  frames=[slider frame] at the Export size into cache `picture`, copies the PNG to the "Save to" folder as
  `Picture_<date>_at_<s>s.png`, opens the folder. Disabled while rendering (`_busy`).

## Decisions and why
- Marks numbered by turn (1, 2, 3), tooltip explains; skip labels that would overlap.
- Picture uses the same job as the video (frames=[N]) so it matches the video exactly.

## Open problems
- `test_sheet_layout.py` pre-existing failure (classic book_model). Backups piling up in Programs (8+).
- Not verified in the real app (owner tests): picture transparency, label overlap on long timelines.

## Next steps
1. Owner tests: gutter, marks, Export this picture.
2. SPEC-001 item 2: export from/to (pages, seconds, "use slider") in the Export tab -> job frames range.
3. Item 4: close blocks (riffle back + close / close as is), open at page N; engine work in journal_geom
   (cover angle + sheet progress per clip) and clips.ClipTimeline (kind 'close' exists only as a name).
4. Item 5: make the timeline panel's blocks obvious.

## Key files
journal_geom.py, clips.py, marked_slider.py, app.py, specs/SPEC-001.md
