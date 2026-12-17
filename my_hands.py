"""The owner's own two hands, ready for MotionCraft: shape, folds, skin that reacts, and movement.

Not used by the app yet (the owner asked to bring them in first). One right hand is stored; the left is the
same hand mirrored. The data lives in the my_hands folder and is private: it is never committed or shipped.
Made by tools/hand/my_hands_export.py. The skin idea (paler knuckles, pinker tips) follows Humanoit (MIT,
github.com/azakhary/humanoit), rebuilt on the owner's skin.
"""
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).resolve().parent / 'my_hands'
PICTURES = {'colour': 'colour.png', 'relief': 'relief.png', 'roughness': 'roughness.png'}
LINES, FLUSH, PALE = 0.8, 1.15, 1.25                 # how strongly the skin reacts
FLUSH_RGB = np.array((1.0, 0.76, 0.77), np.float32)
PALE_RGB = np.array((1.05, 1.17, 1.12), np.float32)


def available(folder=FOLDER):
    folder = Path(folder)
    return all((folder / n).exists() for n in ('hand.npz', 'moves.npz', *PICTURES.values()))


class MyHands:
    """side is 'R' or 'L'; frame counts from 0 and may lie between two frames."""

    def __init__(self, folder=FOLDER):
        folder = Path(folder)
        with np.load(folder / 'hand.npz') as d:
            self.rest = d['pos'].astype(np.float32)
            self.triangles = d['corner'].reshape(-1, 3)
            self.uv = d['uv']                                    # one per triangle corner
            self._bi, self._bw = d['bi'].astype(np.int64), d['bw'].astype(np.float32)
            self.shape_names = [str(n) for n in d['shape_names']]
            self._shapes = d['shapes'].astype(np.float32)
            self._zones, self._tone, self.wrist = d['zones'], d['tone'], d['wrist']
            f = d['fingers']
            self._share = np.concatenate([f, 1.0 - f.sum(1, keepdims=True)], 1)      # 4 fingers, thumb
            self.unit_cm = float(d['unit_cm'])
        with np.load(folder / 'moves.npz') as d:
            self._mats, self._vals, self._bends = d['mats'], d['shapes'], d['bends']
            self.fps = int(d['fps'])
            self.marks = [(int(a) - 1, str(b)) for a, b in zip(d['mark_frame'], d['mark_name'])]
        self.frames = len(self._mats)
        self.pictures = {k: folder / v for k, v in PICTURES.items()}

    @staticmethod
    def _at(a, frame):
        f = min(max(float(frame), 0.0), len(a) - 1.0)
        i = int(f)
        w = f - i
        return a[i] if w < 1e-6 else a[i] * (1 - w) + a[min(i + 1, len(a) - 1)] * w

    def triangles_of(self, side):
        """The left hand's triangles run the other way round, so they still face outward."""
        return self.triangles if side == 'R' else self.triangles[:, ::-1]

    def uv_of(self, side):
        return self.uv if side == 'R' else self.uv.reshape(-1, 3, 2)[:, ::-1].reshape(-1, 2)

    def posed(self, side, frame):
        """Points of the hand at a frame: first its folds, then its bones."""
        v = self.rest + np.einsum('k,kvc->vc', self._at(self._vals, frame), self._shapes)
        M = self._at(self._mats, frame)
        B = np.einsum('vk,vkij->vij', self._bw, M[self._bi])
        out = np.einsum('vij,vj->vi', B[:, :, :3], v) + B[:, :, 3]
        if side == 'L':
            out[:, 0] = 2 * self.wrist[0] - out[:, 0]
        return out

    def skin(self, frame):
        """(tone, how much of it, multiplier) per point: colour = mix(picture, tone, much) * multiplier.
        All in linear light. An open hand gives much = 0 and multiplier = 1."""
        bend = self._share @ self._at(self._bends, frame)
        pale, flush, lines = (self._zones * bend[:, None]).T
        mul = 1.0 + np.clip(flush * FLUSH, 0, 1)[:, None] * (FLUSH_RGB - 1.0)
        mul = mul * (1.0 + np.clip(pale * PALE, 0, 1)[:, None] * (PALE_RGB - 1.0))
        return self._tone, np.clip(lines * LINES, 0, 1), mul.astype(np.float32)
