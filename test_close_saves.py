"""Closing the app saves its state (pages, steps), so the next start shows the same work."""
import json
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


def test_closing_saves_the_state():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    from clips import Clip
    w.timeline_panel.set_clips([Clip('open', 0, 30), Clip('turn', 40, 50), Clip('close', 100, 30),
                                Clip('open', 140, 30, page=6)])
    w._timeline_changed()                                   # the steps made by hand
    w.close()
    saved = json.loads(QSettings('StrokeDot', app.APP_NAME).value('state', '{}'))
    assert saved.get('timeline_by_hand') is True
    assert 'pages' in saved
