Written by: HENRY II · Date: 2026-12-17
# HANDOFF-019
Date: 2026-12-17 · Written by: HENRY II · Previous: HANDOFF-018

## What I did (exact files)
Brought the owner's own two hands in. The app does NOT use them yet, as the owner asked.
- `my_hands.py` (new): `MyHands().posed('R'|'L', frame)`, `.skin(frame)` (knuckles paler, tips pinker, joint lines flatten), pictures, named moves.
- `tools/hand/my_hands_export.py` (new): makes the data from a copy of 3D hands\Hands_Connected_Rig.blend.
- `test_my_hands.py` (new, 6 tests). `.gitignore`: `my_hands/`.
- Data in `my_hands\` (private, never commit or ship): hand.npz, moves.npz, colour/relief/roughness.png, my_hands.blend (both hands with rig).

## Current state
NOT PUSHED: 323e113 plus everything before it, branch fix/book-design-freeze. Nothing built or installed.
Tests: 211 passed, 1 old failure (test_sheet_layout ... resting_block).
24,979 points, 4 ms per hand and frame. Against Blender: under .5 mm in 7 of 9 checked frames; in the fist up to 6 mm, in the deep creases.

## Open problems
The live view (live_hands.py) and the render (hand_scene.py) need work to use this: per-point skin colour and folds are new to them.
AGENTS.md was already changed by the rules sync, not by me.

## Next steps
Owner decides when the app should use them: live view first, then the render.