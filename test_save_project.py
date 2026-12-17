"""One-click saving, the axis ball and where a book's pictures came from."""
import json
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtGui import QKeySequence, QShortcut  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

import app  # noqa: E402
import project_files as pf  # noqa: E402


def test_a_first_save_goes_on_in_the_project_with_the_same_pages(tmp_path):
    work = {'book': 'b', 'pages': [{'kind': 'image', 'image': 'a.png'}], 'cam': 1}
    pf.write_autosave(work, tmp_path, now=1000)
    assert pf.same_work(work, tmp_path) is None                   # the automatic copy is not a project
    pf.save({'book': 'b', 'pages': [None, {'kind': 'text'}]}, tmp_path / 'Other.hmproj')
    mine = pf.save(dict(work, cam=2), tmp_path / 'Mine.hmproj')
    assert pf.same_work(work, tmp_path) == mine
    assert pf.same_work({'book': 'b', 'pages': []}, tmp_path) is None


def test_saving_keeps_the_version_before(tmp_path):
    p, two = tmp_path / 'Book.hmproj', tmp_path / 'Book 2.hmproj'
    pf.save({'n': 0}, two)
    pf.save({'n': 1}, two, now=100000)
    for n in range(9):
        pf.save({'n': n}, p, now=200000 + n * 3600)
    copies = sorted((tmp_path / 'Backups').glob('Book 1970-*.hmproj'))
    assert len(copies) == pf.KEEP and json.loads(copies[-1].read_text())['n'] == 7
    assert len(list((tmp_path / 'Backups').glob('Book 2 *.hmproj'))) == 1      # another project's copies stay
    assert json.loads(p.read_text())['n'] == 8
    assert pf.new_path('Book', tmp_path).name == 'Book 3.hmproj'
    assert pf.new_path('a/b: "c"?', tmp_path).name == 'ab c.hmproj'


def test_named_save_asks_nothing_and_opening_another_switches(tmp_path, monkeypatch):
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    first = tmp_path / 'Named.hmproj'
    pf.save(w._state(), first)
    w._set_project(first)

    def asked_for_a_name(*_a, **_k):
        raise AssertionError('Save project asked for a name')
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', asked_for_a_name)
    w._save_project()
    assert w.project_path == first and first.exists() and first.stem in w.windowTitle()
    w.turn.setValue(33)
    w._save_project()
    assert w.project_path == first and json.loads(first.read_text(encoding='utf-8'))['cam']['turn'] == 33

    other = tmp_path / 'Other.hmproj'
    other.write_text(json.dumps(dict(w._state(), cam=dict(w._cam(), turn=5))), encoding='utf-8')
    w.turn.setValue(60)                                            # not saved: asked before it is replaced
    asked = []
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (str(other), ''))
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: asked.append(1) or QMessageBox.StandardButton.Cancel)
    w._open_project()
    assert asked and w.project_path == first and w.turn.value() == 60
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.Save)
    w._open_project()
    assert json.loads(first.read_text(encoding='utf-8'))['cam']['turn'] == 60
    assert w.project_path == other and w.turn.value() == 5
    w.deleteLater()



def test_ctrl_s_asks_for_first_project_name_and_then_saves_in_place(tmp_path, monkeypatch):
    qt = QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    w._set_project(None)
    prompts = []
    selected = iter(['', str(tmp_path / 'My new book')])

    def pick(_parent, title, suggested, kind):
        prompts.append((title, suggested, kind))
        return next(selected), kind

    monkeypatch.setattr(QFileDialog, 'getSaveFileName', pick)
    try:
        # Verify the real Save binding and its handler without relying on window focus.
        save_keys = QKeySequence.keyBindings(QKeySequence.StandardKey.Save)
        shortcuts = [sc for sc in w.findChildren(QShortcut)
                     if sc.key() in save_keys and sc.isEnabled()]
        assert len(shortcuts) == 1
        ctrl_s = shortcuts[0].activated.emit

        ctrl_s()
        assert len(prompts) == 1 and w.project_path is None
        assert list(tmp_path.iterdir()) == []
        ctrl_s()
        path = tmp_path / 'My new book.hmproj'
        assert len(prompts) == 2 and 'Name' in prompts[1][0] and '*.hmproj' in prompts[1][2]
        assert w.project_path == path and path.is_file()
        w.turn.setValue(35)
        ctrl_s()
        assert len(prompts) == 2 and w.project_path == path
        assert json.loads(path.read_text(encoding='utf-8'))['cam']['turn'] == 35
    finally:
        w.hide()
        w.deleteLater()
        qt.processEvents()

def test_the_axis_ball_looks_from_the_side_clicked():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    ball = w.nav_ball
    for axis in ('z', 'x', '-y'):
        w._look_from(axis)
        assert ball.balls()[-1][0] == axis                         # that axis now points at the viewer
    w._look_from('z')
    w._look_from('z')
    assert ball.balls()[-1][0] == '-z'                             # again: the opposite side
    w.deleteLater()


def test_the_dialog_remembers_where_a_picture_came_from(tmp_path, monkeypatch):
    QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtGui import QImage
    import journal_dialog as jd
    import templates
    book = next(b for b in templates.list_books() if b.get('engine') == 'journal')
    need = jd.required_size(book, 'front_exterior_image')
    pic = tmp_path / 'My cover.png'
    img = QImage(*need, QImage.Format.Format_RGB32)
    img.fill(0x203050)
    img.save(str(pic))
    d = jd.JournalDialog(book)
    monkeypatch.setattr(jd.QFileDialog, 'getOpenFileName', lambda *a, **k: (str(pic), ''))
    d._choose('front_exterior_image', 'Front')
    assert d._names['front_exterior_image'].text().startswith('My cover.png')
    d.kind.setCurrentIndex(d.kind.findData('journal'))
    assert d.preview.images['strap'] is not None
    saved = templates.save(dict(d.result_book(), folder=str(tmp_path / 'book')), None, d.new_images)
    assert saved['image_sources'] == {'front_exterior_image': str(pic)}
    shown = []
    monkeypatch.setattr(jd, 'show_in_folder', shown.append)
    d2 = jd.JournalDialog(saved)
    d2._show_source('front_exterior_image', 'Front')
    assert shown == [str(pic)]
    d2.kind.setCurrentIndex(d2.kind.findData('book'))
    assert d2.preview.images['strap'] is None
    d2._restore('front_exterior_image')
    assert d2.result_book()['image_sources'] is None
