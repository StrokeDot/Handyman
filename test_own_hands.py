"""The owner's own hands. Their data is private and not here, so these tests use small made-up clips."""
import json

import numpy as np
import pytest

import blender_bridge as bb
import journal_geom as G
import own_hands as O
import scene

DIARY = dict(engine='journal', page_size_cm=[17.0, 19.8], cover_size_cm=[18.2, 21.8], board_mm=3.8, paper_mm=0.75)


class FakeMoves(O.Moves):
    """Every clip there is, five frames long; a page and the hand's place tell which clip and frame it is."""

    def __init__(self):
        self.asked = []

    def clip(self, name):
        self.asked.append(name)
        n = 154 if name.startswith('open') else 268
        eye = np.tile(np.eye(4, dtype=np.float32)[:3], (n, 1, 1))
        mats = np.tile(eye[:, None], (1, 24, 1, 1))
        mats[:, :, 0, 3] = np.linspace(0, 1, n)[:, None]
        front = eye.copy()
        if name.startswith('open'):
            a = np.linspace(0, np.pi, n)
            front[:, 0, 0], front[:, 2, 0] = np.cos(a), np.sin(a)
        else:
            front[:, 0, 0], front[:, 2, 0] = -1, 0
        flat = np.stack(list(np.meshgrid(np.linspace(0, 1, G.NX), np.linspace(-.5, .5, len(G.rows(G.NY))))) + [np.zeros((len(G.rows(G.NY)), G.NX))], 2)
        c = dict(frames=n, R_skin_mats=mats, L_skin_mats=mats, R_shapes=np.zeros((n, 25)), L_shapes=np.zeros((n, 25)),
                 ring=eye, front=front, back=eye, book=eye)
        c.update({f'sheet_{k}': (flat.ravel().astype(np.float32), np.zeros((1, 0)), np.zeros((0, flat.size)))
                  for k in range(1, 11)})
        if name.endswith('_lock'):
            c['strap'] = np.zeros((n, 12), np.float32)
        return c


def make(clips, open_at=0.0):
    return scene.Scene(0, 1.16, open_at, 30, end_hold=0.5, page_count=10, clip_list=clips)


def step(kind, start, duration, **params):
    return dict(kind=kind, start=start, duration=duration, params=params)


@pytest.fixture(autouse=True)
def book():
    G.configure(10, 19.8 / 17, **G.book_dims(DIARY))
    yield
    G.configure(10, 1.4318, pitch=0.0030, sheet_t=0.0024, board_t=0.028)


def test_each_step_gets_its_own_clip():
    sc = make([step('open', 10, 60), step('turn', 80, 60), step('turn', 150, 60), step('turn_back', 220, 60)])
    names = [s['clip'] for s in O.Player(sc, True, moves=FakeMoves()).steps]
    assert names == ['open_page01_lock', 'turn_01_to_02', 'turn_02_to_04', 'back_04_to_02']
    assert O.Player(sc, False, moves=FakeMoves()).steps[0]['clip'] == 'open_page01_nolock'


def test_nothing_jumps_between_frames_and_the_hands_leave_before_the_book_closes():
    sc = make([step('open', 10, 60), step('turn', 80, 60), step('close', 160, 60)])
    p = O.Player(sc, True, moves=FakeMoves())
    assert p.at(0)['book'].shape == (4, 4) and p.at(0)['away'] == 0
    last = None
    for f in np.arange(150, sc.frames, 1.0):
        now = p.at(f)
        x = now['R_skin_mats'][0, :, 3]
        assert last is None or np.abs(x - last).max() < 0.6
        last = x
        theta, hinge, sheets, ts = O.book_now(p, f, sc.evaluate(f))
        if theta < np.pi - 0.05:                              # the cover moves only once the hands are gone
            assert now['away'] == 1.0
        assert len(sheets) == 10 and np.isfinite(sheets).all() and np.isfinite(hinge).all() and len(ts) == 10
    assert theta < 0.02


def test_a_page_lying_on_either_side_is_read_right():
    for end, want in (((1, 0, 0.02), 0), ((1, 0, -0.02), 0), ((0, 0, 1), 0.5), ((-1, 0, 0.02), 1), ((-1, 0, -0.02), 1)):
        assert abs(O.turned(np.array([[(0.0, 0, 0), end]])) - want) < 1e-6


def test_the_hands_say_why_they_cannot_be_shown(tmp_path):
    assert 'not on this PC' in O.why_not(DIARY, 10, tmp_path)
    for n in O.FILES:
        (tmp_path / n).write_bytes(b'x')
    assert O.why_not(DIARY, 10, tmp_path) == ''
    assert O.why_not(dict(DIARY, page_size_cm=[9.0, 10.5], cover_size_cm=[9.63, 11.53]), 10, tmp_path) == ''    # its shape
    assert abs(O.fitted(dict(DIARY, page_size_cm=[8.5, 9.9]))['board_mm'] - 1.9) < 1e-9
    assert '10 sheets' in O.why_not(DIARY, 12, tmp_path)
    assert 'diary' in O.why_not(dict(DIARY, page_size_cm=[9.84, 15.24]), 10, tmp_path)
    assert 'diary' in O.why_not(None, 10, tmp_path) and 'diary' in O.why_not(dict(DIARY, block_mm=30.0), 10, tmp_path)


def test_the_render_gets_the_hands_only_when_they_fit(tmp_path, monkeypatch):
    s = dict(hand=True, page_count=10, hand_ring=False)
    assert bb._own_hands(s, DIARY) is None                    # (no data in the tests)
    for n in O.FILES:
        (tmp_path / n).write_bytes(b'x')
    monkeypatch.setenv('MOTIONCRAFT_HANDS', str(tmp_path))
    assert bb._own_hands(s, DIARY) == dict(folder=str(tmp_path), right=True, left=True, ring=False)
    assert bb._own_hands(dict(s, hand=False), DIARY) is None
    assert bb._own_hands(dict(s, opening_style='cinematic'), DIARY) is None


def test_packed_moves_come_back(tmp_path):
    parts = {k: 'a' for k in ('R_skin_mats',)}
    parts['sheet_1'] = ['m', 'w', 'v']
    info = {'turn_01_to_02': dict(frames=3, fps=60, what='', parts=parts)}
    np.savez(tmp_path / 'own_moves.npz', a=np.arange(3.0).reshape(3, 1), m=np.ones(2), w=np.array([[0.0], [1], [2]]),
             v=np.array([[1.0, 0]]), clips=np.frombuffer(json.dumps(info).encode(), np.uint8))
    c = O.Moves(tmp_path).clip('turn_01_to_02')
    assert O.Moves.at(c['R_skin_mats'], 0.5) == 0.5
    assert np.allclose(O.Moves.at(c['sheet_1'], 1.5), [2.5, 1])


def test_thick_books_get_end_papers_unless_a_picture_was_chosen():
    import templates
    assert templates.end_papers(DIARY) == (False, False)
    assert templates.end_papers(dict(block_mm=30)) == (True, True)
    assert templates.end_papers(dict(block_mm=30, image_sources={'front_interior_image': 'x.png'})) == (False, True)
