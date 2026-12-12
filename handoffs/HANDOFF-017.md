Written by: HENRY II · Date: 2026-12-12

# HANDOFF-017
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-016

## What I did (exact files)
- Owner request: save the book design as a Blender file to give to any AI for another animation.
  Export tab, new box "Blender file": "Save the book and its opening" and "Save the whole animation".
- blend_export.py (new, runs inside Blender): runs the engine's own main() with a Recorder, which
  notes each frame instead of drawing it, then writes keyframes and shape keys. Pictures are packed
  under plain names, a text "READ ME" explains parts, sizes and timing, and the unit scale gives
  real cm when the book has a size (journal books always do).
- book_scene.py, journal_scene.py: main(recorder=None), returns the scene. Rendering is unchanged.
- blender_bridge.py: opening_only() (the owner's own opening, no turns, hands or camera move);
  scene_script() picks blend_export.py when the job has blend_path.
- app.py: _build_blend_box, _export_blend, _blend_done; a blend job always uses one Blender.
- release.yml and MotionCraft.spec (the spec is git-ignored, local only) ship blend_export.py.
- test_blend_export.py (new). Commit 341b7dc.

## Current state
NOT PUSHED: 341b7dc plus everything in HANDOFF-011..016, on branch fix/book-design-freeze.
Installed locally; backup MotionCraft-0.31.0-backup-20261212-0816. Tests: 205 pass, 1 old failure
(test_sheet_layout ... resting_block).
Checked without a window, on a copy of the owner's project: the saved files reopened and compared
with the engine at sampled frames, largest difference 0.00026 page widths (whole animation, hands
and classic book too). Opening file: 23 MB, 4 s. Whole animation (2475 frames): 103 MB, 90 s.
The owner has not tried the buttons yet.

## Decisions and why
- "Only the dimensions that include the opening" was read as: the book design plus its opening.
- Shape keys are thinned (TOLERANCE 0.0002 page widths, under half the gap between sheets).
- The opening file keeps the owner's camera, placement, scale and page pictures.
- "What to export" (a part of the video) is ignored: the second button always saves everything.

## Security
- Pictures no longer carry this PC's folder paths. Blender still writes a Documents folder path
  (with the Windows user name) in the file. Page pictures are in the file: share it knowingly.

## Open problems
- Files open only in the same or a newer Blender than the one that saved them.
- HANDOFF-016's open problems still stand.

## Next steps (in order)
1. Owner: Export tab, try both buttons, open the files in Blender.
2. On OK: push / merge. Release only if asked.

## Key files
blend_export.py, blender_bridge.py (opening_only, scene_script), app.py (_export_blend)
