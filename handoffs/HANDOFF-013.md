Written by: HENRY II · Date: 2026-12-11

# HANDOFF-013
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-012

## What I did (exact files)
- `app.py`: `_state` saves `timeline_by_hand`; `_apply_state` calls the new `_restore_steps`,
  which brings back `clip_list` when the steps were made by hand. Older projects (no flag)
  rebuild the steps from their settings. At startup `_init_timeline` runs only when no steps
  were restored. Commit 405bb3c.
- `test_save_steps.py` (new): steps come back with the project; an older project rebuilds them.
  It uses INI settings in a temp folder, never the owner's real settings.

## Current state
NOT PUSHED: 405bb3c plus everything in HANDOFF-012 and HANDOFF-011, on branch
fix/book-design-freeze.
Installed locally; backup `MotionCraft-0.31.0-backup-20261211-2011`. Tests: 191 pass, 1 old failure.

## Decisions and why
- The flag is needed because older saves also hold a clip_list (built automatically).
  Restoring that list as "by hand" would stop the steps following the page count.

## Open problems
- Projects saved before this build don't have the flag, so their steps are rebuilt. The
  recovered project is one of them.
- From HANDOFF-012: the pictures folder is never trimmed, and the Hand section starts folded.

## Next steps (in order)
1. Owner tests everything since HANDOFF-011.
2. On OK: push / merge. Release only if asked.

## Key files
app.py (_state, _apply_state, _restore_steps), test_save_steps.py
