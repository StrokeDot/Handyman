Written by: HENRY II · Date: 2026-12-11

# HANDOFF-005
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-004 (on branch `prototype/hand-template`)

## Current state
NOT PUSHED: branch `fix/book-design-freeze` (from `main`), commits `7b79562`, `6792fad`, `addb4f1`, `f791a75`, `c09827a`, `1c9c0f1`, `424f862`, `1ed570e`, `b352990`, `77fe481`, `4c1616d`, `8fbfeec` + handoff updates.
- Branch `prototype/hand-template` (HENRY IV's hand work, HANDOFF-003/004, FEEDBACK-002/003) untouched and still NOT PUSHED.
- New build installed in `%LOCALAPPDATA%\Programs\MotionCraft` (still says 0.31.0; version not bumped).
  Backup of the old install: `%LOCALAPPDATA%\Programs\MotionCraft-0.31.0-backup`.
  Roll back: delete `MotionCraft`, rename the backup to `MotionCraft`.
- Owner has not tested yet.

## What I did
1. Freeze after "Change book design..." -> Save. The log (`%APPDATA%\MotionCraft\logs\live_view.log`, last entry Nov 7) had nothing about it.
   Measured on a copy of the owner's book (scratch script, real data untouched):
   - `cover_shape.filled` (live view fills transparent cover pixels): ~3 s per cover x 4 = 11.6 s, on the UI thread,
     and redone on every save because the cache key used the file date and save rewrites the files.
   - `image_fit.save_adjusted`: PNG max compression, 0.68 s per image, up to 10 images (~5.5 s) when the shape changes.
   Fixes: `cover_shape.py` push-pull fill (11.6 s -> 1.4 s) + cache keyed on file content; `image_fit.py` PNG quality 70
   (0.12 s per image, files ~10% bigger); `app.py` wait cursor while a saved design is applied.
   Test: `test_page_layers.py::test_filling_a_full_size_cover_is_quick_and_reused` (fails on the old code, passes now).
2. Main window pages (`app.py`, section "copy, paste, undo for pages"): Ctrl+C / Ctrl+V copy-paste the selected open-pages
   row onto another row, Delete/Backspace empties it (pages stay), Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z) undo/redo every page
   change (snapshot after each `_pages_changed`, 60 steps, reset when a project is opened). Test: `test_page_undo.py`.
   The Pictures window already had these keys.
   Then (owner: "if I apply zoom ... Control-z to go back, that's the whole point"), commit `f791a75`:
   Ctrl+Z / Ctrl+Y now undo EVERY change: all sliders, number boxes, choices, tick boxes (camera, zoom, timing,
   book...) plus pages, in one history (`_setup_undo`, `_commit_change`, `_restore_state`). A drag or wheel burst
   settles into one step after 0.4 s; 100 steps; opening a project resets it. Excluded: playback controls
   (scrub, speed, Repeat, Drag pages, Record turns, Page numbers), page count (part of the pages snapshot), the
   timeline panel (own undo). Live-view drag/wheel/reset change the sliders, so they are covered.
3. Local build setup (first time on this PC): `.venv` (Python 3.12, pinned requirements + pyinstaller 6.16.0, ~720 MB, gitignored),
   build output `build\dist\MotionCraft` (~670 MB, gitignored), installer script `build\install-local.ps1`
   (run in a real terminal: the Claude app sees a private copy of AppData).

4. Render "stuck" on "Starting Blender..." (commit `1c9c0f1`): Windows Security Controlled folder access is ON and
   blocked `MotionCraft.exe` creating `%USERPROFILE%\Videos\MotionCraft` (Defender event 1123, 07:41). The
   PermissionError killed `RenderWorker.run` silently (no Blender ever started). Now `run()` catches errors and
   shows a plain message (`test_render_errors.py`). Owner decided: they allow MotionCraft in Windows Security
   themselves and keep saving to Videos\MotionCraft. No AI changed the PC setting.

5. Render vs live view, middle of the open book (commit `1ed570e`): the render showed a light-brown band down
   the gutter. Proven with single stills (scratch, bundled journal, frame 942): it is `SpineCore` (back of the
   text block, material `TextBlockBack`, lit mid-brown) seen through a real gap between the left and right top
   pages (hiding it shows black). Not the `Joint` strip (hiding that changed nothing). Both views use the same
   `G.sheet_state`, so the gap is in the shared shape; the live view just shows it as a thin dark line. Fix:
   `TextBlockBack` now deep shadow brown. NOT done: narrowing the gap itself (changes the shared shape; owner to
   judge the new render first).

- Gutter, real cause (`b352990`, journal_scene.py `spine_coords`/`core_coords`): when open, the 8 mm spine leather was offset *upward* from the hump, so its inner face (and the filler) rose ~5 mm above the pages' bound edges and covered ~4 px of each page = the dark band. Now the thickness goes under the hump as the spine rolls open (`G._spine_roll`). Proven with stills: band 10 px -> 2 px, same as live view. Earlier darker core colour (1ed570e) kept.
- Busy note (`77fe481`, app.py `_busy_show/_busy_tick/_busy_hide`): after "Change book design..." Save, a note in the middle of the window ("Changing the book size..." / "Saving the book design...") with seconds counting, repainted between steps. Owner asked for it.
- Installed; backup `MotionCraft-0.31.0-backup-20261211-1038`.
- BUG I made in `77fe481`: note stored as `self._busy`, but Studio already has a method `_busy()` (render buttons) -> AttributeError on Save, wait cursor stuck, save after the dialog cut short. Fixed in `4c1616d` (renamed `_busy_note`, all work inside try/finally); test_busy_note.py fails on the old code. Installed; backup `MotionCraft-0.31.0-backup-20261211-1102`.

- Loose line beside the rising cover (`8fbfeec`): the static 'Joint' strip (built for the open book's groove at J_OPEN) lay out beside the book while the cover rose. Proven by rendering frame 102 of the owner's own job (Videos\MotionCraft\Render_2026-12-11_11-06-17\job_0.json) at 1920x1080 with/without it. Now hidden in the render loop until `G._spine_roll(theta) >= 0.999`. Installed; backup `MotionCraft-0.31.0-backup-20261211-1229`. Owner says the blue diagonal on the first page (cover's sun shadow) is fine.

## Decisions and why
- Faster code instead of a background thread: simplest fix that removes most of the wait (KISS); ~3 s of work remains, with a wait cursor.
- Delete empties pages instead of removing them: removing shifts every later page; emptying is safer and undoable.
- Undo is snapshot-based over the widgets, not per-feature code: covers every setting with little code. Text boxes and the book design dialog are not in it.

## Open problems
- `test_app_smoke.py` fails on `main` already (`job['opening_style'] == 'standard'`), not caused by this work.
- Saving a design still does ~3 s of work on the UI thread (the wait cursor shows it).

## Next steps
1. DONE: `1ed570e` build installed. Backups in `%LOCALAPPDATA%\Programs`: `MotionCraft-0.31.0-backup` (original),
   `-20261211-0752` (first fix build), `-20261211-0823` (`1c9c0f1` build). Backups: `MotionCraft-0.31.0-backup` (original 0.31.0) and `MotionCraft-0.31.0-backup-20261211-0752` (first fix build).
2. Owner tests: change book design (incl. a shape change), zoom/camera then Ctrl+Z/Ctrl+Y, the page keys.
3. On OK: push `fix/book-design-freeze`, merge to main; release only if asked (bump `APP_VERSION`).

## Security
No new inputs, network or permissions. Undo/clipboard live in memory only.
