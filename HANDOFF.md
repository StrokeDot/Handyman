Written by: HENRY II · Date: 2026-12-23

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
- The strap may cover the logo; a cover with a smaller logo at the top is to come from HENRY IV (F018).

## Current state
- NOT PUSHED: 830205b (new layout) and the handoff commit after it, branch fix/closeup-zoom-500. Nothing merged
  into main, APP_VERSION still 0.31.0, no release.
- Installed in %LOCALAPPDATA%\Programs\MotionCraft on 2026-12-23. Backup beside it:
  MotionCraft-0.31.0-backup-20261223-0610. Roll back: close MotionCraft, copy that folder's content over it.

## Open: the owner tests or decides
1. The new layout in the real app (seen by HENRY II only in hidden pictures): menus, eyes, page list, hands on.
2. Push / merge to main / release.
3. Old backups in Programs (7+): prune? (H006)
4. Move the installed app to D:\Programs\MotionCraft? Needs an installer change and a release. (H002)
5. Old DeepSeek checkout and test_arrangement.py: keep? (H002)
6. logs\live_view.log is 79 MB and never trimmed; ask before deleting, and give it a size limit. (H016)

## Open: to do or find out
1. conftest.py, test_close_saves.py and test_save_steps.py do NOT protect the real settings: QSettings(company, app)
   uses the registry whatever setDefaultFormat says. Only test_app_smoke.py is fixed (it replaces app.QSettings).
2. Pen and other objects in the shot, then a timeline with one row per object (mockup 2). Not started.
3. Hand quality: arm placement, page through the fingers mid-turn, the flip at the grab, release and return. (H001)
4. Use the owner's own hands: live_hands.py and hand_scene.py need per-point skin colour and folds. (H019)
5. Hands take no part in Go to page, close and reopen steps (H009, H015); the glove does not close on the strap (H020).
6. test_sheet_layout.py::test_first_visible_right_sheet_stays_above_the_resting_block fails (since before H006).
7. Saving a book design blocks the window for ~3 s (H005). Live view off + edited steps: fallback ignores them (H008).
8. Why closing did not save in the installed app is unknown; read logs\app.log first (H016).
9. The pictures folder is never trimmed: saved projects may point at any copy (H012).
10. Remove the full strap paths from book.json before sharing a book folder (H020).

## Known limits, don't "fix" again
- Saved .blend files open only in the same or a newer Blender (H017).
- Projects saved before H013 have no "by hand" flag, so their steps are rebuilt.

## Decisions that still hold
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
- A hidden picture of the window needs MOTIONCRAFT_PROJECTS and APPDATA set to temp folders and app.QSettings replaced.

## Last 5 sessions (newest first; drop the oldest)
- 2026-12-23 HENRY II: new layout (830205b). No new network, file or permission use. My hidden-picture script saved over
  "Last work" in Documents\MotionCraft Projects; restored from the copy made just before (lesson in files-and-tests.md).
  Done and gone from the list: Hand section starts folded (H011; it is in the Scene tab now), smoke test failure (H005).
- 2026-12-22 HENRY II: StrokeScribe look, opens maximized, opening screen (H022, H023).
- 2026-12-17 HENRY I: zoom to 500 %, first save asks for a name (H021).
- 2026-12-17 HENRY II: journal strap, save without questions, axis ball (H020); owner's hands in the project (H019).
- 2026-12-13 HENRY IV: new icon (H018).
