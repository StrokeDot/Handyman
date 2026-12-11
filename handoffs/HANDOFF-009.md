Written by: HENRY II · Date: 2026-12-11

# HANDOFF-009
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-008

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, everything in HANDOFF-005..008 plus `bec1568`, `648c125` (+ this handoff).
- Installed (backup `MotionCraft-0.31.0-backup-20261211-1622`). Owner has not tested SPEC-001 items 1-4 yet.
- SPEC-001: items 1-4 built. Item 5 (timeline obvious) partly: Open/Close buttons + plain clip names.

## What I did
- Engine `bec1568` (journal_geom.py): `COVER_THETA` (set by `set_opening`); `left_line` lies on the cover at
  its current angle, so turned pages go with the cover. `binding_left`: while the spine rolls, turned
  seams swing over the crest (rotation, keeps spacing) then settle into the closed column (straight lines
  crossed). `open_seam`: the "touching" top pages only when fully open (`pull = OPEN_B**4`). Cover gap
  0.0012 shrinks to 0 when closed. `sheet_state` cache key includes COVER_THETA for turned sheets;
  `turn_points` uses the open cover. Normal opening (nothing turned) unchanged.
  Test `test_turned_pages_go_with_the_cover_when_the_book_closes` (neighbours >= 0.88 sheet; the normal
  opening already sits at 0.9 at the seams). Known: 25 sheets almost all turned: 0.75 briefly near the spine.
- Timeline `648c125`: clips.py `from_clips` handles any number of 'open'/'close' (cover events) and
  'open' params {'page': N} (turned sheets set out of sight at the clip start, N//2 sheets);
  `first_open_end`; params saved in clip dicts. scene.py: sheet count from the timeline; after the first
  opening no slide / no fly-in (cinematic keeps its final pose). Caches: journal_live sheet key and
  journal_scene state include the cover angle for turned sheets.
- UI: timeline panel (Animation tab) buttons "Close the book ▾" (turn pages back quickly then close /
  close it as it is) and "Open the book ▾" (where it was closed / at page...). app `_insert_clips`,
  `_add_close` (riffle = Fast flip numbers, ~1.5 s, then cover 1 s), `_add_open` (1.2 s). Inserted after
  the selected clip, later clips move. `_sync_timeline` no longer trims a sequence with close/turn back/
  open-at-page. Tests in test_timeline_marks.py.

## Open problems
- Not seen by me in the app or a render (owner tests). Hands ("hand turns") and the strap are not planned
  for close/reopen (owner: hand later). Live view may be slower while the cover moves with many turned
  pages (~20-90 ms per frame of shape work, measured).
- test_sheet_layout pre-existing failure. Many backups in Programs (owner to decide).

## Next steps
1. Owner tests: Close (both), Open (both), Play, render a short part.
2. Fix what the owner reports; then item 5 (timeline friendlier) if still wanted.
3. On OK: push branch, merge to main.

## Key files
journal_geom.py, clips.py, scene.py, timeline_panel.py, app.py, test_journal.py, test_timeline_marks.py
