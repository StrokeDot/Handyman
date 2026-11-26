# HANDOFF-002
Date: 2026-11-26 · Written by: HENRY II · Previous: HANDOFF-001

## Current state
NOT PUSHED: the commit that adds this setup (docs only; no app code changed).
- App unchanged: v0.31.0, installed in `%LOCALAPPDATA%\Programs\MotionCraft`.
- The code now lives in D:\Programs\MotionCraft: a fresh clone of StrokeDot/Handyman
  `main` at `8267317`. The old checkout in DeepSeek's workspace
  (`Documents\deepseek-harness\default-workspace\Handyman`, version 0.6.22, 104
  commits behind) was left untouched. Its one untracked file, `test_arrangement.py`,
  is not on `main`.

## What I did this session
- Cloned the repo into D:\Programs\MotionCraft (the owner wants all code under D:\Programs).
- AGENTS.md: shared rules on top, MotionCraft's own rules below. CLAUDE.md now only
  points to AGENTS.md. HANDOFF.md moved unchanged to handoffs/HANDOFF-001.md.

## Decisions made
Three older MotionCraft rules conflicted with the owner's rules from 26 Nov and were
replaced:
1. "After every change update HANDOFF.md, push it to main, copy it to
   `%APPDATA%\MotionCraft\HANDOFF.md`, send it to the owner": replaced by the numbered
   handoff chain and "push only with the owner's OK". The copy in AppData was left as it is.
2. "Routine releases are pre-approved": replaced by "every release needs the owner's OK".
3. "Render the full animation as video and review every frame before saying it's
   done": replaced by the per-case testing rule. The owner watches and judges
   animations, because tokens are limited.
The owner can restore any of them.

## Open problems
1. Moving the installed app to D:\Programs\MotionCraft. It can't be done by hand: the
   installer always installs to `%LOCALAPPDATA%\Programs\MotionCraft`
   (`DefaultDirName`, `UsePreviousAppDir=no`), so the next in-app update would put it
   back. It needs a small installer change (remember the folder chosen, then reinstall
   once into D:\Programs\MotionCraft) and a release, so it waits for the owner's decision.
2. The hand animation quality problems in HANDOFF-001 are still open.
3. Old DeepSeek checkout and `test_arrangement.py`: ask the owner whether to keep them.

## Next steps
1. Owner decides about moving the installed app (open problem 1).

## Key files
- `AGENTS.md`, `handoffs/`, `installer/motioncraft.iss`, `paths.py` (data locations)
