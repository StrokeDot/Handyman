Written by: HENRY II · Date: 2026-12-11

# HANDOFF-010
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-009

## Current state
NOT PUSHED: branch `fix/book-design-freeze`, everything in HANDOFF-005..009 plus `5807345` (+ this handoff).
- Installed (backup `MotionCraft-0.31.0-backup-20261211-1649`). Owner tested item 4 once and reported the bugs below.

## Owner's report and what I did (`5807345`)
- Deleted the "Close" block -> book stuck on page 1, animation restarted: the close had been added as many
  'turn_back' clips + 'close'; deleting only 'close' left the flips. Now ONE clip: `Clip('close', riffle=True)`,
  expanded in `clips.from_clips` (riffle_plan / riffle_frames, shared with the app). Test
  `test_close_with_pages_back_is_one_block`. List names: "Close the book (pages back first)" / "(keep the page)".
- Ctrl+Z did not undo timeline changes: snapshot now includes (hand-edited flag, edited_clips JSON);
  `_restore_state` restores them (panel set_clips, or `_init_timeline` when not hand-edited);
  `_timeline_changed` commits one step.
- Space = play/pause (window QShortcut; text boxes keep their spaces).
- Picture without video "not in Export": Export tab box "A picture instead of a video": Show = where the play
  bar is / the open book after page turn N (0 = just opened) + "Export picture (PNG)" (`_build_picture_box`,
  `_picture_frame`, `_export_picture(frame)`).

## Open problems
- Owner: the Animation tab is "confusing still", "can be way better how it's presented" (SPEC-001 item 5).
  Next session: redesign the timeline panel (plain words, seconds not frames, clearer actions).
- Hands/strap not planned for open/close. test_sheet_layout pre-existing failure. Many backups.
- Not seen by me in the app (owner tests).

## Next steps
1. Owner tests the fixes. 2. Item 5: a friendlier Animation tab (ask the owner 2-3 questions first).
3. On OK: push branch, merge to main.
