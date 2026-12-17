Written by: HENRY I · Date: 2026-12-17
# HANDOFF-021
Date: 2026-12-17 · Written by: HENRY I · Previous: HANDOFF-020

## What I did
- Added a closer viewport range up to 500% (previously 250%) in app.py, camera_fit.py and journal_geom.py. Added test_zoom_range.py.
- Kept the existing Qt Ctrl+S binding and Save button in app.py. An untitled project now opens a naming/location dialog; cancel writes nothing. Named projects overwrite the same file in the existing .hmproj format via the established save path. Updated test_save_project.py.
- Changed nothing in the Blender scenes, book assets, project data, or unrelated working files. Preserved the prior branch and its local work.

## Current state
- Three files from the combined build are installed and hash-verified: MotionCraft.exe, _internal\camera_fit.py, _internal\journal_geom.py under C:\Users\Alejandro\AppData\Local\Programs\MotionCraft. The app was closed for installation and not started by me.
- Previous originals: C:\Users\Alejandro\AppData\Local\Programs\MotionCraft-zoom-save-backup-20261217-174521, with matching relative paths. To roll back, close MotionCraft normally and restore only those three files from that backup.
- Local branch fix/closeup-zoom-500, code commit c134e19 (base 539c3b8). Not pushed or released.

## Decisions and why
- Kept projection unchanged at 50-250%. Above the old ceiling use lens magnification for closer framing without moving the camera through the object. Classic and Journal were covered.
- Preserve the current filename and format after first save. Use the existing atomic project writer and backup behavior.

## Open problems and verification
- Focused related regressions passed (63 passed, 1 pre-existing test deselected). Final broad run reported 225 passed, 2 deselected; Windows Qt still exited abnormally at teardown, so that run was not a clean process exit.
- Excluded two baseline failures independently reproduced at the parent revision: test_the_axis_ball_looks_from_the_side_clicked and test_first_visible_right_sheet_stays_above_the_resting_block.
- Physical Ctrl+S worked in an isolated off-screen run but was not consistent across off-screen test runs. Kept a deterministic test that checks the real standard Save shortcut and exercises its signal, first-save cancel/name and later in-place save. Physical shortcut and zoom feel in the installed desktop UI remain for visual testing.

## Next steps
1. In MotionCraft, try the Zoom slider past 250% on the book, and Ctrl+S on a new test project and again after editing. No existing project is needed for the test.
2. Leave the two baseline failures and Qt teardown for separate work.

## Key files
app.py; camera_fit.py; journal_geom.py; test_zoom_range.py; test_save_project.py.
