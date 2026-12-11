Written by: HENRY II · Date: 2026-12-11

# HANDOFF-015
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-014

## What I did (exact files)
- `clips.py`
  - `from_clips` remembers how many pages were turned when a Close began. An "Open the book"
    with no page reopens there (pages set at once under the cover), even after the pages went
    back.
  - New step kind `goto` with `params['page']`: the sheets flip quickly, forwards or backwards,
    to show that page (each sheet 0.42 of the step, spaced evenly).
  - `open_before_turns` also covers `goto`. `timeline_marks` shows '→N' for a goto.
- `timeline_edit.py`: `set_param(index, key, value)` (None removes the option; one undo step).
- `timeline_panel.py`
  - "+ Go to page…" replaces "+ Fast flip…"; signal `gotoRequested` replaces `flipRequested`.
  - The step box has a page field: "Opens at page" for Open steps (0 = "where you were before
    closing") and "Go to page" for goto steps.
  - `page_max` holds the book's page count.
- `app.py`: `_add_goto` asks for the page; `_fast_flip` is removed; `_sync_timeline` keeps hand
  timelines that contain goto; `_update_summary` sets `page_max`.
- Tests: reopen where you were, goto back and forward with marks, set_param. Commit d26dc67.

## Current state
NOT PUSHED: d26dc67 plus everything in HANDOFF-011..014, on branch fix/book-design-freeze.
Installed locally (backup next to it, timestamp 2026-12-11 ~20:3x). Tests: 197 pass, 1 old failure.

## Decisions and why
- "Open where it was closed" now means "where you were before closing". For "close as it is" the
  two are the same; for a pages-back close the owner expects the story to continue (page 14, not 1).
- A goto takes 1.5 s by default whatever the number of pages; the owner can change it with "Takes".

## Open problems
- The hand does not take part in a Go to page step (like the riffle close); the hand comes later.
- A goto to a page past the last page is not possible from the dialog (it stops at the page count).
- From HANDOFF-012/013: the pictures folder is never trimmed, and the Hand section starts folded.

## Next steps (in order)
1. Owner tests: reopen page, the Opens at page field, + Go to page… back and forward.
2. On OK: push / merge. Release only if asked.

## Key files
clips.py (from_clips, open_before_turns, timeline_marks), timeline_panel.py, timeline_edit.py, app.py
