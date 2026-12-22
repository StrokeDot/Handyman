"""The tests must never read or write the owner's real settings, books or projects."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import conftest  # noqa: F401,E402

from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402
import paths  # noqa: E402
import project_files  # noqa: E402


def test_the_window_uses_throwaway_settings_and_folders():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    temp = Path(tempfile.gettempdir()).resolve()
    for place in (w.settings.fileName(), paths.user_dir(), project_files.autosave_path()):
        assert Path(place).resolve().is_relative_to(temp), place
    w.deleteLater()
