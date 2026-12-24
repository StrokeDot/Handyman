"""The opening screen: every stage draws, a click skips it, and it ends by letting go of the whole screen."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

import intro as opening

APP = QApplication.instance() or QApplication([])


def _screen(width=1280, height=720):
    screen = opening.Intro('NAME', 'no-such-logo.png', '#9A82FF')
    screen.motion = True
    screen.progress = 0.0
    screen.setGeometry(0, 0, width, height)
    screen.fit()
    return screen


def _picture(screen, story, opened=0.0):
    screen.progress, screen.opened = story, opened
    image = QImage(screen.width(), screen.height(), QImage.Format.Format_RGB32)
    p = QPainter(image)
    screen.draw(p)
    p.end()
    return image


def test_every_stage_draws_something_new():
    for size in ((1280, 720), (1707, 960), (3440, 1440), (800, 1280)):
        screen = _screen(*size)
        seen = [_picture(screen, t) for t in (0.1, 0.35, 0.6, 0.8, 1.0)]
        assert all(a != b for a, b in zip(seen, seen[1:])), size


def test_the_page_turns_from_the_right_and_leaves_nothing_behind():
    for size in ((1280, 720), (3440, 1440), (800, 1280)):
        screen = _screen(*size)
        screen.progress = 1.0
        screen.lay_on_page()
        w, h = size
        free = []
        for t in (0.02, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0):
            screen.opened = t
            image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = QPainter(image)
            screen.draw(p)
            p.end()
            row = [image.pixelColor(x, h // 2).alpha() < 255 for x in range(2, w, 7)]
            assert row == sorted(row), (size, t)         # page on the left, program on the right, no gap between two strips
            free.append(sum(row))
        assert free == sorted(free) and free[0] <= 2 and free[-1] == len(row), (size, free)
        assert image.pixelColor(3, 3).alpha() == 0 == image.pixelColor(w - 3, h - 3).alpha()


def test_the_page_keeps_its_width():
    for t in (0.1, 0.4, 0.8):
        curve = opening.page_curve(t, 0.0)
        length = sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(curve, curve[1:]))
        assert abs(length - 1) < 1e-6 and min(c[1] for c in curve) >= 0


def test_a_busy_program_cannot_swallow_the_opening():
    import time
    from PySide6.QtCore import QEventLoop, QTimer
    screen = _screen()
    screen.progress = 1.0
    seen, moved = [], screen._opening
    screen._opening = lambda v: (seen.append(v), moved(v))
    loop = QEventLoop()
    screen.destroyed.connect(loop.quit)
    screen.show()
    screen.finish()
    QTimer.singleShot(100, lambda: time.sleep(1.0))      # the first 3D picture
    QTimer.singleShot(1700, lambda: time.sleep(0.4))     # and a hiccup on the way
    QTimer.singleShot(6000, loop.quit)
    loop.exec()
    assert seen[-1] == 1.0 and len(seen) > 15
    assert max(b - a for a, b in zip([0.0] + seen, seen)) < 0.06     # no jump, so nothing is skipped


def test_a_click_skips_to_the_finished_logo():
    screen = _screen()
    screen.mousePressEvent(None)
    assert screen.progress == 1.0
    ran = []
    screen.wait(lambda: ran.append(1))
    assert ran == [1]


if __name__ == '__main__':
    for name, check in list(globals().items()):
        if name.startswith('test_'):
            check()
    print('OK')
