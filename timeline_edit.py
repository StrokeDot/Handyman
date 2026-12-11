"""Timeline editing (step 3): select, rearrange, trim and undo clips.

Pure model, no Qt. The timeline panel calls these operations and redraws; the Scene reads
`clips()` to play them. Undo/redo keeps a snapshot stack, so every edit is reversible.
"""
import copy

from clips import speed_duration


class TimelineEditor:
    """An editable list of clips with selection, trimming and undo/redo."""

    def __init__(self, clips=None):
        self._clips = [copy.copy(c) for c in (clips or [])]
        self._undo = []
        self._redo = []
        self.selected = None

    def clips(self):
        return list(self._clips)

    # ------------------------------------------------------------ history
    def _push(self):
        self._undo.append(copy.deepcopy(self._clips))
        self._redo.clear()

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo(self):
        if not self._undo:
            return False
        self._redo.append(copy.deepcopy(self._clips))
        self._clips = self._undo.pop()
        self.selected = None
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append(copy.deepcopy(self._clips))
        self._clips = self._redo.pop()
        self.selected = None
        return True

    # ---------------------------------------------------------- selection
    def select(self, index):
        self.selected = index if 0 <= index < len(self._clips) else None
        return self.selected

    # -------------------------------------------------------------- edits
    def move(self, index, to):
        """Rearrange a clip (its order in the list)."""
        n = len(self._clips)
        if not (0 <= index < n and 0 <= to < n):
            return False
        self._push()
        c = self._clips.pop(index)
        self._clips.insert(to, c)
        self.selected = to
        return True

    def reorder(self, order):
        """Reorder clips by a list of old indices (used by drag-reorder)."""
        if sorted(order) != list(range(len(self._clips))):
            return False
        self._push()
        # Each step keeps its length; the steps are laid out again in the new order with the same
        # pauses between places in the list, so a step dragged up also happens earlier in the video.
        by_time = sorted(self._clips, key=lambda c: c.start)
        pauses = [0] + [max(0, b.start - (a.start + a.duration)) for a, b in zip(by_time, by_time[1:])]
        t = by_time[0].start if by_time else 0
        self._clips = [self._clips[i] for i in order]
        for c, pause in zip(self._clips, pauses):
            t += pause
            c.start = t
            t += c.duration
        self.selected = None
        return True

    def _keep_time_order(self, index):
        """After a step's start changed, keep the list in time order; the step stays selected."""
        c = self._clips[index]
        self._clips.sort(key=lambda x: x.start)
        self.selected = next(i for i, x in enumerate(self._clips) if x is c)

    def delete(self, index):
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        del self._clips[index]
        self.selected = None
        return True

    def duplicate(self, index):
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        c = copy.copy(self._clips[index])
        c.start = self._clips[index].start + self._clips[index].duration
        self._clips.insert(index + 1, c)
        self.selected = index + 1
        return True

    def add_turn_back(self, index):
        """After clip `index`, turn the last turned page back again (same speed and smoothness,
        a short pause first); later clips move later to make room."""
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        src = self._clips[index]
        length = src.duration if src.kind in ('turn', 'turn_back') else max(
            [c.duration for c in self._clips if c.kind == 'turn'] or [30])
        gap = max(1, length // 2)
        c = copy.copy(src)
        c.kind, c.start, c.duration, c.params = 'turn_back', src.start + src.duration + gap, length, {}
        for later in self._clips[index + 1:]:
            if later.start <= c.start + c.duration:
                later.start += c.duration + gap
        self._clips.insert(index + 1, c)
        self.selected = index + 1
        return True

    def trim(self, index, start=None, duration=None):
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        c = self._clips[index]
        if start is not None:
            c.start = max(0, int(start))
        if duration is not None:
            c.duration = max(1, int(duration))
        if start is not None:
            self._keep_time_order(index)
        return True

    def set_param(self, index, key, value):
        """Set one option of a step (e.g. the page of an Open or Go to page); None removes it."""
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        c = copy.copy(self._clips[index])
        c.params = {k: v for k, v in c.params.items() if k != key}
        if value is not None:
            c.params[key] = value
        self._clips[index] = c
        return True

    def set_smoothness(self, index, value):
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        self._clips[index].smoothness = max(0.0, min(1.0, float(value)))
        return True

    def set_speed(self, index, speed, base_frames):
        if not (0 <= index < len(self._clips)):
            return False
        self._push()
        self._clips[index].duration = speed_duration(base_frames, speed)
        return True
