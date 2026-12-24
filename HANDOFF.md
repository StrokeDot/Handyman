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
- 2026-12-24 on the opening: the name closer to the logo; never "all of a sudden" into the program. Round 3 was "not good": "you have a double zoom out,
  zoom in from the logo", and entering "should be a turning page, like a page going there".
- **Book templates (2026-12-24):** "we need to build already the templates for the books. They have to be fixed for the program":
  small Bible, big Bible ("same can be for religious book"), normal paper book, diary. Then their own hands on them.
- **2026-12-24:** "let's remove those old hands and let's add our new hands ... we made in Blender". About the brown strip beside a
  thick book's pages: they circled it, it looked wrong. "We don't need to follow all the laws of physics for the book ... as
  long as it looks coherent, it's okay." Worried about tokens and about a test picture with too much arm hair; the diary must
  wear its own cover, fitted with the app's crop tool, not the brown one.

## Current state
- NOT PUSHED: 8a794b4, 8be48fb, cedbc6d, 7d4330e (own hands) and this file, **branch feature/book-templates** (own folder D:\Programs\MotionCraft-book-templates, cut from feature/book-types;
  not merged into anything). The four templates stand first in "Book type" (Change book design). New per book: `block_mm`
  (all the paper) and `soft_cover`.
- **Thick books** (`journal_geom`, "thick books"): BK = the still paper, SPLIT = share of it on the left, set per frame from
  `scene.block_split` (where the cover opens; changes only while closed). BK = 0: every old book, same path and same pixels.
  Also in journal_live `_thick_book` and journal_scene `pose_thick`. Checked: tests in test_book_types, 5 frames old = new.
- **The owner's own hands** replaced the gloved ones (hand_scene, hand_capture, hand_bake, live_hands, my_hands, resources/hand are
  gone; in git before this commit). `own_hands.py` (numpy, shared) picks a clip per step and says where hands, pages, covers and
  strap are; `own_hands_scene.py` = render, `own_hands_live.py` = live view (bent on the graphics card, no Blender wait).
  Only books with the diary's shape (page and cover proportions; any cm) and 10 sheets; else the Scene tab says why.
  Switching them on raises a quicker opening / turn to 2.6 s / 4.5 s. Closing: the hands leave, the book shuts by itself.
- **PRIVATE: their hand data is only in %APPDATA%\MotionCraft\my_hands (356 MB, made from 3D hands `templates` with
  tools/hand/own_hands_export.py, _bake.py, _pack.py; `diary` = its blue covers). Never commit, ship or upload it.** A .blend saved from
  the app with the hands on contains them.
- Thick books: end paper inside the covers and on the hinge strip (a chosen inside picture wins).
- Installed in %LOCALAPPDATA%\Programs\MotionCraft on 2026-12-24, built from **this** folder (build here, not in D:\Programs\MotionCraft), not opened by HENRY II.
  Roll back: close MotionCraft, copy the content of MotionCraft-0.31.0-backup-20261224-1200 (beside it) over it.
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
- Opening (`intro.py`, `test_intro.py`), round 4 installed: no zoom anywhere (the drawn book has the logo's size from the start, the swell is gone);
  the whole screen turns as a real page in 1.5 s: bound left, lower corner first, bent, paper back, shadow on the program (`page_curve`, `opening`).
  It waits until the program is free (the first 3D picture blocks it about 1 s). The owner judges it.

## Open: to do or find out
0. Own hands, next: a closing movement (waits for the owner's film), other book sizes (SPEC-005 of 3D hands), a sleeve (the arm ends in
   a cut that shows when the book is small in the picture), arm hair in the live view. The paper cover does not bend yet.
1. Pen and other objects in the shot, then a timeline with one row per object (mockup 2). Not started.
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
- Hands: no size, skin or sleeve settings any more, only a ring on/off; the left hand needs the right one. No hands in cinematic.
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
- 2026-12-24 II (5): opening rounds 3 and 4, installed. 242 tests pass, the one known failure stays; the real window, off the screen: 100 pictures
  in 1.5 s, 15 ms apart. Security: nothing new. No open item closed. Lesson added: liked-animations.md (one zoom, a page is a page).
- 2026-12-24 II (4): own hands in, glove out, end papers, diary covers. Closed: own hands on the diary, H019, H009/H015/H020 and H001 hand items
  (they were about the glove). Security: reads only the private folder above; no network or permission change. Lesson: look at
  the owner's real book before a size check (theirs is diary-shaped at 9 cm).
- 2026-12-24 II (3): four book templates, still page block, soft cover. 244 tests pass, the one known failure stays. Security: only
  numbers read from the book file, limited (block 80 mm at most); no new network, files or permissions. No open item closed. Lesson: none.
- 2026-12-24 II (2): opening polished from his ranking, installed; 15 ms clock. Security: nothing new. Same one known test failure.
- 2026-12-24 II: own opening, installed. Security: nothing new. Known failure stays: `test_first_visible_right_sheet_stays_above_the_resting_block`.
