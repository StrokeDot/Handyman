"""Written by: HENRY II · 2026-12-11. A refused save folder ends the render with a message (no endless
"Starting Blender...": Windows' Controlled folder access blocked Videos and the thread died silently)."""
import os
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['APPDATA'] = tempfile.mkdtemp()

import app  # noqa: E402


def test_blocked_folder_reports_instead_of_hanging(monkeypatch):
    def refuse(self, *a, **k):
        raise PermissionError(13, 'Access is denied', str(self))
    monkeypatch.setattr(Path, 'mkdir', refuse)
    w = app.RenderWorker('blender.exe', {'out_dir': r'C:\Users\x\Videos\MotionCraft\Render_1', 'book': {}})
    got = []
    w.failed.connect(got.append)
    w.run()                                        # same code the thread runs, without the thread
    assert got and 'Controlled folder access' in got[0] and 'Render_1' in got[0]
