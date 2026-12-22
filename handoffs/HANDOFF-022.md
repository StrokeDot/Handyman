Written by: HENRY II · Date: 2026-12-22

# HANDOFF-022
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-021

## What the owner wants
- "Create a proper intro, a Scriptoria intro like when you open the app" for StrokeScribe and MotionCraft, then push.

## What I did
- intro.py (new, same file as StrokeScribe's): dark screen, "MOTIONCRAFT" in big letters with a gold line, the book
  icon moves over them like a pen writing them (1 s), soft gold glow. Copied from Scriptoria's opening (index.html).
- app.py: only when started as the program (`__main__`, not when tests import it), the QApplication is made at the
  top (same AA_ShareOpenGLContexts and Chromium flag as main()), the intro shows, and the app's modules load in a
  background thread while the pen writes. main() reuses that QApplication; the intro fades out after w.show().
  WebEngine is still not imported early.

## Current state
- Branch fix/closeup-zoom-500 pushed to origin on the owner's request (also carries HENRY I's zoom/save commits).
  Nothing merged into main and APP_VERSION unchanged: no release.
- Rebuilt with PyInstaller and installed to %LOCALAPPDATA%\Programs\MotionCraft (unins000.* kept). Backup:
  MotionCraft-0.31.0-backup-20261222-intro beside it; to roll back, close MotionCraft and copy it back.
- Not started by me. Owner to check: the intro, and that the Live 3D view still shows (QApplication is made earlier).

## Checks
- test_*.py: 226 passed, 1 failed (test_sheet_layout first_visible_right_sheet..., fails the same without this change).
- Offscreen render of the finished intro: layout and glow right.

## Later the same day
- Owner: "make also the MotionCraft to open full screen". main() now calls showMaximized() (1440x860 stays as the
  un-maximized size). Rebuilt and installed; backup MotionCraft-0.31.0-backup-20261222-maximized. Pushed.
- Owner also wants the UI of MotionCraft and StrokeScribe to look better; MotionCraft "is very basic", so more
  freedom there; StrokeScribe is "more refined already". Not started yet: planned for fresh sessions.
