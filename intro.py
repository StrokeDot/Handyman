"""Opening screen: a gold light opens a book, its pages race over, and the whole screen turns like a page.

Written by: HENRY II · Date: 2026-12-24
Recipe: AI RECORDS\\lessons\\liked-animations.md. One clock tells the story while the program
loads, the finished logo waits still while the window is built, then the screen opens onto it.
A click or a key skips the story; with Windows' animations off it only fades.
StrokeScribe and MotionCraft share the part from `class Intro` on; the drawing is each app's own.

Use:
    intro = Intro('NAME', logo_path, '#rrggbb'); intro.start()
    intro.wait(load)      # load() runs in the background while the story plays
    ... build and show the main window ...
    intro.finish()        # opens onto the main window
"""
import math
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QEventLoop, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient, QRegion)
from PySide6.QtWidgets import QWidget

BACKGROUND = QColor('#0d0b09')
TEXT = QColor('#f5f5f7')
STORY_MS = 1750          # the logo is drawn and the name rises
OPEN_MS = 760            # the screen opens onto the program
LONGEST_WAIT = 2.6       # never wait longer than this for the story itself
BAND = 480               # height of the strip in the middle where the story plays
STAGE = 640              # the story is drawn for a screen this high and grows with the real one


def part(t, a, b):
    """The slice a..b of the clock, as 0..1."""
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_open(t):
    """Starts gently and keeps moving until the end: for the opening itself."""
    return t * t * (3 - 2 * t)


def spring(t):
    """0 to 1 with a small overshoot."""
    return 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2


def tint(color, alpha):
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class Line:
    """A drawn line that can be shown from one share of its length to another."""
    def __init__(self, points):
        self.points = [QPointF(*q) for q in points]
        self.at = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            self.at.append(self.at[-1] + math.hypot(b.x() - a.x(), b.y() - a.y()))

    def point(self, share):
        want = share * self.at[-1]
        for i in range(1, len(self.at)):
            if self.at[i] >= want:
                k = (want - self.at[i - 1]) / max(1e-6, self.at[i] - self.at[i - 1])
                a, b = self.points[i - 1], self.points[i]
                return a + (b - a) * k
        return self.points[-1]

    def cut(self, start, end):
        if end <= start:
            return []
        low, high = start * self.at[-1], end * self.at[-1]
        return ([self.point(start)] + [q for q, d in zip(self.points, self.at) if low < d < high] + [self.point(end)])


def light(p, at, radius, color, strength):
    """A soft light that runs out like a bell curve, so it has no edge on the dark screen."""
    glow = QRadialGradient(at, radius)
    for i in range(9):
        k = i / 8
        glow.setColorAt(k, tint(color, strength * (math.exp(-4.5 * k * k) - math.exp(-4.5)) / (1 - math.exp(-4.5))))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(at, radius, radius)


def rising_name(p, name, font, cx, y, t, color):
    """The name comes up letter by letter, each with its own small delay."""
    metrics = QFontMetricsF(font)
    x = cx - metrics.horizontalAdvance(name) / 2
    p.setFont(font)
    for i, letter in enumerate(name):
        k = part(t, i / (len(name) + 6), (i + 6) / (len(name) + 6))
        if k > 0:
            p.setPen(tint(color, min(1.0, k * 1.6)))
            p.drawText(QPointF(x, y + 30 * (1 - ease_out(k))), letter)
        x += metrics.horizontalAdvance(letter)


# ---- MotionCraft's drawing: pages in motion ----------------------------------------------------
LOGO = 216                       # size of the logo on the screen
PAGE_W, PAGE_H = 92, 116         # the drawn book, before the picture of the logo takes over
TILT = -17                       # the book in the logo lies turned like this
GOLD, PALE, PAPER, LEATHER = QColor('#e9b85c'), QColor('#fff0c8'), QColor('#f3e8d2'), QColor('#5b3420')
LEAVES = 6


def _leaf(turn, lift):
    """One leaf, 0 = lying right, 1 = lying left; in between it stands up and bends."""
    a = turn * math.pi
    out_x, up = PAGE_W * math.cos(a), -lift * math.sin(a)
    bend = 26 * math.sin(a) * math.cos(a * 0.9)
    path = QPainterPath(QPointF(0, -PAGE_H / 2))
    path.quadTo(QPointF(out_x * 0.5 + bend, -PAGE_H / 2 + up * 1.1 - 8), QPointF(out_x, -PAGE_H / 2 + up))
    path.lineTo(QPointF(out_x, PAGE_H / 2 + up * 0.72))
    path.quadTo(QPointF(out_x * 0.5 + bend, PAGE_H / 2 + up * 0.8 - 8), QPointF(0, PAGE_H / 2))
    path.closeSubpath()
    return path, out_x


def _book(p, t, alpha):
    p.save()
    p.setOpacity(alpha)
    p.rotate(TILT)
    # it unfolds from its spine where the light arrives, and shrinks to the size it has in the logo
    grow = ease_out(part(t, 0.15, 0.32))
    size = 1 - 0.20 * ease_in_out(part(t, 0.58, 0.76))
    p.scale(size * (0.05 + 0.95 * grow), size)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tint(LEATHER, grow))
    p.drawRoundedRect(QRectF(-PAGE_W - 7, -PAGE_H / 2 - 6, PAGE_W * 2 + 14, PAGE_H + 13), 6, 6)
    for side in (0.0, 1.0):
        path, out_x = _leaf(side, 0)
        paper = QLinearGradient(0, 0, out_x, 0)
        paper.setColorAt(0, tint('#b9a683', grow))
        paper.setColorAt(0.22, tint(PAPER, grow))
        paper.setColorAt(1, tint('#dccfb4', grow))
        p.setBrush(paper)
        p.drawPath(path)
    # the leaves fly over, each a little faster: the motion is the story
    turning = []
    for i in range(LEAVES):
        start = 0.27 + 0.052 * i
        k = ease_in_out(part(t, start, start + 0.22 - 0.012 * i))
        if 0 < k < 1:
            turning.append(k)
    for k in sorted(turning, key=lambda v: -abs(v - 0.5)):
        for ghost in (3, 2, 1):                      # the blur a fast page leaves behind
            path, _x = _leaf(max(0.0, k - ghost * 0.045), 66)
            p.setBrush(tint(PALE, 0.09))
            p.drawPath(path)
        path, out_x = _leaf(k, 66)
        paper = QLinearGradient(0, 0, out_x or 1, 0)
        paper.setColorAt(0, QColor('#a8936c'))
        paper.setColorAt(0.5, PAPER if k > 0.5 else QColor('#fffaf0'))
        paper.setColorAt(1, QColor('#e6d8b8'))
        p.setBrush(paper)
        p.setPen(QPen(tint('#8a744b', 0.5), 0.8))
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
    p.restore()


def _orbit(share, width):
    """The way of the light: in from the right, then around the book like the ring in the logo."""
    if share < 0.32:
        k = share / 0.32
        return QPointF((width / 2 + 40) * (1 - k) + 100 * k, -150 * math.sin(k * math.pi * 0.5) + 74 * (k ** 2))
    a = -0.65 + (share - 0.32) / 0.68 * math.pi * 2.35
    x, y = 126 * math.cos(a), 58 * math.sin(a)
    tilt = math.radians(-32)
    x, y = x * math.cos(tilt) - y * math.sin(tilt), x * math.sin(tilt) + y * math.cos(tilt)
    blend = min(1.0, (share - 0.32) / 0.12)
    return QPointF(100 * (1 - blend) + x * blend, -76 * (1 - blend) + y * blend)


def story(p, intro, t, centre):
    """0..1: a gold light flies in and opens the book, the leaves race over, the light seals the logo."""
    middle = QPointF(centre.x(), centre.y() - 58)
    snap = part(t, 0.68, 0.86)
    p.save()
    p.translate(middle)
    if t > 0.1:
        light(p, QPointF(0, 0), 210, intro.accent, 0.08 * part(t, 0.1, 0.4))
    if snap < 1 and t > 0.15:
        _book(p, t, 1 - part(snap, 0.25, 0.6))
    if snap > 0 and not intro.logo.isNull():
        size = LOGO * (0.90 + 0.10 * spring(snap))
        p.setOpacity(ease_out(part(snap, 0.0, 0.4)))
        p.drawPixmap(QRectF(-size / 2, -size / 2, size, size), intro.logo, QRectF(intro.logo.rect()))
        p.setOpacity(1)
    # the light and its trail
    head = 0.32 * ease_out(part(t, 0.0, 0.20)) + 0.68 * ease_in_out(part(t, 0.14, 0.80))
    gone = part(t, 0.72, 0.88)
    if gone < 1:
        last = None
        for i in range(34, -1, -1):
            share = head - i * 0.0085
            if share <= 0:
                continue
            q = _orbit(share, intro.wide)
            if last is not None:
                k = 1 - i / 34
                p.setPen(QPen(tint(GOLD if k < 0.8 else PALE, k * k * (1 - gone)), 0.8 + 3.4 * k, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawLine(last, q)
            last = q
        if last is not None:
            light(p, last, 52, GOLD, 0.6 * (1 - gone))
            p.setBrush(tint('#fffbe9', 1 - gone))
            p.drawEllipse(last, 3.6, 3.6)
    p.restore()
    rising_name(p, intro.name, intro.font_, centre.x(), centre.y() + 118, part(t, 0.70, 1.0), TEXT)


def _fold(intro, t):
    """Where the turning screen is bent: top and bottom of the line, moving right to left."""
    w, h = intro.width(), intro.height()
    slant = 0.34 * h * math.sin(math.pi * min(1.0, t + 0.12))
    x = w * 1.02 - w * 1.32 * ease_open(t)
    return x + slant, x - slant * 0.35


def opening_hole(intro, t):
    """The whole screen turns over like a page; the program lies under it."""
    top, bottom = _fold(intro, t)
    w, h = intro.width(), intro.height()
    return QPolygonF([QPointF(top, 0), QPointF(w + 2, 0), QPointF(w + 2, h), QPointF(bottom, h)])


def opening_edge(p, intro, t, hole):
    """The part that has come over: the back of the page, in paper colours, with its shadow."""
    top, bottom = _fold(intro, t)
    h = intro.height()
    curl = intro.width() * 0.13 * math.sin(math.pi * min(1.0, 0.12 + t * 0.9))
    shade = QLinearGradient(QPointF(bottom - curl - 70, h / 2), QPointF(bottom - curl, h / 2))
    shade.setColorAt(0, QColor(0, 0, 0, 0))
    shade.setColorAt(1, QColor(0, 0, 0, 150))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade)
    p.drawPolygon(QPolygonF([QPointF(top - curl - 70, 0), QPointF(top - curl, 0), QPointF(bottom - curl, h),
                             QPointF(bottom - curl - 70, h)]))
    normal = QPointF(h, top - bottom)
    normal /= math.hypot(normal.x(), normal.y())
    middle = QPointF((top + bottom) / 2, h / 2)
    paper = QLinearGradient(middle - normal * curl, middle)
    for at, color in ((0, '#4a3a24'), (0.12, '#94815f'), (0.42, '#cdbd9b'), (0.78, '#8b7752'), (1, '#33271a')):
        paper.setColorAt(at, QColor(color))
    p.setBrush(paper)
    p.drawPolygon(QPolygonF([QPointF(top - curl, 0), QPointF(top + 1, 0), QPointF(bottom + 1, h), QPointF(bottom - curl, h)]))


# ---- The screen itself, the same in StrokeScribe and MotionCraft --------------------------------
def _logo(path, size):
    """The app's own logo, unchanged, drawn with the screen's real pixels (sharp at 125-200 %)."""
    image = QImage(str(path))
    if image.isNull():
        return QPixmap()
    screen = QGuiApplication.primaryScreen()
    ratio = max(1.0, float(screen.devicePixelRatio())) if screen is not None else 1.0
    return QPixmap.fromImage(image.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))


def animations_on():
    """Windows' own switch: Settings, Accessibility, Visual effects, Animation effects."""
    if sys.platform != 'win32':
        return True
    try:
        import ctypes
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)      # SPI_GETCLIENTAREAANIMATION
        return bool(on.value)
    except Exception:
        return True


class Intro(QWidget):
    def __init__(self, name, logo_path, accent):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setWindowTitle(name.title() + ' is opening')
        self.name = name
        self.accent = QColor(accent)
        self.logo_path = logo_path
        self.logo = QPixmap()
        self.font_ = QFont('Segoe UI')
        self.font_.setPixelSize(40)
        self.font_.setWeight(QFont.Weight.ExtraBold)
        self.font_.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 114)
        self.motion = animations_on()
        self.progress = 0.0 if self.motion else 1.0
        self.opened = 0.0
        self._finished = False
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(STORY_MS)
        self.anim.valueChanged.connect(self._moved)

    def start(self):
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.fit()
        self.show()
        self.raise_()
        if self.motion:
            QTimer.singleShot(60, self._begin)
        QGuiApplication.processEvents()

    def fit(self):
        self.zoom = max(1.0, self.height() / STAGE)
        self.wide = self.width() / self.zoom
        self.logo = _logo(self.logo_path, LOGO * 1.06 * self.zoom)

    def _begin(self):
        if self.progress < 1.0:
            self.anim.start()

    def _band(self):
        high = round(BAND * self.zoom)
        return QRect(0, (self.height() - high) // 2, self.width(), high)

    def _moved(self, value):
        self.progress = float(value)
        self.update(self._band())                     # only the strip with the story: less to paint

    def skip(self):
        self.anim.stop()
        self.progress = 1.0
        self.update()

    def mousePressEvent(self, _event):
        self.skip()

    def keyPressEvent(self, _event):
        self.skip()

    def wait(self, work=None):
        """Plays the story (at most LONGEST_WAIT seconds) while `work` runs in the background.
        An error in `work` is ignored here: the caller does the same work again afterwards
        and sees the error itself."""
        thread = None
        if work is not None:
            def run():
                try:
                    work()
                except BaseException:
                    pass
            thread = threading.Thread(target=run, name='intro-loading', daemon=True)
            thread.start()
        began = time.perf_counter()
        loop = QEventLoop()
        timer = QTimer()
        timer.setInterval(15)

        def check():
            told = self.progress >= 1.0 or time.perf_counter() - began > LONGEST_WAIT
            if told and (thread is None or not thread.is_alive()):
                loop.quit()
        timer.timeout.connect(check)
        timer.start()
        loop.exec()
        timer.stop()
        self.progress = 1.0
        self.anim.stop()
        self.repaint()

    def finish(self):
        """Opens onto the main window, which is already behind it."""
        if self._finished:
            return
        self._finished = True
        end = QVariantAnimation(self)
        end.setStartValue(0.0)
        end.setEndValue(1.0)
        end.setDuration(OPEN_MS if self.motion else 280)
        end.setEasingCurve(QEasingCurve.Type.Linear)
        end.valueChanged.connect(self._opening if self.motion else lambda v: self.setWindowOpacity(1 - float(v)))
        end.finished.connect(self.close)
        end.start()

    def _opening(self, value):
        self.opened = float(value)
        if self.opened <= 0:
            return
        hole = QRegion(opening_hole(self, self.opened).toPolygon())
        left = QRegion(self.rect()).subtracted(hole)
        if left.isEmpty():                            # an empty mask would mean "show everything"
            self.hide()
            return
        self.setMask(left)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setClipRect(event.rect())
        self.draw(p)
        p.end()

    def draw(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), BACKGROUND)
        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.zoom, self.zoom)
        story(p, self, self.progress, QPointF(0, 0))
        p.restore()
        if self.opened > 0:
            opening_edge(p, self, self.opened, opening_hole(self, self.opened))
