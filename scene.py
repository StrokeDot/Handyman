"""Scene and timeline core: one place that answers "where is everything at time t?".

A Scene owns the book's layout and its timeline of page turns. ``evaluate(frame)``
returns the pose of everything at that frame — the front cover's angle and slide, and
each turning sheet's progress — plus the camera's progress through the shot.

The live 3D view and the Blender export both read this same answer, so what you see in
the app is exactly what gets exported. This is step 1 of the rebuild: it reproduces
0.5.0's behaviour, and later steps (real pages, turn-to-page clips, dragging, the hands)
build on the same Scene.
"""
import book_model as bm
from clips import Clip, ClipTimeline, clip_from_dict, ease_smooth


# V9's opening pose relative to its reading pose. Offsets are in page widths
# and angles are degrees, so this can play on any of the app's book templates.
CINEMATIC_POSES = (
    (0.00, (-.035, .055, -.065), (-24., -11., 11.)),
    (0.20, (-.060, .045, -.035), (-30., -20., 15.)),
    (0.42, (-.025, .049, -.020), (-24., -16., 12.)),
    (0.62, (.020, .052, -.030), (-12., 7., 4.)),
    (0.79, (.015, .036, -.021), (-2., 5., -1.)),
    (0.91, (.010, .010, .006), (1.2, -1.4, .4)),
    (1.00, (0., 0., 0.), (0., 0., 0.)),
)


def cinematic_opening(progress, smoothness):
    """A small peel, the main swing, then the last few degrees of settling."""
    def phase(start, end):
        return ease_smooth((progress - start) / (end - start), smoothness)

    return (18 * phase(.22, .46) + 159 * phase(.41, .88) + 3 * phase(.90, 1.0)) / 180


def cinematic_book_pose(progress, page_width):
    for (start, offset, rotation), (end, next_offset, next_rotation) in zip(
            CINEMATIC_POSES, CINEMATIC_POSES[1:]):
        if progress <= end:
            t = ease_smooth((progress - start) / (end - start))
            return (tuple(page_width * (a + (b - a) * t) for a, b in zip(offset, next_offset)),
                    tuple(a + (b - a) * t for a, b in zip(rotation, next_rotation)))
    return CINEMATIC_POSES[-1][1:]


class Scene:
    def __init__(self, turns, page_aspect=1.4, open_at=0.04, fps=30, start_hold=0.8,
                 turn_seconds=1.4, pause=0.8, end_hold=1.5, open_seconds=0.0, slide=True,
                 page_count=None, smoothness=1.0, recorded_clips=None, clip_list=None,
                 opening_style='standard'):
        self.slide = bool(slide)
        self.smoothness = float(smoothness)
        self.opening_style = 'cinematic' if opening_style == 'cinematic' else 'standard'
        # Physical model: every configured sheet exists. start_index sheets are already flipped
        # left (state 1.0), the next `turns` sheets animate, the rest stay right (state 0.0).
        self.start_index = 0
        self._splits = None                  # see block_split
        self.page_count = int(page_count) if page_count else 0
        if clip_list is not None:
            clips = [clip_from_dict(d) for d in clip_list]
            # sheets the clips move (turns, turn backs, opening at a page)
            self.turns = ClipTimeline.from_clips(clips, fps).turns
            if page_count:
                # Sheets already flipped on the left when the animation starts. Floor, not round:
                # a near-zero opening position must mean ZERO left sheets.
                self.start_index = int(float(open_at) * int(page_count))
                self.page_count = int(page_count)
                self.layout = bm.SheetLayout(page_aspect, page_count, self.start_index, self.turns)
            else:
                self.layout = bm.Layout(page_aspect, self.turns, open_at)
            self.turns = self.layout.turns   # follow any clamping the layout applied
            self.timeline = ClipTimeline.from_clips(clips, fps, round(float(end_hold) * float(fps)))
        else:
            extra = list(recorded_clips or [])
            self.turns = int(turns) + len(extra)
            if page_count:
                # Sheets already flipped on the left when the animation starts. Floor, not round:
                # a near-zero opening position must mean ZERO left sheets.
                self.start_index = int(float(open_at) * int(page_count))
                self.page_count = int(page_count)
                self.layout = bm.SheetLayout(page_aspect, page_count, self.start_index, self.turns)
            else:
                self.layout = bm.Layout(page_aspect, self.turns, open_at)
            self.turns = self.layout.turns   # follow any clamping the layout applied
            self.timeline = ClipTimeline(self.turns - len(extra), fps, start_hold, turn_seconds,
                                         pause, end_hold, open_seconds, smoothness=self.smoothness)
            for rc in extra:
                self.timeline.add_turn_clip(Clip(
                    'turn', 0, int(rc.get('duration', self.timeline.turn)),
                    smoothness=float(rc.get('smoothness', self.smoothness))))

    # The timing and page stack, exposed to the renderers and the tests.
    @property
    def fps(self):
        return self.timeline.fps

    @property
    def frames(self):
        return self.timeline.frames

    def opening(self, frame):
        """Front-cover opening progress (0 = closed, 1 = open)."""
        return self.timeline.opening(frame)

    def turn_start(self, k):
        return self.timeline.turn_start(k)

    def progress(self, frame, k):
        """Turn progress (0..1) of the k-th turning sheet."""
        return self.timeline.progress(frame, k)

    def sheet_levels(self, k):
        """Spine heights (right, left) of the k-th turning sheet."""
        return self.layout.sheet_levels(k)

    def cover_pose(self, progress):
        """Cover and whole-book pose, also used when dragging the cover in the live view."""
        cinematic = self.opening_style == 'cinematic'
        lift = cinematic_opening(progress, self.smoothness) if cinematic else progress
        angle, slide = self.layout.opening(lift, slide=self.slide,
                                           smoothness=0.0 if cinematic else self.smoothness)
        return dict(cover_progress=progress, cover_angle=angle, cover_slide=slide,
                    opening_style=self.opening_style,
                    book_motion=cinematic_book_pose(progress, self.layout.page_w) if cinematic else None)

    def block_split(self, frame):
        """Where a thick book's still pages are parted (0 = all on the right, 1 = all on the left):
        as far through the book as its pages are when the cover opens. It stays so until the book has
        been closed; the closed pile looks the same wherever it is parted, so nothing jumps."""
        if not self.page_count:
            return 0.0
        if self._splits is None:
            def share(f):
                done = sum(1.0 if k < self.start_index else self.progress(f, k - self.start_index)
                           for k in range(self.start_index + self.turns))
                return done / self.page_count
            closed = [self.opening(f) <= 1e-6 for f in range(self.frames)]
            starts = [f for f in range(1, self.frames) if closed[f - 1] and not closed[f]]
            # (first frame it holds for, share): from the first frame the book is closed again
            self._splits = [] if closed and closed[0] and starts else [(0, share(0))]
            for f in starts:
                a = f - 1
                while a > 0 and closed[a - 1]:
                    a -= 1
                self._splits.append((a, share(f)))
        return next((s for a, s in reversed(self._splits) if frame >= a), self._splits[0][1])

    def evaluate(self, frame):
        """Everything's pose at `frame`. Both renderers draw from this one answer."""
        # One state entry per PHYSICAL sheet, so state and geometry arrays always match.
        # Sheets before the start are already left; scheduled sheets animate; the rest stay right.
        sheet_progress = []
        for k in range(self.page_count):
            if k < self.start_index:
                sheet_progress.append(1.0)
            elif k < self.start_index + self.turns:
                sheet_progress.append(self.progress(frame, k - self.start_index))
            else:
                sheet_progress.append(0.0)
        if not sheet_progress:
            sheet_progress = [self.progress(frame, k) for k in range(self.turns)]
        cover = self.cover_pose(self.opening(frame))
        first_end = getattr(self.timeline, 'first_open_end', lambda: None)()
        if first_end is not None and frame > first_end >= 0:
            # opening or closing again later: the book stays where it is (no slide, no fly-in)
            angle = self.layout.opening(self.opening(frame), slide=False, smoothness=self.smoothness)[0]
            cover = dict(cover_progress=self.opening(frame), cover_angle=angle, cover_slide=0.0,
                         opening_style='standard', book_motion=self.cover_pose(1.0)['book_motion'])
        return dict(
            frame=int(frame),
            block_split=self.block_split(frame),
            **cover,
            smoothness=self.smoothness,
            sheet_progress=sheet_progress,
            active_turn=self.timeline.active_turn(frame),
            camera_frac=frame / max(1, self.frames - 1),
            frames=self.frames,
        )
