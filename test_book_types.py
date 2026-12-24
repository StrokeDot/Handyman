import conftest  # noqa: F401  (throwaway settings and folders, before anything of the app)
import sys

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

import image_fit
import journal_dialog as jd
import journal_geom as G
import page_layers as PL
import templates

TYPES = {t['id']: t for t in jd.book_types()}


@pytest.fixture
def dialog(tmp_path):
    QApplication.instance() or QApplication(sys.argv)
    book = templates.duplicate(next(b for b in templates.list_books() if b.get('engine') == 'journal'), 'Types test')

    def reopen(b=None):
        return jd.JournalDialog(b or book)
    return reopen


def pick(d, name):
    d.type.setCurrentIndex(list(TYPES).index(name))
    d._type_chosen(d.type.currentIndex())


def saved(d):
    d._save()
    return templates.save(d.result_book(), None, d.new_images)


def photo(path, w=1800, h=1200):
    """Red, green and blue thirds with a white square in the middle."""
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    for i, c in enumerate(('#ff0000', '#00ff00', '#0000ff')):
        p.fillRect(i * w // 3, 0, w // 3, h, QColor(c))
    p.fillRect(w // 2 - 150, h // 2 - 150, 300, 300, QColor('white'))
    p.end()
    img.save(str(path))
    return path


def white_box(path):
    img = QImage(str(path)).convertToFormat(QImage.Format.Format_RGB888)
    a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width() * 3]
    ys, xs = np.where(a.reshape(img.height(), img.width(), 3).min(axis=2) > 200)
    return xs.max() - xs.min() + 1, ys.max() - ys.min() + 1


def test_every_type_can_be_drawn_and_is_named_again_when_reopened(dialog):
    for name, t in TYPES.items():
        lo = G.min_cover(t['page_size_cm'][1] / t['page_size_cm'][0], t.get('soft_cover'))
        assert all(c >= m * t['page_size_cm'][0] - 1e-6 for c, m in zip(t['cover_size_cm'], lo)), name
        assert (0.2 if t.get('soft_cover') else 1.0) <= t['board_mm'] <= 10 and 0.15 <= t['paper_mm'] <= 1.0
        d = dialog()
        pick(d, name)
        b = saved(d)
        assert b['kind'] == t['kind'] and int(b['page_count']) == 10
        if name != 'leather-journal':
            assert b['page_size_cm'] == t['page_size_cm'] and b['cover_size_cm'] == t['cover_size_cm']
        assert (b.get('block_mm'), b.get('soft_cover')) == (t.get('block_mm'), t.get('soft_cover'))
        for w, h in ((b['image_sizes'][f], jd.required_size(b, f)) for f in jd.COVER_FIELDS):
            assert tuple(w) == h
        for f in jd.COVER_FIELDS:
            assert image_fit.size_of(templates._texture_path(b, b[f])) == jd.required_size(b, f)
        again = dialog(b)
        assert again.type.currentText() == t['name']
        again.page_w.setValue(t['page_size_cm'][0] + 1)
        assert again.type.currentText() == jd.OWN_SIZES


def test_pages_of_every_type_stay_apart_while_the_book_closes():
    least = {}
    for name, t in TYPES.items():
        G.configure(10, t['page_size_cm'][1] / t['page_size_cm'][0], **G.book_dims(t))
        n = G.N_SHEETS
        for turned in (1, 5, 9):
            prog = [1.0] * turned + [0.0] * (n - turned)
            for th in np.linspace(G.THETA_OPEN, 0.0, 6):
                G.set_opening(th)
                G.set_turned(prog)
                cw = G.curve_weights(prog)
                sh = [G.sheet_state(k, prog[k], cw[k])[::12][:, :, [0, 2]] for k in range(n)]
                for k in range(n - 1):
                    gap = min(np.min(np.linalg.norm(sh[k][i][:, None] - sh[k + 1][i][None], axis=2))
                              for i in range(sh[k].shape[0]))
                    least[name] = min(least.get(name, 9), gap / G.SHEET_T)
    G.configure(10, 1.4318, pitch=0.0030, sheet_t=0.0024, board_t=0.028)
    G.set_opening(G.THETA_OPEN)
    print(least)
    # no type comes closer than the journal the owner already uses
    assert min(least.values()) >= least['leather-journal'] - 0.02, least


def set_book(t):
    G.configure(10, t['page_size_cm'][1] / t['page_size_cm'][0], **G.book_dims(t))


@pytest.fixture
def plain_after():
    yield
    G.configure(10, 1.4318, pitch=0.0030, sheet_t=0.0024, board_t=0.028)
    G.set_split(0.0)
    G.set_opening(G.THETA_OPEN)
    G.set_turned([0.0] * 10)


def test_the_four_templates_come_first_with_their_real_sizes(plain_after):
    want = {'bible-small': ([9.84, 15.24], 28.0), 'bible': ([16.19, 23.5], 43.0),
            'paperback': ([15.24, 22.86], 19.6), 'diary': ([17.0, 19.8], 15.1)}
    assert list(TYPES)[:4] == list(want) and list(TYPES)[4] == 'leather-journal'
    for name, (page, thick) in want.items():
        t = TYPES[name]
        assert t['page_size_cm'] == page
        for sheets in (4, 10, 20):                      # the pages you turn never make a thick book thicker
            if sheets == 10 or t.get('block_mm'):
                G.configure(sheets, page[1] / page[0], **G.book_dims(t))
                closed = (G.cover_pivot(0.0)[1] + G.TB) * page[0] * 10
                assert abs(closed - thick) < 0.05, (name, sheets, closed)
    set_book(TYPES['paperback'])
    assert abs(G.XB + G.WC - G.W) < 1e-9 and abs(G.HC - G.H) < 1e-9          # flush with the pages


def _apart(a, b):
    """Least distance of two pages (as lines), and whether they cross."""
    p, q = b[:-1], b[1:]
    d = q - p
    t = np.clip(((a[:, None] - p) * d).sum(-1) / (d * d).sum(-1), 0, 1)
    near = np.linalg.norm(a[:, None] - (p + t[..., None] * d), axis=-1).min()
    side = lambda u, v, w: (v[..., 0] - u[..., 0]) * (w[..., 1] - u[..., 1]) - (v[..., 1] - u[..., 1]) * (w[..., 0] - u[..., 0])  # noqa: E731
    a0, a1 = a[:-1, None], a[1:, None]
    p, q = p[None], q[None]
    return near, bool(((side(a0, a1, p) * side(a0, a1, q) < 0) & (side(p, q, a0) * side(p, q, a1) < 0)).any())


def _pile(prog):
    """Every page from the front cover to the back: left block's top, sheets, right block's top."""
    G.set_turned(prog)
    cw = G.curve_weights(prog)
    out = [G.block_lines('L')[0]] if G.block_height('L') > 0.002 else []
    out += [G.sheet_state(k, prog[k], cw[k])[12][:, [0, 2]] for k in range(G.N_SHEETS)]
    return out + ([G.block_lines('R')[0]] if G.block_height('R') > 0.002 else [])


@pytest.mark.parametrize('name', ['bible-small', 'bible', 'paperback'])
def test_a_thick_books_pages_never_cut_into_each_other(name, plain_after):
    for shape in ('flat', 'very curved'):
        set_book(TYPES[name])
        G.configure(page_shape=shape, block=G.T + G.BK, soft=G.SOFT)
        for split in (0.0, 0.3, 0.5, 0.8, 1.0):
            G.set_split(split)
            for th in np.linspace(G.THETA_OPEN, 0.0, 7):                   # closing at any page
                G.set_opening(th)
                for turned in (0, 1, 5, 9, 10):
                    pile = _pile([1.0] * turned + [0.0] * (10 - turned))
                    for k, (a, b) in enumerate(zip(pile, pile[1:])):
                        gap, crossed = _apart(a, b)
                        assert not crossed and gap > 0.45 * G.SHEET_T, (shape, split, th, turned, k, gap / G.SHEET_T)
                pv = G.cover_pivot(th)
                out = pv + G.rot(th, (0.0, G.TB))
                assert min(out[1], (out + G.rot(th, (G.WC, 0.0)))[1]) > -1e-6, (split, th)     # not through the table
            G.set_opening(G.THETA_OPEN)
            for turned in (0, 4, 9):                                       # turning a page
                for u in np.linspace(0.05, 0.95, 10):
                    pile = _pile([1.0] * turned + [float(u)] + [0.0] * (9 - turned))
                    assert not any(_apart(a, b)[1] for a, b in zip(pile, pile[1:])), (shape, split, turned, u)


def test_a_thick_book_moves_smoothly_and_is_one_pile_when_closed(plain_after):
    set_book(TYPES['bible'])
    for split in (0.0, 0.5, 1.0):
        G.set_split(split)
        prog = [1.0] * round(split * 10) + [0.0] * (10 - round(split * 10))
        last = None
        for th in np.linspace(0.0, G.THETA_OPEN, 181):
            G.set_opening(th)
            now = np.array(_pile(prog))
            if last is not None:
                assert np.linalg.norm(now - last, axis=2).max() < 0.075, (split, th)    # a degree at a time: no jump
            last = now
        G.set_opening(0.0)
        for page in _pile(prog):
            assert np.ptp(page[:, 1]) < 1e-6 and abs(page[0, 0]) < 1e-6                  # flat, one square pile


def test_a_thick_book_parts_where_it_is_opened():
    import scene
    clip = lambda kind, start, n, **p: dict(kind=kind, start=start, duration=n, **p)  # noqa: E731
    sc = scene.Scene(0, 1.45, 0.5, 30, open_seconds=1.0, page_count=10, start_hold=0.5)
    assert {sc.evaluate(f)['block_split'] for f in range(sc.frames)} == {0.5}
    sc = scene.Scene(2, 1.45, 0.0, 30, open_seconds=1.0, page_count=10)
    assert {sc.evaluate(f)['block_split'] for f in range(sc.frames)} == {0.0}
    # closed after three pages and opened again there: parted there, changed only while closed
    clips = [clip('open', 0, 20)] + [clip('turn', 20 + 20 * k, 20) for k in range(3)] + \
            [clip('close', 80, 20), clip('open', 110, 20)]
    sc = scene.Scene(0, 1.45, 0.0, 30, page_count=10, clip_list=clips)
    got = [sc.evaluate(f)['block_split'] for f in range(sc.frames)]
    assert got[0] == 0.0 and abs(got[-1] - 0.3) < 1e-9
    for f in range(1, sc.frames):
        assert got[f] == got[f - 1] or sc.opening(f) <= 1e-6


def test_opening_and_saving_changes_nothing(dialog):
    d = dialog()
    before = {k: d.orig_book.get(k) for k in templates.DEFAULTS}
    b = saved(d)
    assert d.new_images == {} and {k: b.get(k) for k in templates.DEFAULTS} == before


def test_same_shape_but_another_real_size_is_kept(dialog):
    d = dialog()
    for w, v in ((d.page_w, 10.0), (d.page_h, 14.32)):
        w.setValue(v)
    assert not d.shape_changed() and saved(d)['page_size_cm'] == [10.0, 14.32]


@pytest.mark.parametrize('field', ['front_exterior_image', 'spine_exterior_image'])
def test_a_picture_is_cropped_again_from_the_original(dialog, tmp_path, monkeypatch, field):
    pic = photo(tmp_path / 'My photo.png')
    raw = pic.read_bytes()
    monkeypatch.setattr(jd.QFileDialog, 'getOpenFileName', lambda *a, **k: (str(pic), ''))
    d = dialog()
    d._choose(field, 'x')
    d.crops[field]['off'] = [0.1, 0.0]
    d._finish(field, d.crops[field])
    b = saved(d)
    pic.unlink()                                    # the book keeps the original itself
    first = QImage(templates._texture_path(b, b[field]))
    for name in ('square', 'paperback', 'leather-journal'):
        d = dialog(b)
        pick(d, name)
        b = saved(d)
        path = templates._texture_path(b, b[field])
        assert image_fit.size_of(path) == d._need(field)
        assert (templates.Path(b['folder']) / b['image_crops'][field]['file']).read_bytes() == raw
        if field == 'front_exterior_image':
            w, h = white_box(path)
            assert abs(w - h) <= 3                  # still a square: never stretched
    # back to the first type: the same crop again (sizes are whole pixels, so it may be 1 px off)
    again = QImage(path)
    assert abs(again.height() - first.height()) <= 1 and again.width() == first.width()
    if field == 'front_exterior_image':
        for x in (5, 300, 540, 800, 1075):
            assert again.pixel(x, 100) == first.pixel(x, 100)


def test_a_spread_picture_keeps_covering_both_pages():
    src, layer = (3000, 1000), PL.new_layer('x')
    PL.fill_canvas(layer, src, (2000, 1432))
    layer['x'] = 0.5 + (layer['w'] - 1) / 2         # dragged as far as it goes
    for canvas in ((2000, 1000), (2000, 1600), (2000, 1432)):
        new = PL.refill(layer, src, canvas)
        w, h = PL.placed_size(new, src, canvas)
        assert w >= canvas[0] - 1 and h >= canvas[1] - 1
        assert new['x'] * canvas[0] - w / 2 <= 1.5 and new['x'] * canvas[0] + w / 2 >= canvas[0] - 1.5
    assert abs(new['w'] - layer['w']) < 1e-3
    small = dict(layer, w=0.4)
    assert PL.refill(small, src, (2000, 1600)) is small


def test_page_pictures_follow_the_book_and_old_projects_stay(tmp_path):
    import app
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    pic = str(photo(tmp_path / 'page.png'))
    w._set_pages([{'kind': 'image', 'image': pic, 'crop': dict(image_fit.CROP)}, {'kind': 'image', 'image': pic}])
    first, old = w._content_images()[:2]
    assert image_fit.size_of(first) == tuple(w._page_size())
    assert image_fit.size_of(old) == (1800, 1200)               # a project from before: as it was
    w._book()['image_sizes'] = dict(w._book()['image_sizes'], page=[982, 982])
    w._refit_pages()
    images = w._content_images()[:2]
    assert [image_fit.size_of(p) for p in images] == [(982, 982)] * 2
    side = w._page_content()[0]
    assert side['crop'] == image_fit.CROP and image_fit.size_of(side['image']) == (1800, 1200)
    box = white_box(images[0])
    assert abs(box[0] - box[1]) <= 3
    w._set_pages(w._page_content())                             # saved and opened again
    assert w._page_content()[0]['crop'] == image_fit.CROP
    w._blank_page(0)
    assert w._page_content()[0] is None
    w.deleteLater()


def test_the_crop_window_opens_where_it_was_left(tmp_path):
    QApplication.instance() or QApplication(sys.argv)
    pic = str(photo(tmp_path / 'p.png'))
    d = image_fit.ImageFitDialog(pic, (500, 700), 'x', crop={'mode': 'fill', 'zoom': 1.5, 'off': [0.3, -0.2], 'file': pic})
    d._accept()
    assert d.crop == {'mode': 'fill', 'zoom': 1.5, 'off': [0.3, -0.2]}
    e = image_fit.ImageFitDialog(pic, (500, 700), 'x', crop={'mode': 'stretch'})
    e._accept()
    assert e.crop['mode'] == 'fill'
