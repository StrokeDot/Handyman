Written by: HENRY II · Date: 2026-12-11

# SPEC-001: Flexible export and open/close anywhere
Date: 2026-12-11 · Written by: HENRY II · Status: agreed

## What
1. Page marks: numbered ticks on the play slider where each page turn starts.
2. Export part of the animation: from/to by page, by seconds, or "use where the slider is"; default all.
3. Export this picture: one PNG of the moment the slider is on (same look and size as the video,
   transparent), saved to the output folder, which then opens. For drawing on in StrokeScribe.
4. Open and close blocks on the timeline, anywhere, any number of times:
   - Close: "turn pages back, then close" (one quick riffle ~1.5 s, cover ~1 s) or "close as it is".
   - Open: "at the start" or "at page N" (cover and pages lift together, falls open at N).
   - A reopen defaults to the page it was closed at.
   Each block has Speed and Smoothness like the existing ones.
5. Make it obvious: owner said the existing timeline blocks are "not apparent to me in the program";
   make the design "more user friendly".

## Why
Owner draws on blank pages in StrokeScribe and needs those exact pictures, and wants to build
videos freely: "close the book, no matter where you are", "open the book where I want to".

## Done when
- [ ] Slider shows where each turn starts.
- [ ] One button saves the current frame as a PNG.
- [ ] Export makes only the chosen pages/seconds.
- [ ] Open/close blocks in both styles, in any order, in live view and render.
- [ ] The owner finds the timeline actions without being told where they are.

## Not doing
The hand during open/close (later). Sending pictures straight into StrokeScribe (later).

## Answers to my questions
- Q: page picture = camera view or flat art? -> A: camera view, same as the video.
- Q: which page? -> A: where the slider is.
- Q: close speed? -> A: riffle ~1.5 s, then cover ~1 s.
- Q: reopen page? -> A: where it was closed, changeable.
- Order of work: 1, 3, 2, 4.
