Written by: HENRY II · Date: 2026-12-22

# HANDOFF-023
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-022

## What the owner wants
- MotionCraft "is very basic": make it look as refined as StrokeScribe. Owner approved: StrokeScribe's style,
  everything in the same place, every feature kept, and MotionCraft keeps its own gold as the one accent colour.

## Current state
- Pushed on the owner's OK: 82d7b90 (branch fix/closeup-zoom-500). Nothing merged into main, APP_VERSION unchanged: no release.
- Rebuilt with PyInstaller and installed to %LOCALAPPDATA%\Programs\MotionCraft (unins000.* kept). Backup:
  MotionCraft-0.31.0-backup-20261222-look beside it; to roll back, close MotionCraft and copy it back.
- Not started by me. Owner to check the whole window, the four right tabs, the dialogs (book design, pictures and
  text) and that the Live 3D view still shows.

## What I did (exact files)
- app.py `APP_STYLE`: StrokeScribe's graphite colours (#101113 window, #1A1B1E panels, #26282C buttons), gold
  #D08A2C only for Render video, what is chosen, focus and sliders. Flat 8 px buttons; the brown "accent" blocks
  are now quiet buttons with gold text; view switch (Live view / Rendered picture / True shape) and the right tabs
  are soft pills; flat section titles ("1 · Your book", "2 · Pages") with a thin line instead of outlined boxes;
  inputs, lists, menus, tooltips, scrollbars, progress bar and splitters like StrokeScribe. The selected page row
  has a dark gold highlight with a gold edge instead of a solid orange block.
- app.py `_build`: the top bar is a rounded card (`topBar`); left and centre are rounded panels (`_panel()`), the
  right tabs one too (`sideTabs`). `apply_theme` palette and the checkbox style in `main()` use the same colours
  (checkboxes gold instead of blue).
- assets/spin_up/down(_disabled).png: arrow pictures copied from StrokeScribe for dropdowns and number boxes.

## Checks
- Hidden render of Studio before/after (Windows platform plugin, WA_DontShowOnScreen, throwaway settings): all tabs.
- test_*.py: 226 passed, 1 failed (test_sheet_layout first_visible_right_sheet..., failed the same before).

## Rollback
- Installed: copy the backup folder back. Code: `git revert 82d7b90`.
