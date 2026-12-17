"""The owner's hands (my_hands.py), on a tiny made-up hand: the real data is private and stays on this PC."""
import numpy as np
import pytest

import my_hands


@pytest.fixture
def folder(tmp_path):
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], np.float32)
    np.savez(tmp_path / 'hand.npz', pos=pos, corner=np.array([0, 1, 2, 1, 3, 2]), uv=np.arange(12, dtype=np.float32).reshape(6, 2),
             bi=np.array([[0, 1]] * 4), bw=np.array([[1, 0], [1, 0], [0, 1], [.5, .5]], np.float32),
             shape_names=np.array(['fold']), shapes=np.array([[[0, 0, 0], [0, 0, 1], [0, 0, 0], [0, 0, 0]]], np.float32),
             zones=np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1]], np.float32),
             fingers=np.array([[1, 0, 0, 0], [0, 0, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0]], np.float32),
             tone=np.full((4, 3), .5, np.float32), wrist=np.array([2, 0, 0], np.float32), unit_cm=18.0)
    still = np.eye(4, dtype=np.float32)[:3]
    up = still.copy()
    up[1, 3] = 2.0
    np.savez(tmp_path / 'moves.npz', fps=60, mats=np.array([[still, still], [still, up]]), shapes=np.array([[0.], [1.]], np.float32),
             bends=np.array([[0] * 5, [1] * 5], np.float32), mark_frame=np.array([1]), mark_name=np.array(['Fist']))
    for n in my_hands.PICTURES.values():
        (tmp_path / n).write_bytes(b'')
    return tmp_path


def test_open_hand_is_untouched(folder):
    h = my_hands.MyHands(folder)
    assert np.allclose(h.posed('R', 0), h.rest)
    _tone, much, mul = h.skin(0)
    assert np.allclose(much, 0) and np.allclose(mul, 1)


def test_folds_then_bones_and_between_frames(folder):
    h = my_hands.MyHands(folder)
    assert np.allclose(h.posed('R', 1), [[0, 0, 0], [1, 0, 1], [0, 3, 0], [1, 2, 0]])
    assert np.allclose(h.posed('R', .5), (h.posed('R', 0) + h.posed('R', 1)) / 2)
    assert np.allclose(h.posed('R', 99), h.posed('R', 1))


def test_left_is_the_right_mirrored_and_faces_outward(folder):
    h = my_hands.MyHands(folder)
    r, left = h.posed('R', 1), h.posed('L', 1)
    assert np.allclose(left[:, 0], 4 - r[:, 0]) and np.allclose(left[:, 1:], r[:, 1:])

    def normal(side, v):
        a, b, c = v[h.triangles_of(side)[0]]
        return np.cross(b - a, c - a)
    n = normal('R', r)
    assert np.allclose(normal('L', left), n * (-1, 1, 1))
    corner = {tuple(u): int(v) for u, v in zip(h.uv, h.triangles.ravel())}
    assert [corner[tuple(u)] for u in h.uv_of('L')] == h.triangles_of('L').ravel().tolist()


def test_skin_reacts_where_the_finger_bends(folder):
    _tone, much, mul = my_hands.MyHands(folder).skin(1)
    assert mul[0].min() > 1.0 and mul[1][1] < 1.0 and much[2] > .5 and np.allclose(mul[2], 1)


def test_available(folder, tmp_path):
    assert my_hands.available(folder)
    assert not my_hands.available(tmp_path / 'nothing')


@pytest.mark.skipif(not my_hands.available(), reason="the owner's hand data is only on the owner's PC")
def test_real_hand_loads_and_is_quick_enough():
    h = my_hands.MyHands()
    v = h.posed('L', h.frames - 1)
    assert np.isfinite(v).all() and len(h.rest) < 30000 and len(h.uv) == 3 * len(h.triangles)
