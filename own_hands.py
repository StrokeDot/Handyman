"""The owner's own hands on the diary: which clip plays at each moment, and where hands, pages, covers and strap
are then. Plain numpy, shared by the live view and the Blender render, so both show the same.

The hands and their movements were made in Blender (the 3D hands project). A clip moves the hands AND the
pages they touch, so with the hands on, the pages follow the clip and not journal_geom's own turn.
The data is private: it lives in one folder on the owner's PC (`folder()`), never in the project or the app.
Made by tools/hand/own_hands_export.py, own_hands_bake.py and own_hands_pack.py.
"""
import json
import os
from pathlib import Path

import numpy as np

import journal_geom as G

FILES = ('own_hands.blend', 'own_moves.npz', 'own_live.npz')
PAGE_CM, COVER_CM, SHEETS = (17.0, 19.8), (18.2, 21.8), 10       # the only book they are made for...
BOARD_MM, PAPER_MM = 3.8, 0.75                                   # ...and its cover and sheets
NATURAL = dict(open_seconds=2.6, turn_seconds=4.5)               # the speed the movements were made at
JOIN = 10                                                        # frames (of 60) that smooth one clip into the next
AWAY = {'R': np.array([0.5, -3.4, -0.2]), 'L': np.array([-0.5, -3.4, -0.2])}     # out of the picture, below the book
MATS = ('R_skin_mats', 'L_skin_mats', 'R_shapes', 'L_shapes', 'ring')


def folder():
    """Where the owner's hand data is (nothing is made here)."""
    if os.environ.get('MOTIONCRAFT_HANDS'):
        return Path(os.environ['MOTIONCRAFT_HANDS'])
    base = os.environ.get('APPDATA') or str(Path.home() / '.config')
    return Path(base) / 'MotionCraft' / 'my_hands'


def available(where=None):
    where = Path(where or folder())
    return all((where / n).is_file() for n in FILES)


def why_not(book, page_count, where=None):
    """Why the hands can't be shown with this book, in plain words ('' = they can)."""
    book = book or {}
    if not available(where):
        return 'Your hands are not on this PC.'

    # its shape counts, not its centimetres: the hands go with the page's width
    try:
        w = float(book['page_size_cm'][0])
        have = [float(x) / w for x in (book['page_size_cm'][1], *book['cover_size_cm'])]
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        have = [0, 0, 0]
    want = [x / PAGE_CM[0] for x in (PAGE_CM[1], *COVER_CM)]
    if book.get('engine') != 'journal' or book.get('block_mm') or max(abs(p - q) for p, q in zip(have, want)) > 0.012:
        return ('Your hands fit books with the diary\'s shape only, for now. Choose "Diary with strap" under '
                'Change book design, Book type.')
    if int(page_count or SHEETS) != SHEETS:
        return 'Your hands need a diary of 20 pages (10 sheets).'
    return ''


def fitted(book):
    """The book with the cover and paper thickness the hands were made on, for its own size."""
    k = float(book['page_size_cm'][0]) / PAGE_CM[0]
    return dict(book, board_mm=BOARD_MM * k, paper_mm=PAPER_MM * k)


def _ease(x):
    x = min(max(float(x), 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


class Moves:
    """The packed clips; each one is unpacked the first time it is needed."""

    def __init__(self, where=None):
        self._z = np.load(Path(where or folder()) / 'own_moves.npz')
        self.clips = json.loads(self._z['clips'].tobytes())
        self._arrays, self._clips = {}, {}

    def _get(self, key):
        if key not in self._arrays:
            self._arrays[key] = self._z[key].astype(np.float32)
        return self._arrays[key]

    def clip(self, name):
        if name not in self._clips:
            c = self.clips[name]
            self._clips[name] = dict(frames=c['frames'], **{
                k: tuple(self._get(p) for p in v) if isinstance(v, list) else self._get(v)
                for k, v in c['parts'].items()})
        return self._clips[name]

    @staticmethod
    def at(track, f):
        """A track at a frame that may lie between two."""
        if isinstance(track, tuple):
            mean, weights, shapes = track
            return mean + Moves.at(weights, f) @ shapes if len(shapes) else mean
        f = min(max(float(f), 0.0), len(track) - 1.0)
        a = int(f)
        w = f - a
        return track[a] if w < 1e-6 else track[a] * (1 - w) + track[min(a + 1, len(track) - 1)] * w


def _name(sheets):
    return f'{max(1, 2 * sheets):02d}'


def turn_clip(a, b):
    """The clip that turns one page, from `a` sheets on the left to `b`."""
    return f'{"turn" if b > a else "back"}_{_name(a)}_to_{_name(b)}'


def open_clip(sheets, strap):
    return f'open_page{_name(sheets)}_{"lock" if strap else "nolock"}'


class Player:
    """What the hands and the book do at every frame of a scene.Scene."""

    def __init__(self, sc, strap=True, where=None, moves=None):
        self.moves = moves or Moves(where)
        self.strap = bool(strap)
        self.steps = []           # dicts: kind, start, end, clip, first (this clip's hands come with the book)
        count = lambda f: int(round(sum(sc.evaluate(max(0, min(f, sc.frames - 1)))['sheet_progress'])))  # noqa: E731
        clips = sorted(sc.timeline.clips, key=lambda c: (c.start, c.kind != 'open'))
        is_open = sc.opening(0) > 1e-6
        self.start_sheets = count(0)
        opened = False
        for i, c in enumerate(clips):
            end = c.start + max(1, c.duration - 1)
            if i + 1 < len(clips):
                end = min(end, max(c.start + 1, clips[i + 1].start))
            a, b = count(c.start), count(end)
            if c.kind == 'open':
                self._add('open', c.start, end, open_clip(a, self.strap and not opened), first=not opened)
                opened = is_open = True
            elif c.kind == 'close':
                if is_open:
                    self._add('close', c.start, end, None, sheets=a)
                is_open = False
            elif is_open and a != b:             # one page, or several one after the other ("go to page")
                way, n = (1 if b > a else -1), abs(b - a)
                for k in range(n):
                    self._add('turn', c.start + (end - c.start) * k / n, c.start + (end - c.start) * (k + 1) / n,
                              turn_clip(a + way * k, a + way * (k + 1)))
        rest = self.moves.clip(open_clip(1, False))['book'][-1]
        self._unrest = np.linalg.inv(np.vstack([rest, [0, 0, 0, 1]]))
        self._last = (None, None)

    def _add(self, kind, start, end, clip, first=False, sheets=0):
        self.steps.append(dict(kind=kind, start=float(start), end=float(end), clip=clip, first=first, sheets=sheets))

    def _clip_at(self, name, f, book=False):
        c = self.moves.clip(name)
        out = {k: self.moves.at(c[k], f) for k in MATS}
        out['front'] = self.moves.at(c['front'], f)
        out['sheets'] = [self.moves.at(c[f'sheet_{k + 1}'], f).reshape(-1, G.NX, 3) for k in range(SHEETS)]
        out['strap'] = self.moves.at(c['strap'], f).reshape(-1, 3) if 'strap' in c else None
        out['book'] = (self._unrest @ np.vstack([self.moves.at(c['book'], f), [0, 0, 0, 1]])) if book else np.eye(4)
        out['away'] = 0.0
        # the left palm presses against the book once it holds it
        out['press'] = _ease((f - c['frames'] + 42) / 40) if name.startswith('open') else 1.0
        return out

    def _strap_end(self):
        """The strap as it lies after it was undone (it stays so when the book closes and opens again)."""
        c = self.moves.clip(open_clip(1, True))
        return self.moves.at(c['strap'], c['frames'] - 1).reshape(-1, 3)

    def at(self, frame):
        """R_skin_mats / L_skin_mats (bones x 3 x 4, hand -> book), R_shapes / L_shapes, ring (3 x 4), book (4 x 4,
        the book's own movement), theta (front cover), sheets (10 grids: the paper's front face), own (1 = pages and
        cover as in the clip, 0 = journal_geom's own), strap (points or None), away (1 = the hands are gone)."""
        frame = float(frame)
        if self._last[0] == frame:
            return self._last[1]
        i = max((k for k, s in enumerate(self.steps) if s['start'] <= frame), default=-1)
        if i < 0 and self.steps and self.steps[0]['kind'] == 'open':
            out = self._clip_at(self.steps[0]['clip'], 0, book=True)              # waiting, closed, in the left hand
        elif i < 0:
            name = open_clip(self.start_sheets, False)
            out = self._clip_at(name, self.moves.clip(name)['frames'] - 1)        # it starts open: the hold
        else:
            out = self._step(i, frame)
        if not self.strap:
            out['strap'] = None
        elif out['strap'] is None:
            out['strap'] = self._strap_end()
        fr = out['front']
        theta = float(np.arctan2(fr[2, 0], fr[0, 0]))
        out['theta'] = theta + 2 * np.pi if theta < -0.5 else max(theta, 0.0)
        out.setdefault('own', 1.0)
        if out['away'] > 0:
            for t in 'RL':
                m = out[t + '_skin_mats'] = out[t + '_skin_mats'].copy()
                m[:, :, 3] += AWAY[t] * out['away']
            out['ring'] = out['ring'].copy()
            out['ring'][:, 3] += AWAY['R'] * out['away']
        self._last = (frame, out)
        return out

    def _step(self, i, frame):
        s = self.steps[i]
        x = min(max((frame - s['start']) / max(1e-6, s['end'] - s['start']), 0.0), 1.0)
        if s['kind'] == 'close':
            # Closing waits for the owner's own video: the hands leave first, then the book shuts by itself.
            name = open_clip(s['sheets'], False)
            out = self._clip_at(name, self.moves.clip(name)['frames'] - 1)
            out.update(away=_ease(x / 0.35), own=1.0 - _ease(x / 0.35))
            return out
        n = self.moves.clip(s['clip'])['frames'] - 1
        out = self._clip_at(s['clip'], x * n, book=s['first'])
        if s['kind'] == 'open' and not s['first']:             # opened again: the hands come back to the book
            out['away'] = 1.0 - _ease(x / 0.30)
            out['own'] = _ease(x / 0.30)
        elif i and self.steps[i - 1]['kind'] != 'close' and x * n < JOIN:
            before = self.moves.clip(self.steps[i - 1]['clip'])          # the thumb may differ a millimetre
            w = 1.0 - _ease(x * n / JOIN)
            for k in MATS:
                out[k] = out[k] + (self.moves.at(before[k], before['frames'] - 1) - self.moves.at(
                    self.moves.clip(s['clip'])[k], 0)) * w
        return out


def turned(face):
    """How far a sheet is turned (0 right, 1 left), from where its outer edge is."""
    a, b = face[len(face) // 2, 0], face[len(face) // 2, -1]
    angle = np.arctan2(b[2] - a[2], b[0] - a[0]) / np.pi
    if angle < -0.5:                         # lying on the left, its edge a little lower than the spine
        angle += 2.0
    return float(np.clip((angle - 0.08) / 0.84, 0.0, 1.0))


def closing_theta(step_theta, x):
    """The cover waits until the hands are gone (the first third of the step), then shuts."""
    return step_theta if x is None else np.pi * (1.0 - _ease((x - 0.35) / 0.65))


def mid_grid(face, thick):
    """journal_geom's sheets are kept by their middle; the clips by the paper's front face."""
    n = np.cross(np.gradient(face, axis=1), np.gradient(face, axis=0))
    return face - n / (np.linalg.norm(n, axis=2, keepdims=True) + 1e-12) * thick / 2


def book_now(player, frame, pose):
    """(theta, the cover hinge's place, sheet grids, sheets' progress) for a frame; sets journal_geom for it.
    `pose` is scene.evaluate(frame)."""
    p = player.at(frame)
    i = max((k for k, s in enumerate(player.steps) if s['start'] <= frame), default=-1)
    s = player.steps[i] if i >= 0 else None
    theta = p['theta']
    if s and s['kind'] == 'close':
        theta = closing_theta(theta, min((frame - s['start']) / max(1e-6, s['end'] - s['start']), 1.0))
    ts = [float(t) for t in pose['sheet_progress'][:SHEETS]]
    ts += [0.0] * (SHEETS - len(ts))
    own = p['own']
    if own > 0:                              # the pages move with the hand, not with MotionCraft's own turn
        ts = [t * (1 - own) + turned(g) * own for t, g in zip(ts, p['sheets'])]
    G.set_split(0.0)
    G.set_turned(ts)
    G.set_opening(theta)
    hinge = p['front'][[0, 2], 3] * own + G.cover_pivot(theta) * (1 - own)
    sheets = [mid_grid(g, G.SHEET_T) for g in p['sheets']] if own > 0 else None
    if own < 1:
        cw = G.curve_weights(ts)
        ours = [G.sheet_state(k, ts[k], cw[k]) for k in range(SHEETS)]
        sheets = ours if sheets is None else [a * (1 - own) + b * own for a, b in zip(ours, sheets)]
    return theta, hinge, sheets, ts
