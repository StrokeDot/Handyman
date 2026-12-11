"""Timeline clips (step 3): the actions that make up a video.

Each clip is one action — open the cover, turn to a page, turn back, close — with a
**Smoothness** (0 = linear, 1 = gentle ease-in/out) and a **Speed** (how long it takes).
The app builds the curve from those two numbers, so the owner never sets keyframes by hand.

Pure data (no Qt, no Blender), so the live preview and the Blender export can share it.
"""


def clamp(t, lo=0.0, hi=1.0):
    return lo if t < lo else hi if t > hi else t


def ease_linear(t):
    return clamp(t)


def ease_smooth(t, smoothness=1.0):
    """Blend linear (smoothness 0) and a smooth ease-in/out (smoothness 1).

    At 0.5 it is a gentle in-between curve; this is what makes every action feel natural
    without the owner touching keyframes.
    """
    t = clamp(t)
    smooth = t * t * (3.0 - 2.0 * t)          # smoothstep
    return t + (smooth - t) * clamp(smoothness)


def riffle_plan(n, fps):
    """A quick flip of n pages back (as "Fast flip"): (frames each page takes, frames between two
    pages leaving). About 1.5 s; pages stay a sheet apart in the air."""
    total = max(2, round(1.5 * float(fps)))
    each = max(4, round(total * 0.42))
    gap = max(1, round((total - each) / max(1, n - 1)), round(each * 0.2))
    return each, gap


def riffle_frames(n, fps):
    each, gap = riffle_plan(n, fps)
    return 0 if n <= 0 else (n - 1) * gap + each


def speed_duration(base_frames, speed):
    """Frames a clip takes at `speed` (2x = half the frames, 0.5x = double)."""
    s = float(speed) if speed else 1.0
    return max(1, int(round(float(base_frames) / s)))


class Clip:
    """One action on the timeline with its own duration and easing."""

    def __init__(self, kind, start, duration, smoothness=1.0, **params):
        self.kind = kind                     # 'open' | 'turn' | 'turn_back' | 'close' | 'goto'
        self.start = int(start)              # first frame
        self.duration = int(max(1, duration))
        self.smoothness = clamp(float(smoothness))
        self.params = dict(params)           # e.g. {'to_page': 3}

    @property
    def end(self):
        return self.start + self.duration - 1

    def raw(self, frame):
        """Un-eased 0..1 position of the clip at a frame."""
        return clamp((frame - self.start) / max(1, self.duration - 1))

    def progress(self, frame):
        """Eased 0..1 position of the clip at a frame (what the renderers draw)."""
        return ease_smooth(self.raw(frame), self.smoothness)

    def __repr__(self):
        return (f'Clip({self.kind!r}, start={self.start}, duration={self.duration}, '
                f'smoothness={self.smoothness})')


class Timeline:
    """A list of clips answering \"what is happening at frame t\".

    Clips are expected not to overlap; the one with the latest start wins.
    """

    def __init__(self, clips=()):
        self.clips = sorted(clips, key=lambda c: (c.start, str(c.kind)))

    @property
    def frames(self):
        return max((c.end for c in self.clips), default=0) + 1

    def at(self, frame):
        """The clip covering `frame` (the last one that has started), or None."""
        active = None
        for c in self.clips:
            if c.start <= frame:
                active = c
        return active

    def progress(self, frame):
        c = self.at(frame)
        return c.progress(frame) if c else 0.0


class ClipTimeline:
    """Clip-based timeline with the same interface as page_curl.Timeline.

    It is built from clips (an optional cover-opening clip, then one turn clip per sheet)
    and reproduces the old timing exactly, so the renderers keep drawing the same animation.
    Extra turn clips can be added later (record mode).
    """

    def __init__(self, turns, fps, start_hold=1.0, turn_seconds=1.6, pause=0.6, end_hold=1.0,
                 open_seconds=0.0, smoothness=1.0):
        self.fps = float(fps)
        self.turns = int(turns)
        self.start = round(start_hold * self.fps)
        self.open = round(open_seconds * self.fps) if open_seconds > 0 else 0
        self.turn = max(2, round(turn_seconds * self.fps))
        self.pause = round(pause * self.fps)
        self.end = round(end_hold * self.fps)
        self.first_turn = self.start + (self.open + self.pause if self.open else 0)
        self.smoothness = float(smoothness)
        self.clips = []
        if self.open:
            self.clips.append(Clip('open', self.start, self.open, smoothness=self.smoothness))
        self._rebuild()

    def _rebuild(self):
        """Recreate the turn clips from `first_turn` (also used after adding a clip)."""
        self.clips = [c for c in self.clips if c.kind == 'open']
        t = self.first_turn
        for k in range(self.turns):
            self.clips.append(Clip('turn', t, self.turn, smoothness=self.smoothness, sheet=k))
            t += self.turn + self.pause
        self._open = self.clips[0] if self.clips and self.clips[0].kind == 'open' else None
        self._turns = [c for c in self.clips if c.kind == 'turn']
        busy = self.turns * self.turn + max(0, self.turns - 1) * self.pause
        self.frames = max(2, self.first_turn + busy + self.end)

    def opening(self, frame):
        events = getattr(self, '_cover_events', None)
        if events is None:
            return self._open.raw(frame) if self._open else 1.0
        value = 0.0 if events and events[0][1] > 0 else 1.0   # closed before the first opening
        for clip, way in events:
            if frame < clip.start:
                break
            r = clip.raw(frame)
            value = r if way > 0 else 1.0 - r
        return value

    def first_open_end(self):
        """Last frame of the first opening (later openings neither slide nor fly the book in)."""
        return self._open.end if self._open else -1

    def turn_start(self, k):
        return self._turns[k].start

    def progress(self, frame, k):
        events = getattr(self, '_sheet_events', None)
        if events is None:
            return self._turns[k].raw(frame)
        value = 0.0                                  # turned forward (to 1) and back (to 0) in turn
        for clip, way in events[k]:
            if frame < clip.start:
                break
            r = clip.raw(frame)
            value = r if way > 0 else 1.0 - r
        return value

    def active_turn(self, frame):
        for k in range(self.turns):
            if 0.0 < self.progress(frame, k) < 1.0:
                return k
        return None

    def add_turn_clip(self, clip, at_end=True):
        """Add a recorded turn clip; when `at_end`, it is appended after the current turns."""
        if at_end:
            last_end = self._turns[-1].end if self._turns else self.first_turn - 1
            clip.start = last_end + 1 + self.pause
        self.clips.append(clip)
        self.turns += 1
        self._turns.append(clip)
        self._turns.sort(key=lambda c: c.start)
        self.frames = max(self.frames, clip.end + 1 + self.end)
        return clip

    @classmethod
    def from_clips(cls, clips, fps, end=0):
        """Build a timeline from an explicit clip list (used by the visual timeline editor).
        end: frames to hold after the last clip (the "Hold at end" setting)."""
        obj = cls.__new__(cls)
        obj.fps = float(fps)
        obj.clips = list(clips)
        obj._open = next((c for c in obj.clips if c.kind == 'open'), None)
        obj._turns = sorted((c for c in obj.clips if c.kind == 'turn'), key=lambda c: c.start)
        obj.turns = len(obj._turns)
        # 'turn' turns the next sheet over to the left; 'turn_back' brings the last one turned
        # back to the right (the same sheet moves again, the other way). 'close' shuts the cover
        # over the pages as they are (the turned ones go with it); 'open' lifts it again, at the
        # page it was closed at, or at params['page'] (the pages under the cover change at once,
        # out of sight, before it lifts).
        events = {}
        obj._cover_events = []
        stack, nxt = [], 0
        before_close = 0           # pages turned when the book last began to close

        def instant(k, way, at):
            events.setdefault(k, []).append((Clip('turn', at - 1, 1, smoothness=0.0), way))

        def to_count(want, at):
            # out of sight under the cover: the turned pages become `want` at once
            while len(stack) > want:
                instant(stack.pop(), -1, at)
            while len(stack) < want:
                instant(len(stack), 1, at)
                stack.append(len(stack))

        for c in sorted(obj.clips, key=lambda c: (c.start, c.kind != 'open')):
            if c.kind == 'turn':
                events.setdefault(nxt, []).append((c, 1))
                stack.append(nxt)
                nxt += 1
            elif c.kind == 'turn_back' and stack:
                k = stack.pop()
                events.setdefault(k, []).append((c, -1))
                nxt = k                                  # (the next turn turns this sheet again)
            elif c.kind == 'open':
                page = c.params.get('page')
                # at a page, or where the reader was before closing (even if the pages went back)
                to_count(max(0, int(page) // 2) if page is not None else before_close, c.start)
                nxt = len(stack)
                obj._cover_events.append((c, 1))
            elif c.kind == 'goto':
                # quickly to a page, forwards or backwards, the pages a little apart in the air
                want = max(0, int(c.params.get('page', 1)) // 2)
                moving = (list(reversed(stack[want:])) if want < len(stack)
                          else list(range(len(stack), want)))
                way = -1 if want < len(stack) else 1
                n = len(moving)
                if n:
                    each = c.duration if n == 1 else max(4, min(c.duration, round(c.duration * 0.42)))
                    gap = 0 if n == 1 else max(1, (c.duration - each) // (n - 1))
                    for k, sheet in enumerate(moving):
                        sub = Clip('turn', c.start + k * gap, each, smoothness=0.6)
                        events.setdefault(sheet, []).append((sub, way))
                    del stack[want:]
                    stack.extend(range(len(stack), want))
                nxt = len(stack)
            elif c.kind == 'close':
                before_close = len(stack)
                if c.params.get('riffle') and stack:
                    # one block: the turned pages flip back quickly, then the cover shuts; with
                    # cover_follows the cover goes like one more page, at the pages' own speed
                    follows = bool(c.params.get('cover_follows'))
                    each, gap = riffle_plan(len(stack) + (1 if follows else 0), fps)
                    k = 0
                    while stack:
                        sub = Clip('turn_back', c.start + k * gap, each, smoothness=0.6)
                        events.setdefault(stack.pop(), []).append((sub, -1))
                        k += 1
                    if follows:
                        cover = Clip('close', c.start + k * gap, each, smoothness=0.6)
                    else:
                        lid = c.start + (k - 1) * gap + each + max(1, round(0.15 * float(fps)))
                        cover = Clip('close', lid, max(4, c.end - lid + 1), smoothness=c.smoothness)
                    nxt = 0
                    obj._cover_events.append((cover, -1))
                else:
                    obj._cover_events.append((c, -1))
        obj._sheet_events = [sorted(events.get(k, []), key=lambda e: e[0].start)
                             for k in range(max(events) + 1 if events else 0)]
        obj._open = next((c for c, w in obj._cover_events if w > 0), None)
        obj.turns = len(obj._sheet_events)
        obj.end = int(end)
        last = max([c.end for c in obj.clips] + [c.end for c, _ in obj._cover_events]
                   + [c.end for ev in obj._sheet_events for c, _ in ev], default=0)
        obj.frames = last + 1 + obj.end
        obj.start = obj._open.start if obj._open else 0
        obj.open = obj._open.duration if obj._open else 0
        obj.turn = obj._turns[0].duration if obj._turns else 0
        obj.pause = 0
        obj.first_turn = obj._turns[0].start if obj._turns else 0
        return obj


def open_before_turns(clips, fps):
    """A page can't turn while the book is shut: before a turn that comes after "Close the book"
    (with no "Open the book" between), add "Open the book" (where it was closed); the turn and
    everything after it move later to make room. Returns (clips, how many Opens were added)."""
    out = sorted(clips, key=lambda c: (c.start, c.kind != 'open'))
    length, pause = round(1.2 * float(fps)), round(0.3 * float(fps))
    added, closed, i = 0, False, 0
    while i < len(out):
        c = out[i]
        if c.kind == 'close':
            closed = True
        elif c.kind == 'open':
            closed = False
        elif closed and c.kind in ('turn', 'turn_back', 'goto'):
            at = c.start
            for later in out[i:]:
                later.start += length + pause
            out.insert(i, Clip('open', at, length))
            added += 1
            closed = False
            i += 1
        i += 1
    return out, added


def clip_to_dict(clip):
    """A plain dict for saving / passing a clip between the UI, the scene and the export."""
    d = {'kind': clip.kind, 'start': clip.start, 'duration': clip.duration, 'smoothness': clip.smoothness}
    if clip.params:
        d['params'] = dict(clip.params)          # e.g. {'page': 14} for "open at page 14"
    return d


def clip_from_dict(d):
    return Clip(d.get('kind', 'turn'), int(d.get('start', 0)), int(d.get('duration', 1)),
                smoothness=float(d.get('smoothness', 1.0)), **dict(d.get('params') or {}))


def timeline_marks(tl):
    """Where each action starts on a timeline, for the marks on the play slider:
    [(frame, label)], in time order. 'Open' for the cover, 1, 2, 3... for each page turn,
    '<' for a turn back, 'Close' for closing."""
    marks = []
    clips = getattr(tl, 'clips', None)
    if clips is not None:
        n = 0
        for c in sorted(clips, key=lambda c: c.start):
            if c.kind == 'turn':
                n += 1
                marks.append((int(c.start), str(n)))
            elif c.kind == 'turn_back':
                n = max(0, n - 1)
                marks.append((int(c.start), '<'))
            elif c.kind == 'goto':
                n = max(0, int(c.params.get('page', 1)) // 2)
                marks.append((int(c.start), f"→{c.params.get('page', 1)}"))
            elif c.kind in ('open', 'close'):
                if c.kind == 'open' and c.params.get('page') is not None:
                    n = max(0, int(c.params['page']) // 2)
                marks.append((int(c.start), c.kind.capitalize()))
        return marks
    if getattr(tl, 'open', 0):
        marks.append((int(tl.start), 'Open'))
    for k in range(int(getattr(tl, 'turns', 0))):
        marks.append((int(tl.turn_start(k)), str(k + 1)))
    return marks


def turn_starts(tl):
    """Start frame of each forward page turn, in time order (turn 1, 2, 3...)."""
    return [f for f, lab in timeline_marks(tl) if lab.isdigit()]


def export_range(tl, mode, a, b):
    """First and last frame to export (SPEC-001 item 2).
    mode 'all': the whole animation.
    mode 'turns': from turn a to turn b (1-based). From turn 1 starts at the very beginning (with
      the cover opening); to turn b runs until the next turn starts (the page has settled), or to
      the end after the last turn.
    mode 'seconds': from a to b seconds."""
    last = max(0, int(tl.frames) - 1)
    if mode == 'turns':
        starts = turn_starts(tl)
        if starts:
            a = min(max(int(a), 1), len(starts))
            b = min(max(int(b), a), len(starts))
            first = 0 if a == 1 else starts[a - 1]
            end = starts[b] - 1 if b < len(starts) else last
            return first, max(first, end)
        return 0, last
    if mode == 'seconds':
        fps = float(tl.fps)
        first = min(max(int(round(float(a) * fps)), 0), last)
        end = min(max(int(round(float(b) * fps)), first), last)
        return first, end
    return 0, last
