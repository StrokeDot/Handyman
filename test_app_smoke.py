"""Opens the main window off-screen and pokes the main controls (runs on the Windows build machine)."""
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['APPDATA'] = tempfile.mkdtemp()
os.environ['MOTIONCRAFT_PROJECTS'] = tempfile.mkdtemp()

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())

import app  # noqa: E402
from book_dialog import BookDialog  # noqa: E402

# never the owner's real settings: QSettings(company, app) goes to the registry whatever the default format is
app.QSettings = lambda org, name: QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, org, name)


def main():
    qt = QApplication(sys.argv)
    w = app.Studio()
    w.show()
    w._pages_changed()
    n = w.pages.count()
    assert n == 2 * w.page_count.value()              # the book always has all its pages
    w._add_blank()
    assert w.pages.count() == n + 2                   # one more sheet = two more pages
    w._move_page(-1)
    assert 'turn' in w.summary.text()
    state = w._state()
    assert w._apply_state(state) == 0
    job = w._job(w._values(), tempfile.mkdtemp())
    assert job['book']['leather_color'] and job['open_seconds'] > 0
    assert job['opening_style'] == 'standard'
    w.hand_turns.setChecked(True)
    w.opening_style.setCurrentIndex(w.opening_style.findData('cinematic'))
    saved = w._state()
    job = w._job(w._values(), tempfile.mkdtemp())
    assert saved['opening_style'] == job['opening_style'] == 'cinematic'
    assert saved['hand'] and not job['hand'] and not w.hand_turns.isEnabled()
    w._apply_state(state)
    w._apply_state(saved)
    assert w.opening_style.currentData() == 'cinematic' and not w._values()['hand']
    w._apply_state(state)
    for name in app.cf.PRESETS:
        w.shot.setCurrentText(name)
        assert w._cam()['tilt'] == round(app.cf.PRESETS[name]['tilt'])
        if w.live is None:
            assert not w.framing.grab().isNull()      # the outline draws without errors
    t0, tilt0 = w.turn.value(), w.tilt.value()
    w._orbit(-40, -20)                                # dragging the outline moves the camera
    assert w.turn.value() > t0 and w.tilt.value() < tilt0
    w._pan(30, 0)
    assert w.shift_x.value() < 0
    z0 = w.zoom.value()
    w.framing.zoomed.emit(2)
    assert w.zoom.value() > z0
    w.turn.setValue(25)
    w.zoom.setValue(180)
    w.move.setCurrentText('Slow push-in')
    assert w._cam()['move'] == 'push' and w._cam()['turn'] == 25
    w._apply_state(dict(w._state(), cam=dict(tilt=40, turn=-10, roll=5, lens=28, zoom=1.3, move='drift')))
    assert w._cam()['tilt'] == 40 and w._cam()['move'] == 'drift'
    assert all(num.text() == f'{sl.value()}{unit}' for num, sl, unit in w._cam_numbers)
    job = w._job(w._values(), tempfile.mkdtemp())
    assert job['cam']['lens'] == 28
    # the Scene tab: one thing selected at a time, with only its own settings shown
    for key, box in (('left', w.hand_left_style), ('right', w.hand_skin), ('book', w.pos_x)):
        w.scene_rows[key].click()
        assert [k for k, b in w.scene_rows.items() if b.isChecked()] == [key]
        assert box.isVisibleTo(w.side_tabs.widget(0))
    assert not w.hand_skin.isVisibleTo(w.side_tabs.widget(0))
    # Cancel and the progress bar are there only while Blender works
    w._busy(True)
    assert w.cancel_btn.isVisible() and not w.render_btn2.isEnabled() and not w.still_btn.isEnabled()
    w._busy(False)
    assert not w.cancel_btn.isVisible() and w.render_btn2.isEnabled() and w.still_btn.isEnabled()
    w.settings_btn.click()
    assert w.side.currentIndex() == 1
    w.settings_btn.click()
    assert w.side.currentIndex() == 0
    # Playback controls work whether or not this machine has OpenGL.
    w._refresh_live()
    if w.live is not None:
        w._toggle_play()
        assert w.live.playing
        w.speed.setCurrentText('2×')
        assert w.live.speed == 2.0
        w._toggle_play()
        w._scrubbed(5)
        assert int(w.live.frame) == 5
    d = BookDialog(w._book(), w)
    b = d.result_book()
    assert b['name'] and b['emblem_style'] in ('medallion', 'deboss')
    w.close()
    qt.quit()
    print('ok app smoke')


if __name__ == '__main__':
    main()
