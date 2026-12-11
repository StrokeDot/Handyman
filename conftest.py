"""Every test uses throwaway settings, data and projects folders, never the owner's real ones
(the app saves its work after each change)."""
import os
import tempfile

os.environ['APPDATA'] = tempfile.mkdtemp(prefix='mc-test-appdata-')
os.environ['MOTIONCRAFT_PROJECTS'] = tempfile.mkdtemp(prefix='mc-test-projects-')

from PySide6.QtCore import QSettings  # noqa: E402

QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp(prefix='mc-test-ini-'))
