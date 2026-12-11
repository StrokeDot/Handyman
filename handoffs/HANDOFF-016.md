Written by: HENRY II · Date: 2026-12-11

# HANDOFF-016
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-015

## What I did (exact files)
- Owner report: the "pictures could not be found" message came back after he had found them.
  The settings saved in the registry dated from 18:43 (a picture export, which also saves);
  later closes had not saved. I could not reproduce it from source: a close with a copy of his
  state saves fine (test_close_saves.py). Note that reads of HKCU from this agent may show the
  desktop app's private copy of the registry.
  So instead of relying on closing:
  - `app._save_settings` runs a moment after every change (from `_commit_change`, 0.4 s after
    typing settles) and after undo/redo. Reading the state, the registry save and the file save
    each have their own error catch.
  - `_save_failed` writes failures to `%APPDATA%\MotionCraft\logs\app.log` (kept under 1 MB) and
    shows them in the status line.
- `project_files.py` (new):
  - The projects folder is `Documents\MotionCraft Projects` (the real Documents, also when it
    has moved).
  - `write_autosave` writes `Last work (saved automatically).hmproj` without ever leaving a half
    file.
  - Before overwriting, it keeps an older copy in `Backups\` at most every 10 minutes, and keeps
    5.
  - At startup `_load_settings` reads that file first, then the registry.
  - Save project… and Open project… always start in the projects folder.
- `conftest.py` (new): all tests use temp APPDATA, temp INI settings and a temp projects folder
  (env `MOTIONCRAFT_PROJECTS`). Autosave would otherwise write the owner's real settings.
- `test_close_saves.py`, `test_project_files.py` (new); `test_save_steps.py` builds its own steps.
- Commit af49f25.

## Current state
NOT PUSHED: af49f25 plus everything in HANDOFF-011..015, on branch fix/book-design-freeze.
Installed locally. Tests: 201 pass, 1 old failure.

## Open problems
- Why closing did not save in the installed app is still unknown. If `logs\app.log` shows an
  entry, read it first.
- `%APPDATA%\MotionCraft\logs\live_view.log` is 79 MB and never trimmed (from November; old bug).
  Ask the owner before deleting it.
- If Windows "Controlled folder access" blocks Documents, the file save fails (logged and shown)
  but the registry save still works.

## Next steps (in order)
1. Owner: start the app, use Search this PC once, close, start again. No message should appear,
   and `Documents\MotionCraft Projects` should hold the automatic save.
2. On OK: push / merge. Release only if asked.

## Key files
project_files.py, app.py (_save_settings, _save_failed, _load_settings, _projects_folder), conftest.py
