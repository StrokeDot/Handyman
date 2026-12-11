"""The video's steps (close, open at a page...) are saved with the project and come back."""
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
    w._add_close('as_is')
    kinds = [c.kind for c in w.timeline_panel.editor.clips()]
    assert 'close' in kinds
    saved = w._state()
    assert saved['timeline_by_hand'] and saved['clip_list']

    old = dict(saved, timeline_by_hand=False, clip_list=None)   # an older project: rebuilt steps
    w._apply_state(old)
    assert 'close' not in [c.kind for c in w.timeline_panel.editor.clips()]

    w._apply_state(saved)
    assert [c.kind for c in w.timeline_panel.editor.clips()] == kinds
    w.deleteLater()
