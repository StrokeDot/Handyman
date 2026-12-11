"""The video's steps (an extra open, close, open at a page...) are saved with the project and come back."""
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['APPDATA'] = tempfile.mkdtemp()

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QSettings.setDefaultFormat(QSettings.Format.IniFormat)          # never the owner's real settings
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())

import app  # noqa: E402


def test_steps_made_by_hand_come_back_with_the_project():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    from clips import Clip
    w.timeline_panel.set_clips([Clip('open', 0, 30), Clip('turn', 40, 50), Clip('close', 100, 30),
                                Clip('open', 140, 30, page=6)])
    w._timeline_changed()                                   # the steps made by hand
    kinds = [c.kind for c in w.timeline_panel.editor.clips()]
    assert kinds == ['open', 'turn', 'close', 'open']
    saved = w._state()
    assert saved['timeline_by_hand'] and saved['clip_list']

    old = dict(saved, timeline_by_hand=False, clip_list=None)   # an older project: rebuilt steps
    w._apply_state(old)
    assert not any(c.params.get('page') for c in w.timeline_panel.editor.clips())

    w._apply_state(saved)
    assert [c.kind for c in w.timeline_panel.editor.clips()] == kinds
    w.deleteLater()
