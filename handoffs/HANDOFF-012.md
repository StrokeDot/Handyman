Written by: HENRY II · Date: 2026-12-11

# HANDOFF-012
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-011

## What I did (exact files)
- `timeline_edit.py`: dragging a step in the list re-times the steps in the new order (each keeps
  its length; pauses stay with the places in the list). Changing "Starts at" re-sorts the list by
  time and keeps the step selected. Commit 1e824b1.
- `picture_store.py` (new): `keep(path)` makes the app's own copy of a page picture in
  `%APPDATA%\MotionCraft\pictures` (one copy per file, name + short hash). `app._page_content`
  returns the copies, so saved state and projects point at them.
- `app.py`:
  - `_set_pages` collects the names of pictures it cannot find; `_tell_lost_pictures` names them
    in a message box that does not block (so the offscreen tests don't hang). Shown at startup
    and after Open project.
  - `_add_close(how)` with 'riffle' / 'follow' / 'as_is'.
  - `_timeline_changed` runs `open_before_turns`.
- `clips.py`:
  - `open_before_turns(clips, fps)`: before a turn that comes after a Close (with no Open
    between), add "Open the book" (where it was closed) and move the later steps later.
  - In `from_clips`, a riffle close with `cover_follows` moves the cover like one more page, at
    the pages' speed, with no wait.
- `timeline_panel.py`: a third Close choice, "Turn the pages back, the cover follows at once".
  `closeRequested` is now Signal(str).
- Tests (`test_timeline_marks.py`): drag re-times; start change re-sorts; turn after close opens;
  cover follows; picture copies. Commit cc49c64.
- Recovery: the owner's pictures had moved from `Downloads\Images for the new videos\RDR 2 Drawing
  images` to `D:\Channel Resources\Images for the Channel\RDR 2 Drawing images`. I saved the last
  state with fixed paths as `C:\Users\Alejandro\Videos\MotionCraft\Recovered pictures on pages.hmproj`.

## Current state
NOT PUSHED: 1e824b1 cc49c64 (plus all of HANDOFF-011's list), branch fix/book-design-freeze.
Installed locally; backup `MotionCraft-0.31.0-backup-20261211-1959`. Tests: 190 pass, 1 old failure
(test_sheet_layout ... resting_block, fails without my changes too).

## Decisions and why
- Copies are made in `_page_content` (one place, every save/render passes through it) instead of
  at each of the ~6 places a picture can be placed. Cost: one stat per picture per refresh.
- Pictures the app makes itself (in cache\) are not copied; they are remade from text.
- The pictures folder is not trimmed automatically: saved projects may point at any copy, so
  deleting "unused" copies could empty a project. Note the folder size if it grows.
- The auto Open is a visible step (the owner can change it to "at page N"); deleting it while a
  turn follows a Close adds it back, because a page can't turn on a shut book.

## Open problems
- The app does not restore the timeline steps from saved state or a project: `clip_list` is
  saved but `_apply_state` ignores it, so steps are rebuilt from the settings at startup.
- The smoke tests build the window with the owner's real QSettings (existing behaviour).
- The Hand section starts folded after loading a project with the hand on (from HANDOFF-011).

## Next steps (in order)
1. Owner tests: drag fix, Open the recovered project, turn after Close, the new Close choice.
2. On OK: push the branch / merge to main. Release only if asked.
3. Ask whether the timeline steps should be saved with projects.

## Key files
picture_store.py, clips.py (open_before_turns, from_clips), timeline_edit.py, timeline_panel.py, app.py
