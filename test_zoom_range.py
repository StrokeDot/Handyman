"""Close-up zoom reaches past the old stop without pushing through the subject."""
import os

import numpy as np
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication
from app import Studio
import camera_fit as cf
import journal_geom as journal

ASPECT = 16 / 9
TARGET = (0, 0, 0.105)
POINTS = cf.book_points(1.0, 1.4, 0.05, TARGET[2], cinematic=True)


def test_main_view_zoom_scroll_and_saved_state_pass_the_old_stop():
    qt = QApplication.instance() or QApplication([])
    window = Studio()
    try:
        assert (window.zoom.minimum(), window.zoom.maximum()) == (50, 500)
        window._set_cam(dict(window._cam(), zoom=1.0))
        assert window.zoom.value() == 100
        window.zoom.setValue(250)
        window.framing.zoomed.emit(1)
        assert window.zoom.value() == 270
        window.framing.zoomed.emit(40)
        assert window._cam()['zoom'] == 5.0
        window._set_cam(dict(window._cam(), zoom=4.0))
        assert window._cam()['zoom'] == 4.0
    finally:
        window.deleteLater()
        qt.processEvents()


@pytest.mark.parametrize('move, frac', [('none', 0), ('push', 1), ('pull', 0), ('drift', 1)])
def test_extended_book_zoom_uses_lens_without_new_clipping(move, frac):
    c = dict(cf.PRESETS['Low angle'], turn=25, shift_x=0.2, zoom=2.5, move=move)
    old = cf.shot(c, frac, TARGET, 2.1, 1.5, POINTS, ASPECT, cinematic=True)
    new = cf.shot(dict(c, zoom=5.0), frac, TARGET, 2.1, 1.5, POINTS, ASPECT, cinematic=True)
    assert np.allclose(new[0], old[0])
    assert np.allclose(new[1:4], old[1:4])
    assert new[4] == pytest.approx(old[4] * 2)


@pytest.mark.parametrize('mode', ['closer', 'lens'])
def test_extended_journal_zoom_preserves_existing_camera_distance(mode):
    journal.configure(10, 1.4318)
    c = dict(cf.PRESETS['Eye level (reading at a desk)'], zoom_mode=mode, zoom=2.5, move='push')
    old = journal.camera(c, 1.0, ASPECT, cinematic=True)
    new = journal.camera(dict(c, zoom=5.0), 1.0, ASPECT, cinematic=True)
    assert np.allclose(new[0], old[0])
    assert new[4] == pytest.approx(old[4] * 2)
