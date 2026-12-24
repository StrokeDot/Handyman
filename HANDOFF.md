Written by: HENRY II · Date: 2026-12-24

# MotionCraft: living handoff
Update this one file at the end of a session. Don't add HANDOFF-0NN or FEEDBACK-0NN files.
Keep it under 80 lines. An open item leaves only when it is done or the owner drops it; say which in the log.
Older versions: git log -p -- HANDOFF.md. Before that: the handoffs folder (H = HANDOFF, F = FEEDBACK), read only.

## What the owner wants
- Book page-turn videos at Red Dead Redemption 2 journal quality, later with their own hands turning the pages.
- "Eventually we're going to add more things like hands, pen, and maybe other things": the window must have a place
  for them from now on (2026-12-23). Mockup 2 approved: Scene tab now, pen and timeline rows when they really work.
- The look must be a change they can see: the first restyle (82d7b90, same places, new colours) "I don't see it".
- Plain words, features easy to find ("not apparent to me", "confusing still" about the old Animation tab, F006, F009).
- Never lose their work or ask twice for the same pictures (F011, F014). Undo covers everything (F004).
- Tokens are limited: the owner watches and judges animations and tests the app (F001).
- Opening screen: "too much brightness in the background of the logo … it doesn't blend well" (2026-12-23).
- Ready-made book types (2026-12-23): "Arthur Morgan diary type", "a normal rich poor type book, how it looks when it's
  printed" (read as: a printed paperback like Rich Dad Poor Dad), "maybe the Bible a little bigger". Still 20 pages, sizes
  still changeable. Pictures must crop to the chosen book inside the program, never stretched.
- The strap may cover the logo; a cover with a smaller logo at the top is to come from HENRY IV (F018).
- 2026-12-24: liked the phone openings and wants the same kind here, full screen, "try to give each of them a personality".
- 2026-12-24 on the opening: "7.5 out of 10 ... Very nice". The app loads long, so it may last longer; book to logo "more smooth".
- **Book templates (2026-12-24):** "we need to build already the templates for the books. They have to be fixed for the program":
  small Bible, big Bible ("same can be for religious book"), normal paper book, diary. Then their own hands on them.

## Current state
- NOT PUSHED: 8a794b4, 8be48fb and this file, **branch feature/book-templates** (own folder D:\Programs\MotionCraft-book-templates, cut from feature/book-types;
  not merged into anything). The four templates stand first in "Book type" (Change book design). New per book: `block_mm`
  (all the paper) and `soft_cover`.
- **Thick books** (`journal_geom`, "thick books"): BK = the still paper, SPLIT = share of it on the left, set per frame from
  `scene.block_split` (where the cover opens; changes only while closed). BK = 0: every old book, same path and same pixels.
  Also in journal_live `_thick_book` and journal_scene `pose_thick`. Checked: tests in test_book_types, 5 frames old = new.
- Installed in %LOCALAPPDATA%\Programs\MotionCraft on 2026-12-24 08:40, built from that folder, not opened by HENRY II.
  Roll back: close MotionCraft, copy the content of MotionCraft-0.31.0-backup-20261224-0840 (beside it) over it.
- Also not pushed: bae0896, 74f491b, 4791096 (book types, crops) and this file, branch feature/book-types, which stands on 830205b (new layout),
  8f95a16, 395aa0a, 75e7e5a (glow), 8ceeaaa of fix/closeup-zoom-500, also not pushed. Nothing merged
  into main, APP_VERSION still 0.31.0, no release.
- **Book sizes: `resources/book_types.json`** (name, page and cover cm, board and paper mm, kind, source, what is a guess).
  The hand animations are tested on exactly these: change a number there only together with the Blender session.
  The first four = 3D hands `setup\book_sizes\templates4.json`. Books saved as the old "Bible" or "Paperback" keep their look.

## Open: the owner tests or decides
9. The four templates: thickness, opening at the start / middle / end, closing after some pages, the paper book's cover.
   To decide: Bible hard or soft leather, ribbon or not. Then push / merge.
8. Book types and crops in the real app: pick a type, own cover, spine, page and two-page picture, then another type.
1. The new layout in the real app (seen by HENRY II only in hidden pictures): menus, eyes, page list, hands on.
2. Push / merge to main / release.
7. The fainter glow on the opening screen (intro.py: GLOW, GLOW_REACH).
3. Old backups in Programs (7+): prune? (H006)
4. Move the installed app to D:\Programs\MotionCraft? Needs an installer change and a release. (H002)
5. Old DeepSeek checkout and test_arrangement.py: keep? (H002)
6. logs\live_view.log is 79 MB and never trimmed; ask before deleting, and give it a size limit. (H016)
- New opening (2026-12-24): a light opens a book, pages race, the screen turns like a page. Checked only as drawings, never seen on his real screen. `intro.py`, `test_intro.py`. Installed. Undo: `%LOCALAPPDATA%\Programs\MotionCraft-0.31.0-backup-20261224-0640`.
- Opening, round 2: 2.8 s, the drawn book lands exactly on the logo's book. Installed, only drawings checked. Undo: `MotionCraft-0.31.0-backup-20261224-0709`.

## Open: to do or find out
1. Pen and other objects in the shot, then a timeline with one row per object (mockup 2). Not started.
2. Hand quality: arm placement, page through the fingers mid-turn, the flip at the grab, release and return. (H001)
0. **Their own hands on the diary template** (SPEC-006 step 6 in 3D hands): `templates\templates.json`, 48 clips (46 to use), each with hands,
   covers, 10 sheets and strap per frame. Not started: needs a clip player in journal_scene, beside the glove. Skip `"use": false`.
   The paper cover does not bend yet; the leather strip inside a thick book has a flat colour in the live view.
3. Use the owner's own hands: live_hands.py and hand_scene.py need per-point skin colour and folds. (H019)
4. Hands take no part in Go to page, close and reopen steps (H009, H015); the glove does not close on the strap (H020).
5. test_sheet_layout.py::test_first_visible_right_sheet_stays_above_the_resting_block fails (since before H006).
6. Saving a book design blocks the window for ~3 s (H005). Live view off + edited steps: fallback ignores them (H008).
7. Why closing did not save in the installed app is unknown; read logs\app.log first (H016).
8. The pictures folder is never trimmed: saved projects may point at any copy (H012).
9. Remove the full strap paths from book.json before sharing a book folder (H020).

## Known limits, don't "fix" again
- Saved .blend files open only in the same or a newer Blender (H017).
- Projects saved before H013 have no "by hand" flag, so their steps are rebuilt.

## Decisions that still hold
- Crops: the original and its crop are kept (`image_crops` + `<place>_original.*` in the book folder; `crop` per page in a
  project; `fill` on a picture across pages). Cropped copies are remade from them (cache\crops, keeps 400), never cropped twice.
  The app's own paper, leather and spine still take any shape (plain surfaces). Old pages keep their look until the size changes.
- Hard covers can't be as small as the pages (min_cover); soft ones can (`soft_cover`, from 0.2 mm). The pocket paperback is still a 1 mm board.
- paper_mm: too thick or thin makes closing pages cut into each other (Bible at 1.0, square at 0.5 did); test_book_types checks it.
- Scene tab: one `_scene_row` per thing in the shot, its settings below. No "Add to scene" button and no eye for the
  book until they do something. The steps list stays first in the Animation tab.
- Hands: size, skin and sleeve are one setting for both; the left hand needs the right one. No hands in cinematic.
- Delete empties pages instead of removing them (removing shifts all later pages) (H005).
- "Open where it was closed" means where you were before closing (H015).
- Hand prototype stays apart until validated; key poses approved one at a time, not automatic fixing (H001).
- GitHub through `gh api` REST (H001). Every release needs the owner's OK (H002).

## Build and key files
- Build: `.venv\Scripts\python -m PyInstaller --noconfirm MotionCraft.spec`; install: `build\install-from-dist.ps1`
  (not install-local.ps1, it takes an old folder).
- app.py: `_build` (window), `_build_scene`, `_fold`, `APP_STYLE`. timeline_panel.py: steps. live_view.py: 3D view.
- Tests and scripts that open the window: `import conftest` before `import app` (throwaway settings, data, projects).

## Last 5 sessions (newest first; drop the oldest)
- 2026-12-24 II (3): four book templates, still page block, soft cover. 244 tests pass, the one known failure stays. Security: only
  numbers read from the book file, limited (block 80 mm at most); no new network, files or permissions. No open item closed. Lesson: none.
- 2026-12-24 II (2): opening polished from his ranking, installed; 15 ms clock. Security: nothing new. Same one known test failure.
- 2026-12-24 II: own opening, installed. Security: nothing new. Known failure stays: `test_first_visible_right_sheet_stays_above_the_resting_block`.
- 2026-12-23 HENRY II: book types and automatic crops (SPEC-005 of 3D hands needs the sizes). The old size list (A5, pocket
  notebook, tall, wide) and "stretch" are gone. Open source: nothing better than our own crop window. Security: a book's
  crop file is only read from its own folder; no new network or permissions. No open item closed. Lesson: none.
- 2026-12-23 HENRY II: fainter glow behind the opening logo, as in StrokeScribe; built and installed. Security: nothing new.
  No open item closed. Lesson: none.
- 2026-12-23 HENRY II: tests can no longer reach the real settings (conftest.py replaces QSettings; done and off the list).
  Real registry, projects and app data identical before and after a full run. App unchanged, no reinstall.
- 2026-12-23 HENRY II: new layout (830205b). No new network, file or permission use. My hidden-picture script saved over
  "Last work" in Documents\MotionCraft Projects; restored from the copy made just before (lesson in files-and-tests.md).
  Done and gone from the list: Hand section starts folded (H011; it is in the Scene tab now), smoke test failure (H005).
