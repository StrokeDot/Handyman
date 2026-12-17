Written by: HENRY II · Date: 2026-12-17
# HANDOFF-020
Date: 2026-12-17 · Written by: HENRY II · Previous: HANDOFF-019

(Reserved by new-handoff.ps1, being written. If this line is still here, that session did not finish.)

## What I did (exact files)
- Book kind: "Book" is plain, "Journal" always has a strap (the checkbox is gone). templates.py `has_strap`, `_strap_image`; journal_dialog.py.
  It did nothing before because the live view never drew the strap and the cinematic opening left it out.
- The strap: journal_geom.py `strap_mesh`, `keeper_mesh`, `strap_grip`, `strap_u_at`. One bending strip, constant length, 66% of the cover's
  width (measured on the game's pictures), with a keeper loop. Same points in journal_live.py, journal_scene.py and the Blender export.
- Its leather is cut from the plainest band of the book's own covers (cover_shape.py `strap_leather`).
- Image "Source" button; book.json has `image_sources`. "Choose" opens in the source's folder.
- "Save project" saves with one click (Ctrl+S), "Save as" for another file, project name in the title (project_files.py, app.py). 5 older
  copies per project in Backups\. Opening another project or New book offers to save changes first.
- nav_ball.py: Blender's axis ball in the live view. Tests: test_save_project.py, test_journal.py.
- With the hand on, the planned motion undoes the strap, then the captured game motion takes over (journal_scene.make_hands).

## Current state
NOT PUSHED: 4708bc1 plus everything before it, branch fix/book-design-freeze. Installed locally; backup MotionCraft-0.31.0-backup-20261217-1549.
Tests: 218 passed, 1 old failure (test_sheet_layout ... resting_block).
Looked at stills only (live view and Blender draft, on a copy of the book). Not tested: the installed app, playback, a saved .blend.
Owner's book.json: sources of 7 pictures noted (matched by comparing them, all in MotionCaptureProject\Book Design); kind is still "book".
Backup beside it: book.json.bak. The front cover matches "logo3" and "logo3.3" equally; 3.3 was noted.

## Decisions and why
- First Save goes on in the project with the same book and pages (ArthurMorganBook), else a new file named after the book.
- The strap covers the logo: owner's choice. HENRY IV makes a new cover with a smaller logo at the top.

## Open problems
- The gloved hand does not close on the strap convincingly. Goes with the hand work.
- Strap sources stay as full paths in book.json: remove them before sharing a book folder.
- build\install-local.ps1 installs the OLD build\dist folder. Use build\install-from-dist.ps1.

## Next steps
Owner tests. Then the new cover goes in with "Choose". Then the strap in Book_Hands_03 and the left thumb (3D hands HANDOFF-055).
