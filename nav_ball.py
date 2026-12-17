"""The axis ball in the corner of the 3D view, like Blender's: it shows which way the camera
looks, dragging it turns the view, and clicking an axis looks from that side (clicking the same
one again looks from the opposite side). X = the book's right, Y = its top edge, Z = straight up."""
import math

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

import camera_fit as cf

SIZE, MARGIN = 104, 12
BALL = 10.0                       # radius of an axis's ball
COLOURS = {'x': '#e2435c', 'y': '#7cb518', 'z': '#2f8bf0'}
AXES = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1), '-x': (-1, 0, 0), '-y': (0, -1, 0), '-z': (0, 0, -1)}
# the camera's (tilt, turn) that looks from each side (the sliders stop just short of straight up)
VIEWS = {'x': (0, 90), '-x': (0, -90), 'y': (0, 180), '-y': (0, 0), 'z': (89, 0), '-z': (-89, 0)}
NAMES = {'x': 'the right', '-x': 'the left', 'y': 'behind the top edge', '-y': 'the front',
         'z': 'straight above', '-z': 'below'}


def view_from(axis, tilt, turn):
    """(tilt, turn) after a click on an axis; the opposite side when the camera is already there."""
    t, r = VIEWS[axis]
    if abs(tilt - t) <= 1 and (abs(t) == 89 or abs((turn - r + 180) % 360 - 180) <= 1):
        t, r = VIEWS[axis[1:] if axis.startswith('-') else '-' + axis]
    return t, r


def side_name(tilt, turn):
    return next((NAMES[a] for a, v in VIEWS.items() if v == (tilt, turn)), 'there')


class NavBall(QWidget):
    orbit = Signal(float, float)          # pixels dragged, as the view's own left-drag
    picked = Signal(str)                  # an axis was clicked: 'x', '-x', 'y' ...

    def __init__(self, view):
        super().__init__(view)
        self.setFixedSize(SIZE, SIZE)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Drag to look around · click X, Y or Z to look from that side, again for the opposite side.\n'
                        "This moves the video's camera. Ctrl+Z brings it back.")
        self.cam = dict(tilt=50.0, turn=0.0, roll=0.0)
        self._from = self._last = self._hover = None
        self._dragged = self._over = False
        view.installEventFilter(self)
        self._place()

    def set_cam(self, cam):
        self.cam = dict(cam)
        self.update()

    def _place(self):
        self.move(max(0, self.parentWidget().width() - SIZE - MARGIN), MARGIN)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Resize:
            self._place()
        return False

    def balls(self):
        """[(axis, x, y, how near the viewer)] in widget pixels, the farthest first."""
        _c, r, u, f = cf.pose(float(self.cam.get('tilt', 50)), float(self.cam.get('turn', 0)),
                              float(self.cam.get('roll', 0)), 1.0, (0.0, 0.0, 0.0))
        c, reach = SIZE / 2, SIZE / 2 - BALL - 3
        out = [(a, c + float(np.dot(v, r)) * reach, c - float(np.dot(v, u)) * reach, -float(np.dot(v, f)))
               for a, v in AXES.items()]
        return sorted(out, key=lambda b: b[3])

    def axis_at(self, p):
        hits = [b for b in self.balls() if math.hypot(b[1] - p.x(), b[2] - p.y()) <= BALL + 2]
        return hits[-1][0] if hits else None                       # the nearest to the viewer

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._from = self._last = e.position()
            self._dragged = False
        e.accept()

    def mouseMoveEvent(self, e):
        p = e.position()
        if self._from is None:
            hover = self.axis_at(p)
            if hover != self._hover:
                self._hover = hover
                self.update()
            return
        if not self._dragged and (p - self._from).manhattanLength() < 4:
            return
        self._dragged = True
        d, self._last = p - self._last, p
        self.orbit.emit(d.x() * 2, d.y() * 2)                      # the ball is small: turn faster

    def mouseReleaseEvent(self, e):
        if self._from is not None and not self._dragged:
            axis = self.axis_at(e.position())
            if axis:
                self.picked.emit(axis)
        self._from = None
        e.accept()

    def mouseDoubleClickEvent(self, e):                            # (not the view's "reset the camera")
        self.mousePressEvent(e)

    def enterEvent(self, _):
        self._over = True
        self.update()

    def leaveEvent(self, _):
        self._over, self._hover = False, None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._over:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 28))
            p.drawEllipse(QRectF(0, 0, SIZE, SIZE))
        mid = QPointF(SIZE / 2, SIZE / 2)
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        for axis, x, y, near in self.balls():
            colour = QColor(COLOURS[axis[-1]]).darker(int(115 - 15 * near))     # farther = a little darker
            at, front = QPointF(x, y), not axis.startswith('-')
            if front:
                p.setPen(QPen(colour, 2.2))
                p.drawLine(mid, at)
            p.setPen(QPen(QColor('#ffffff') if axis == self._hover else colour, 1.6))
            fill = QColor(colour)
            if not front:
                fill.setAlpha(95)
            p.setBrush(fill)
            p.drawEllipse(at, BALL, BALL)
            if front or axis == self._hover:
                p.setPen(QColor('#101014') if front else QColor('#ffffff'))
                p.drawText(QRectF(x - BALL, y - BALL, 2 * BALL, 2 * BALL), Qt.AlignmentFlag.AlignCenter, axis.upper())
        p.end()
