"""Every test uses throwaway settings, data and projects folders, never the owner's real ones
(the app saves its work after each change). Tests that open the window and can also be started
on their own (python test_x.py) begin with "import conftest", before "import app"."""
import atexit
import os
import shutil
import tempfile

_TEMP = tempfile.mkdtemp(prefix='mc-test-')
atexit.register(shutil.rmtree, _TEMP, ignore_errors=True)
for _name, _folder in (('APPDATA', 'appdata'), ('MOTIONCRAFT_PROJECTS', 'projects')):
    os.environ[_name] = os.path.join(_TEMP, _folder)
    os.makedirs(os.environ[_name])

os.environ['MOTIONCRAFT_HANDS'] = os.path.join(_TEMP, 'no-hands')       # (never the owner's own hands)

from PySide6 import QtCore  # noqa: E402

_Real = QtCore.QSettings
_Real.setPath(_Real.Format.IniFormat, _Real.Scope.UserScope, os.path.join(_TEMP, 'settings'))


class QSettings(_Real):
    """QSettings(company, app) always means the registry, whatever setDefaultFormat says: use a file instead."""

    def __init__(self, company, app):
        super().__init__(_Real.Format.IniFormat, _Real.Scope.UserScope, company, app)


QtCore.QSettings = QSettings
