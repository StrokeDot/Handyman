"""Journal engine: geometry rules that keep the book looking like one real object."""
import json
import math
import tempfile
from pathlib import Path

import numpy as np

import blender_bridge as bb
import journal_geom as G
import templates


def _height_above_cover(pts):
    d = G.rot(G.THETA_OPEN, (1.0, 0.0))
    nrm = G.rot(G.THETA_OPEN, (0.0, -1.0))
    rel = pts - G.J_OPEN
    over = (rel @ d) > -0.002
    return (rel @ nrm)[over]


def test_landed_pages_never_dip_under_the_open_cover():
    for sheets in (10, 25, 50):
        G.configure(sheets, 1.4318)
        n = G.N_SHEETS
        for layer in range(3):
            g = G.sheet_grid(n - 1 - layer, 'left', layer, ny=2)
            pts = g[:, :, [0, 2]].reshape(-1, 2)
            h = _height_above_cover(pts)
            assert h.min() >= G.SHEET_T / 2 - 1e-4, (sheets, layer, h.min())        # never under the cover
            # out of the gutter (where the pages are pinched at their seams) they lie stacked
            far = pts[(pts - G.J_OPEN) @ G.rot(G.THETA_OPEN, (1.0, 0.0)) > G.LL]
            assert _height_above_cover(far).min() >= G.SHEET_T / 2 + layer * G.PITCH - 1e-4, (sheets, layer)


def test_turning_page_stays_above_the_cover_and_landed_pages():
    G.configure(10, 1.4318)
    n = G.N_SHEETS
    for layer in range(3):
        for u in np.linspace(0, 1, 21):
            g = G.sheet_grid(n - 1 - layer, 'turn', layer, float(u), ny=2)
            h = _height_above_cover(g[:, :, [0, 2]].reshape(-1, 2))
            if len(h):
                assert h.min() - layer * G.PITCH > 0, (layer, u)


def test_paper_never_stretches():
    G.configure(10, 1.4318)
    g = G.sheet_grid(G.N_SHEETS - 1, 'turn', 0, 0.45, ny=4)
    mid = g[len(g) // 2]
    length = np.sum(np.linalg.norm(np.diff(mid, axis=0), axis=1))
    assert math.isclose(length, G.W, rel_tol=2e-3), length


def test_fore_edge_corners_are_rounded_like_the_page_art():
    v = G.rows(4)
    assert G.smax(v[0]) < G.W and G.smax(v[len(v) // 2]) == G.W
    assert math.isclose(G.smax(v[0]), G.W - G.RC)


def test_journal_template_uses_the_journal_script():
    book = templates.load(Path(__file__).parent / 'resources' / 'books' / 'leather-journal')
    assert book['engine'] == 'journal'
    scene_book = templates.for_scene(book)
    for key in ('front_exterior_image', 'back_exterior_image', 'front_interior_image',
                'back_interior_image', 'spine_exterior_image', 'paper_odd_image', 'paper_even_image'):
        assert scene_book[key] and Path(scene_book[key]).exists(), key
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / 'job.json'
        job.write_text(json.dumps({'book': scene_book}), encoding='utf-8')
        assert bb.scene_script(job).name == 'journal_scene.py'
        job.write_text(json.dumps({'book': {'engine': 'classic'}}), encoding='utf-8')
        assert bb.scene_script(job).name == 'book_scene.py'


def test_app_camera_settings_frame_the_journal():
    import camera_fit as cf
    G.configure(10, 1.4318)
    for name, preset in cf.PRESETS.items():
        cam, r, u, f, lens = G.camera(dict(preset, zoom=1.0, move='none'), 0.0, 16 / 9)
        assert np.all(np.isfinite(cam)) and lens > 0, name
        # the book centre is in front of the camera
        assert np.dot(np.array([0.0, 0.0, G.ZJ]) - cam, f) > 0, name


def _png_size(path):
    import struct
    with open(path, 'rb') as fh:
        head = fh.read(24)
    return struct.unpack('>II', head[16:24])


def test_bundled_journal_images_have_the_sizes_the_template_requires():
    folder = Path(__file__).parent / 'resources' / 'books' / 'leather-journal'
    book = templates.load(folder)
    sizes = book['image_sizes']
    for field, (w, h) in sizes.items():
        if field == 'page':
            continue
        assert _png_size(folder / book[field]) == (w, h), field


def test_covers_match_the_board_shape_so_nothing_is_stretched():
    folder = Path(__file__).parent / 'resources' / 'books' / 'leather-journal'
    book = templates.load(folder)
    G.configure(int(book['page_count']), float(book['page_aspect']))
    w, h = book['image_sizes']['front_exterior_image']
    assert abs(h / w - G.HC / G.WC) < 0.002
    pw, ph = book['image_sizes']['page']
    assert abs(ph / pw - G.H / G.W) < 0.002


def test_saving_a_journal_keeps_its_engine_page_count_and_sizes():
    import paths
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(__file__).parent / 'resources' / 'books' / 'leather-journal'
        book = templates.load(src)
        book['folder'] = str(Path(tmp) / 'copy')
        saved = templates.save(book)
        assert saved['engine'] == 'journal'
        assert int(saved['page_count']) == 10
        assert saved['image_sizes']['page'] == [982, 1406]


def test_standing_page_stays_inside_the_picture_on_every_preset():
    import camera_fit as cf
    G.configure(10, 1.4318)
    for name, preset in cf.PRESETS.items():
        cam, r, u, f, lens = G.camera(dict(preset, zoom=1.0, move='none'), 0.0, 16 / 9)
        pts = np.concatenate([G.sheet_grid(G.N_SHEETS - 1, 'turn', 0, float(t), ny=4).reshape(-1, 3)
                              for t in np.linspace(0, 1, 41)])
        x, y, _ = cf.project(pts, cam, r, u, f, lens, 16 / 9)
        assert np.abs(x).max() < 0.95 and np.abs(y).max() < 0.95, (name, np.abs(x).max(), np.abs(y).max())


def test_every_page_shape_and_turn_style_stays_clear():
    """Curved pages and all turn styles: landed pages above the cover and each other, turning
    pages above the stack, paper never stretched."""
    for shape in ('flat', 'curved', 'very curved'):
        for style in ('natural', 'corner peel', 'quick', 'cinematic'):
            G.configure(10, 1.4318, page_shape=shape, turn_style=style)
            n = G.N_SHEETS
            for layer in range(2):
                g = G.sheet_grid(n - 1 - layer, 'left', layer, ny=2)
                h = _height_above_cover(g[:, :, [0, 2]].reshape(-1, 2))
                assert h.min() >= G.SHEET_T / 2 + layer * G.PITCH - 1e-4, (shape, style, layer)
            for u in np.linspace(0, 1, 11):
                g = G.sheet_grid(n - 1, 'turn', 0, float(u), ny=4)
                mid = g[len(g) // 2]
                length = np.sum(np.linalg.norm(np.diff(mid, axis=0), axis=1))
                assert math.isclose(length, G.W, rel_tol=3e-3), (shape, style, u, length)
    G.configure(10, 1.4318, page_shape='flat', turn_style='natural')


def test_curved_pages_rise_out_of_the_spine():
    G.configure(10, 1.4318, page_shape='very curved')
    r = G.sheet_grid(G.N_SHEETS - 1, 'right', ny=2)[8]
    assert r[:, 2].max() - r[-1, 2] > 0.05          # an arch well above the fore-edge
    G.configure(10, 1.4318, page_shape='flat')
    r = G.sheet_grid(G.N_SHEETS - 1, 'right', ny=2)[8]
    assert r[:, 2].max() - r[-1, 2] < 1e-3


def test_curved_pages_never_push_through_the_cover_while_it_opens():
    """Closed book: pages flat under the cover. Opening: the curve grows only as the cover lifts."""
    for shape in ('flat', 'curved', 'very curved'):
        for sheets in (10, 25, 50):
            G.configure(sheets, 1.4318, page_shape=shape)
            for frac in np.linspace(0, 1, 26):
                th = frac * G.THETA_OPEN
                G.set_opening(th)
                d = np.array([np.cos(th), np.sin(th)])
                n = np.array([-np.sin(th), np.cos(th)])
                g = G.sheet_grid(G.N_SHEETS - 1, 'right', ny=2)[:, :, [0, 2]].reshape(-1, 2)
                rel = g - G.cover_pivot(th)
                under = (rel @ d > -0.01) & (rel @ d < G.WC)
                if under.any():
                    assert (-(rel @ n))[under].min() >= G.SHEET_T / 2, (shape, sheets, frac)
    G.set_opening(G.THETA_OPEN)
    G.configure(10, 1.4318, page_shape='flat')



def test_open_book_is_level_left_and_right():
    """The open cover lies flat at the same height as the back cover: the two halves match."""
    G.configure(10, 1.4318)
    th = G.THETA_OPEN
    p = G.cover_pivot(th)
    inner_left = p[1]                              # open cover's inner face height
    assert abs(inner_left - G.TB) < 1e-9           # back cover's inner face is at TB too
    assert abs(G.rot(th, (1.0, 0.0))[1]) < 1e-9    # and it is flat (no tilt)
    # the closed cover still sits on top of the text block
    assert np.allclose(G.cover_pivot(0.0), G.J)


def test_pages_stay_sewn_to_the_spine_while_they_turn():
    """A page turns about its own seam; the seam only follows the spine's crest as it travels."""
    G.configure(10, 1.4318)
    G.set_opening(G.THETA_OPEN)
    n = G.N_SHEETS
    for k in (0, 4, 9):
        assert np.allclose(G.binding_left(k), G.binding(n - 1 - k))
        prev = None
        for u in np.linspace(0, 1, 11):
            prog = [1.0] * k + [float(u)] + [0.0] * (n - k - 1)
            G.set_turned(prog)
            seam = G.sheet_state(k, float(u), 0.0)[12][0, [0, 2]]
            if prev is not None:
                assert np.linalg.norm(seam - prev) < 0.004          # glides, never jumps
            prev = seam
    G.set_turned([0.0] * n)


def test_the_two_open_pages_meet_at_the_crest_and_each_stack_is_sewn_above_the_pages_under_it():
    G.configure(10, 1.4318)
    G.set_opening(G.THETA_OPEN)
    n = G.N_SHEETS
    for turned in range(n + 1):
        seams = np.array([G.open_seam(k, turned) for k in range(n)])
        assert np.all(np.diff(seams[:, 0]) > 0)                       # in book order along the spine
        left, right = seams[:turned], seams[turned:]
        assert np.all(np.diff(left[:, 1]) > -1e-9) and np.all(np.diff(right[:, 1]) < 1e-9)
        if 0 < turned < n:                                           # the pages you see are side by side
            assert np.linalg.norm(seams[turned] - seams[turned - 1]) < 0.012
    # no page cuts through the page under it, in any resting state
    for turned in (0, 1, 5, 9, 10):
        prog = [1.0] * turned + [0.0] * (n - turned)
        G.set_turned(prog)
        cw = G.curve_weights(prog)
        sh = [G.sheet_state(k, prog[k], cw[k]) for k in range(n)]
        for k in range(n - 1):
            if prog[k] != prog[k + 1]:
                continue
            up, lo = (sh[k], sh[k + 1]) if prog[k] == 0 else (sh[k + 1], sh[k])
            a, b = up[12], lo[12]
            if a[-1, 0] < a[0, 0]:
                a, b = a[::-1], b[::-1]
            xs = np.linspace(max(a[0, 0], b[0, 0]), min(a[-1, 0], b[-1, 0]), 600)
            assert (np.interp(xs, a[:, 0], a[:, 2]) - np.interp(xs, b[:, 0], b[:, 2])).min() > 0, (turned, k)
    G.set_turned([0.0] * n)


def test_open_spine_is_a_hump_between_the_covers_with_pages_sewn_along_it():
    G.configure(10, 1.4318)
    G.set_opening(G.THETA_OPEN)
    G.set_turned([1.0] * 5 + [0.0] * 5)
    seams = np.array([G.core_seam(j) for j in range(G.N_SHEETS)])
    assert seams[:, 0].min() >= G.J_OPEN[0] - 1e-9 and seams[:, 0].max() <= G.XB + 1e-9   # between the covers
    assert seams[:, 1].max() > G.TB + 0.5 * G.spine_hump_height()                          # a real hump
    mid = seams[:, 1].argmax()
    assert 2 <= mid <= G.N_SHEETS - 3                                                       # highest in the middle
    G.set_opening(0.0)
    closed = np.array([G.binding(j) for j in range(G.N_SHEETS)])
    assert np.allclose(closed[:, 0], 0.0)                                                   # closed: a column
    G.set_opening(G.THETA_OPEN)
    G.set_turned([0.0] * G.N_SHEETS)


def test_only_the_visible_spread_is_curved():
    """Just opened: flat. While a page turns, it and the page it reveals curve; the page it lands
    on goes flat; every page underneath stays flat."""
    w = G.curve_weights
    assert w([0, 0, 0, 0]) == [0, 0, 0, 0]                       # just opened: flat
    assert w([0.5, 0, 0, 0])[:2] == [0.5, 0.5]                   # curving as page 1 turns
    assert w([1, 0, 0, 0]) == [1, 1, 0, 0]                       # page 1 landed: the spread is curved
    mid = w([1, 0.4, 0, 0])
    assert abs(mid[0] - 0.6) < 1e-9 and mid[1] == 1 and abs(mid[2] - 0.4) < 1e-9
    assert w([1, 1, 0, 0]) == [0, 1, 1, 0]                       # page 1 now covered: flat
    assert w([1, 1, 1, 0]) == [0, 0, 1, 1]                       # last spread: curved
    assert w([1, 1, 1, 0.5])[2:] == [0.5, 0.5]                   # last page turning: both relax
    assert w([1, 1, 1, 1]) == [0, 0, 0, 0]                       # last page landed: flat, like the first


def test_travelling_curve_never_makes_pages_touch():
    def mind(a, b):
        return min(np.min(np.linalg.norm(a[i][:, None] - b[i][None], axis=2)) for i in range(0, a.shape[0], 4))
    G.configure(10, 1.4318, page_shape='very curved')
    G.set_opening(G.THETA_OPEN)
    n = G.N_SHEETS
    for landed in (0, 1, 4, n - 2, n - 1):
        for u in np.linspace(0, 1, 9):
            prog = [1.0] * landed + [float(u)] + [0.0] * (n - landed - 1)
            cw = G.curve_weights(prog)
            G.set_turned(prog)
            sh = [G.sheet_state(k, float(p), cw[k])[::12][:, :, [0, 2]] for k, p in enumerate(prog)]
            for a in range(max(0, landed - 2), min(n - 1, landed + 2)):
                assert mind(sh[a], sh[a + 1]) >= G.SHEET_T - 1e-4, (landed, u, a)
    G.configure(10, 1.4318, page_shape='flat')


def test_the_hand_option_reaches_the_render_and_its_model_ships():
    settings = dict(width=640, height=360, fps=24, start_hold=0.5, turn_seconds=1.0, pause=0.3, end_hold=0.5,
                    curl=1.0, cam={'move': 'none'}, quality='Draft (fastest)', blend='Photo (keeps bright colours)',
                    open_seconds=0, start_closed=False, page_count=6, hand=True)
    book = templates.load(Path(__file__).parent / 'resources' / 'books' / 'leather-journal')
    with tempfile.TemporaryDirectory() as tmp:
        assert bb.make_job(settings, book, [], tmp)['hand'] is True
        assert bb.make_job(dict(settings, hand=False), book, [], tmp)['hand'] is False
    hand = Path(__file__).parent / 'resources' / 'hand' / 'hand.blend'
    assert hand.exists() and hand.stat().st_size > 200_000
    for pic in ('live_glove_albedo.png', 'live_glove_normal.png', 'live_glove_rough_ao.png',
                'live_sleeve_albedo.png', 'live_sleeve_normal.png', 'fps_glove_hardknuckle_Base_color.png'):
        assert (hand.parent / pic).stat().st_size > 1000          # (its pictures ship beside it)
    assert (Path(__file__).parent / 'hand_scene.py').exists()


def test_hand_look_choices_reach_the_render():
    settings = dict(width=640, height=360, fps=24, start_hold=0.5, turn_seconds=1.0, pause=0.3, end_hold=0.5,
                    curl=1.0, cam={'move': 'none'}, quality='Draft (fastest)', blend='Photo (keeps bright colours)',
                    open_seconds=0, start_closed=False, page_count=6, hand=True)
    book = templates.load(Path(__file__).parent / 'resources' / 'books' / 'leather-journal')
    with tempfile.TemporaryDirectory() as tmp:
        plain = bb.make_job(settings, book, [], tmp)
        assert plain['hand_skin'] is None and plain['hand_sleeve'] is None          # built-in look
        glove = bb.make_job(dict(settings, hand_skin='book-leather', hand_sleeve='/x/wool.png'), book, [], tmp)
        assert glove['hand_skin'] and Path(glove['hand_skin']).exists()            # the cover's leather
        assert glove['hand_sleeve'] == '/x/wool.png'


def test_the_left_hand_holds_the_book_unless_turned_off():
    settings = dict(width=640, height=360, fps=24, start_hold=0.5, turn_seconds=1.0, pause=0.3, end_hold=0.5,
                    curl=1.0, cam={'move': 'none'}, quality='Draft (fastest)', blend='Photo (keeps bright colours)',
                    open_seconds=0, start_closed=False, page_count=6, hand=True)
    book = templates.load(Path(__file__).parent / 'resources' / 'books' / 'leather-journal')
    with tempfile.TemporaryDirectory() as tmp:
        assert bb.make_job(settings, book, [], tmp)['hand_left'] is True             # on by default
        assert bb.make_job(dict(settings, hand_left=False), book, [], tmp)['hand_left'] is False
        job = bb.make_job(settings, book, [], tmp)
        assert job['hand_left_style'] == 'on' and job['hand_size'] == 1.0              # defaults
        job = bb.make_job(dict(settings, hand_left_style='under', hand_size=85), book, [], tmp)
        assert job['hand_left_style'] == 'under' and abs(job['hand_size'] - 0.85) < 1e-9
        assert bb.make_job(dict(settings, hand_left_style='sideways', hand_size=5), book, [], tmp)['hand_size'] == 0.4
        assert bb.make_job(dict(settings, hand_left_style='sideways'), book, [], tmp)['hand_left_style'] == 'on'


def test_the_left_hand_moves_aside_for_the_right_one():
    try:
        import hand_scene as H                      # needs Blender's Python module (bpy)
    except ImportError:
        return
    import numpy as np
    a, b, d = H._seg_dist(np.array((0.0, 0, 0)), np.array((1.0, 0, 0)), np.array((0.5, 1, 0)), np.array((0.5, 2, 0)))
    assert abs(d - 1.0) < 1e-9 and np.allclose(a, (0.5, 0, 0)) and np.allclose(b, (0.5, 1, 0))
    poses = [[(0.0, 0, 0), (1.0, 0, 0), (0.0, 0, 1), 0.0, 1.0]] * 5 + [[(1.0, 0, 0), (0.0, 1, 0), (0.0, 0, 1), 1.0, 0.0]] * 5
    sm = H._smooth_poses(poses, 1.2)
    assert len(sm) == 10 and 0 < sm[5][0][0] < 1                                 # the join is eased
    for p in sm:
        assert abs(np.linalg.norm(p[1]) - 1) < 1e-9 and abs(np.dot(p[1], p[2])) < 1e-9   # still square


def test_hand_bake_key_follows_what_moves_the_hands():
    base = dict(fps=24, turn_seconds=1.4, pause=0.8, hand=True, hand_left=True, hand_size=1.0, width=640,
                height=360, quality='draft', out_dir='/a', book={'page_size_cm': [15, 21]}, images=['x'])
    k = bb.hand_bake_key(base)
    assert k == bb.hand_bake_key(dict(base, width=1920, height=1080, quality='cycles', out_dir='/b'))
    assert k != bb.hand_bake_key(dict(base, pause=1.6))
    assert k != bb.hand_bake_key(dict(base, hand_left_style='under'))
    assert k != bb.hand_bake_key(dict(base, hand_size=0.85))
    assert bb.command_hand_bake('blender', 'j.json')[-3:] == [str(bb.HAND_BAKE_SCRIPT), '--', 'j.json']


def test_render_scripts_use_no_undefined_names():
    """The Blender scripts only run inside Blender, so a name used but never set (0.21.0: the
    render failed at its very end) is not caught by importing them: check each function's source."""
    import ast
    import builtins

    def stored(node):
        out = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                out.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                out.add(n.name)
            elif isinstance(n, ast.arg):
                out.add(n.arg)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                out.update((a.asname or a.name).split('.')[0] for a in n.names)
            elif isinstance(n, ast.ExceptHandler) and n.name:
                out.add(n.name)
        return out

    for name in ('journal_scene.py', 'hand_scene.py', 'hand_bake.py'):
        tree = ast.parse((Path(__file__).parent / name).read_text(encoding='utf-8'))
        module = set(dir(builtins)) | {'__file__', '__name__'}
        for node in tree.body:                                   # module level: what it sets itself
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                module.add(node.name)
            else:
                module |= stored(node)
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                module.update(node.names)
        tops = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        tops += [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body if isinstance(m, ast.FunctionDef)]
        for fn in tops:
            used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            missing = used - module - stored(fn)
            assert not missing, f'{name}, {fn.name}(): names used but never set: {sorted(missing)}'


def test_a_journal_always_has_a_strap_and_a_book_never():
    book = templates.load(Path(__file__).parent / 'resources' / 'books' / 'leather-journal')
    journal = templates.for_scene(dict(book, kind='journal'))
    assert journal['strap'] is True and Path(journal['strap_image']).exists()
    plain = templates.for_scene(dict(book, kind='book', strap=True))
    assert plain['strap'] is False and plain['strap_image'] is None


def test_the_strap_bends_but_never_stretches_or_cuts_into_the_book():
    for dims in ({}, dict(page_size_cm=[9.0, 10.5], cover_size_cm=[9.63, 11.53], board_mm=2.0, paper_mm=0.4)):
        G.configure(10, 1.1667 if dims else 1.4318, **G.book_dims(dims))
        top = G.cover_pivot(0.0)[1] + G.TB
        fore = G.XB + G.WC
        length = None
        for u in np.linspace(0, 1, 41):
            for hang in (False, True):
                s, x, z, _ = G._strap_fine(u, hang)
                run = np.hypot(np.diff(x), np.diff(z)).sum()
                length = length or run
                assert abs(run - length) < 1e-6
                over = x < fore
                assert not over.any() or z[over].min() - G.STRAP_T / 2 > top          # over the cover, not in it
                assert hang or z.min() >= G.STRAP_T / 2 - 1e-4                        # and not in the table
        shut, _ = G.strap_mesh(0.0)
        reach = (fore - shut[:, 0].min()) / G.WC
        assert 0.6 < reach < 0.72                                                     # two thirds, as in the game
        loose, _ = G.strap_mesh(1.0)
        assert loose[:, 0].min() > fore
        # by the time its end lifts off the cover it has left the keeper
        assert G.strap_mesh(0.5)[0][:, 0].min() > G.XB + (G.KEEPER_AT * G.WC + G.KEEPER_W / 2) - 0.01
        for (points, normals), rows in ((G.strap_mesh(0.3), G.STRAP_N), (G.keeper_mesh(), G.KEEPER_N)):
            for a, b, c, _d in G.strip_faces(rows)[0]:
                out = np.cross(points[b] - points[a], points[c] - points[a])
                assert out @ normals[a] > -1e-9                                       # every face looks outwards


def test_the_strap_is_undone_before_the_cover_opens():
    for start in (1, 10, 48, 200):
        u = [G.strap_u_at(f, start, 60, True) for f in range(start + 2)]
        assert u[0] == 0.0 and u[start] == 1.0 and u == sorted(u)
    assert G.strap_u_at(0, 0, 60, False) == 1.0


def test_the_hand_models_artist_is_credited_with_a_link():
    import app
    assert 'https://sketchfab.com/teenjust500' in app.SOURCES_HTML
    assert 'CC BY 4.0' in app.SOURCES_HTML and 'Hand With Gloves' in app.SOURCES_HTML


def test_captured_turn_motion_ships():
    """The page turns captured from RDR2 are packaged and well formed."""
    import os
    import numpy as np
    d = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'hand', 'rdr2_turns.npz'))
    for k in ('fwd', 'back'):
        assert d[k].shape[1] == 6 and len(d[k]) > 30 and np.isfinite(d[k]).all()
        a, b = d[k + '_marks']
        assert a < b
    assert 0.9 < float(d['rest'][0]) < 1.1          # resting on the right edge


def test_the_two_open_pages_touch_at_the_gutter_with_no_gap_to_see_through():
    """Owner (2026-12-11): a dark slot showed between the two middle pages. The two pages you see
    are sewn next to each other at the crest, one sheet thickness apart (they touch), however
    thick the paper; the pages under them keep their places."""
    for sheets, book in ((10, None), (10, {'page_size_cm': [9.0, 10.5], 'paper_mm': 0.4, 'board_mm': 2.0}),
                         (25, None)):
        G.configure(sheets, 1.4318, **G.book_dims(book) if book else {})
        G.set_opening(G.THETA_OPEN)
        n = G.N_SHEETS
        for turned in range(1, n):
            seams = np.array([G.open_seam(k, turned) for k in range(n)])
            gap = np.linalg.norm(seams[turned] - seams[turned - 1])
            assert G.SHEET_T - 1e-4 <= gap <= 1.2 * G.SHEET_T, (sheets, book, turned, gap, G.SHEET_T)
    G.configure(10, 1.4318, pitch=0.0030, sheet_t=0.0024, board_t=0.028)
    G.set_opening(G.THETA_OPEN)


def test_turned_pages_go_with_the_cover_when_the_book_closes():
    """SPEC-001 item 4: close the book wherever you are. The turned pages lie on the front cover
    at every angle (never under it), pages never cut into each other more than they already do
    while the book opens (0.9 of a sheet at the seams), and the closed book is the same closed
    book whichever page it was closed at."""
    book = {'page_size_cm': [9.0, 10.5], 'paper_mm': 0.4, 'board_mm': 2.0}
    G.configure(10, 10.5 / 9, **G.book_dims(book))
    n = G.N_SHEETS
    for turned in (1, 5, 9):
        prog = [1.0] * turned + [0.0] * (n - turned)
        for th in np.linspace(G.THETA_OPEN, 0.0, 16):
            G.set_opening(th)
            G.set_turned(prog)
            cw = G.curve_weights(prog)
            sh = [G.sheet_state(k, prog[k], cw[k])[::12][:, :, [0, 2]] for k in range(n)]
            for k in range(n - 1):
                d = min(np.min(np.linalg.norm(sh[k][i][:, None] - sh[k + 1][i][None], axis=2))
                        for i in range(sh[k].shape[0]))
                assert d >= 0.88 * G.SHEET_T, (turned, th, k, d / G.SHEET_T)
            d_, nrm = G.rot(th, (1.0, 0.0)), G.rot(th, (0.0, -1.0))
            rel = sh[0].reshape(-1, 2) - G.cover_pivot(th)
            over = (rel @ d_) > 0.02
            assert (rel @ nrm)[over].min() >= G.SHEET_T / 2 - 1e-4, (turned, th)
        # closed: every page lies flat in the closed block, as if none had been turned
        closed = [G.sheet_state(k, prog[k], 0.0)[12][-1, 2] for k in range(n)]
        G.set_turned([0.0] * n)
        plain = [G.sheet_state(k, 0.0, 0.0)[12][-1, 2] for k in range(n)]
        assert np.allclose(closed, plain, atol=0.6 * G.PITCH), (turned, closed, plain)
    G.configure(10, 1.4318, pitch=0.0030, sheet_t=0.0024, board_t=0.028)
    G.set_opening(G.THETA_OPEN)
    G.set_turned([0.0] * G.N_SHEETS)
