Written by: HENRY II · Date: 2026-12-11

# HANDOFF-014
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-013

## What I did (exact files)
- `picture_finder.py` (new):
  - `search_roots()`: the user's folder first, then every fixed drive.
  - `find(old_paths, roots, cancelled, progress)`: walks the folders by file name, reading only.
    It skips Windows, Program Files, AppData, hidden and `$` folders, and doesn't follow links.
    A match in a folder with the old folder's name wins. It stops early once every picture is
    found that way.
- `app.py`:
  - `_set_pages` keeps each lost picture's data (row, old path, layer, position).
  - `_tell_lost_pictures` offers "Search this PC", "Look in a folder...", "Leave them blank".
  - `_find_lost_pictures` runs the search in a thread with a Stop dialog.
  - `_put_back_pictures` puts each found picture back, as MotionCraft's own copy, in its old
    layer position, then reports what was found and what wasn't. One Ctrl+Z step.
- `test_picture_finder.py` (new). Commit 117ef14.
- Measured on the owner's PC: the three moved pictures were found in 3.6 s, in the right folder
  rather than the same-named copy in Desktop\Wedding Pictures.

## Current state
NOT PUSHED: 117ef14 plus everything in HANDOFF-011..013, on branch fix/book-design-freeze.
Built; install pending until the owner closes MotionCraft (it was open). Tests: 194 pass, 1 old
failure.

## Open problems
- A full search of big drives can take minutes when a name is not found; it can be stopped.
- From HANDOFF-012/013: the pictures folder is never trimmed, and the Hand section starts folded.

## Next steps (in order)
1. Install (build\install-local.ps1) once the app is closed; the owner tests the search.
2. On OK: push / merge. Release only if asked.

## Key files
picture_finder.py, app.py (_set_pages, _tell_lost_pictures, _find_lost_pictures, _put_back_pictures)
