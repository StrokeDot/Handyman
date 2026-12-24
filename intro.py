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

from PySide6.QtCore import QEventLoop, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient, QTransform)
from PySide6.QtWidgets import QWidget

BACKGROUND = QColor('#0d0b09')
TEXT = QColor('#f5f5f7')
STORY_MS = 2800          # the logo is drawn and the name rises
OPEN_MS = 1500           # the page turns onto the program
LONGEST_WAIT = 3.6       # never wait longer than this for the story itself
CALM = 0.3               # the program must have been free this long before the screen opens
LONGEST_CALM = 5.0       # but the logo never waits longer than this for it
STEP = 0.034             # the opening never jumps further than this (seconds) from one picture to the next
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


# The book in the logo picture: where the drawn book's own directions and middle must end up on it.
IN_LOGO = (0.649, -0.188, 0.268, 0.589, -1.0, 5.4)
IN_SIZE = math.sqrt(IN_LOGO[0] * IN_LOGO[3] - IN_LOGO[1] * IN_LOGO[2])      # how large that is, beside the drawn one
RESTING = 0.225                  # the raised page of the logo: how far that leaf has turned
# The streak of light in the logo, measured on the picture (1000 parts).
STREAK = [((x - 500) * LOGO / 1000, (y - 500) * LOGO / 1000) for x, y in
          ((655, 246), (700, 240), (742, 256), (762, 300), (752, 345), (725, 392), (685, 437), (640, 478), (585, 522),
           (520, 560), (445, 590), (370, 605))]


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


def _book(p, t):
    p.save()
    # it unfolds from its spine where the light arrives, then lies down exactly on the book of the logo
    grow, lie = ease_out(part(t, 0.10, 0.25)), ease_in_out(part(t, 0.46, 0.72))
    turned = math.radians(TILT)
    # from the start in the size of the logo's own book: it may tilt, but never zoom
    first = (IN_SIZE * math.cos(turned), IN_SIZE * math.sin(turned), -IN_SIZE * math.sin(turned), IN_SIZE * math.cos(turned), 0.0, 0.0)
    now = [a + (b - a) * lie for a, b in zip(first, IN_LOGO)]
    p.setTransform(QTransform(*now), True)
    p.scale(0.05 + 0.95 * grow, 1)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tint(LEATHER, grow))
    p.drawRoundedRect(QRectF(-PAGE_W - 7, -PAGE_H / 2 - 6, PAGE_W * 2 + 14, PAGE_H + 13), 6, 6)
    p.setBrush(tint('#c79a4e', grow * lie))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (PAGE_W + 7), sy * (PAGE_H / 2 + 6.5)
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - sx * 17, y), QPointF(x, y - sy * 17)]))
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
        start = 0.21 + 0.058 * i
        k = ease_in_out(part(t, start, start + 0.22 - 0.012 * i))
        if 0 < k < 1:
            turning.append(k)
    last = RESTING * ease_in_out(part(t, 0.52, 0.74))       # this one stays up, as in the logo
    if last > 0:
        turning.append(last)
    for k in sorted(turning, key=lambda v: -abs(v - 0.5)):
        for ghost in (3, 2, 1):                      # the blur a fast page leaves behind
            path, _x = _leaf(max(0.0, k - ghost * 0.045 * (k != last)), 66 - 10 * (k == last))
            p.setBrush(tint(PALE, 0.09))
            p.drawPath(path)
        path, out_x = _leaf(k, 66 - 10 * (k == last))
        paper = QLinearGradient(0, 0, out_x or 1, 0)
        paper.setColorAt(0, QColor('#a8936c'))
        paper.setColorAt(0.5, PAPER if k > 0.5 else QColor('#fffaf0'))
        paper.setColorAt(1, QColor('#e6d8b8'))
        p.setBrush(paper)
        p.setPen(QPen(tint('#8a744b', 0.5), 0.8))
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
    p.restore()


def _flight(width):
    """The way of the light: in from the right, once around the book, then along the streak of the logo."""
    points = []
    for i in range(40):
        k = i / 40
        points.append(((width / 2 + 40) * (1 - k) + 100 * k, -150 * math.sin(k * math.pi * 0.5) + 74 * k ** 2))
    tilt = math.radians(-32)
    for i in range(121):
        k = i / 120
        a = -0.65 + k * (2 * math.pi - 0.186)
        far = 1 - 0.33 * ease_in_out(part(k, 0.45, 1.0))
        x, y = 126 * far * math.cos(a), 58 * far * math.sin(a)
        x, y = x * math.cos(tilt) - y * math.sin(tilt), x * math.sin(tilt) + y * math.cos(tilt)
        blend = ease_in_out(part(k, 0.0, 0.2))
        points.append((100 * (1 - blend) + x * blend, -76 * (1 - blend) + y * blend))
    # a soft curve through the measured points
    way = [points[-1]] + STREAK + [STREAK[-1]]
    for a, b, c, d in zip(way, way[1:], way[2:], way[3:]):
        for i in range(8):
            k = i / 8
            points.append(tuple(0.5 * (2 * q + (r - o) * k + (2 * o - 5 * q + 4 * r - s) * k * k + (3 * q - o - 3 * r + s) * k ** 3)
                                for o, q, r, s in zip(a, b, c, d)))
    return Line(points)


def story(p, intro, t, centre):
    """0..1: a gold light flies in and opens the book, the leaves race over, the light seals the logo."""
    if not hasattr(intro, 'flight') or intro.flight_for != intro.wide:
        intro.flight, intro.flight_for = _flight(intro.wide), intro.wide
    middle = QPointF(centre.x(), centre.y() - 45)
    seal = part(t, 0.68, 0.86)
    p.save()
    p.translate(middle)
    if t > 0.1:
        light(p, QPointF(0, 0), 210, intro.accent, 0.08 * part(t, 0.1, 0.4))
    # The drawn book lies exactly on the book of the logo, so the picture can grow in over it:
    # nothing jumps and nothing turns see-through in between.
    if seal < 1 or intro.logo.isNull():
        _book(p, t)
    if seal > 0 and not intro.logo.isNull():
        p.setOpacity(ease_open(seal))
        p.drawPixmap(QRectF(-LOGO / 2, -LOGO / 2, LOGO, LOGO), intro.logo, QRectF(intro.logo.rect()))
        p.setOpacity(1)
    # the light and its trail
    head = 0.40 * ease_out(part(t, 0.0, 0.18)) + 0.60 * ease_in_out(part(t, 0.10, 0.88))
    gone = part(t, 0.82, 0.94)
    if 0 < t and gone < 1:
        trail = intro.flight.cut(max(0.0, head - 0.20), head)
        for i in range(len(trail) - 1):
            k = (i + 1) / len(trail)
            p.setPen(QPen(tint(GOLD if k < 0.8 else PALE, k * k * (1 - gone)), 0.8 + 3.4 * k, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap))
            p.drawLine(trail[i], trail[i + 1])
        if trail:
            light(p, trail[-1], 52, GOLD, 0.6 * (1 - gone))
            p.setBrush(tint('#fffbe9', 1 - gone))
            p.drawEllipse(trail[-1], 3.6, 3.6)
    p.restore()
    rising_name(p, intro.name, intro.font_, centre.x(), centre.y() + 106, part(t, 0.76, 1.0), TEXT)


# The page turn. The whole screen is the right-hand page of a book: bound along its left edge, lifted at the lower right
# corner, bent over, and laid down to the left, out of sight. Seen from above by a camera CAMERA screen widths away.
STRIPS = 120                     # so many that one plain colour each looks like a smooth bend: far faster than gradients
CAMERA = 2.3
EDGE_LEADS = 0.85                # how much earlier the free edge turns than the bound one: this bends the page
CORNER_LEADS = 0.10              # and how much earlier its lower corner


def page_curve(t, lead):
    """The page from its bound edge to its free one, seen from the side: (along the screen, height, angle), widths of 1."""
    # the last part of the turn happens out of sight, left of the screen: the clock ends just before it
    clock = (0.65 * t + 0.35 * ease_open(t)) * (0.62 + EDGE_LEADS + CORNER_LEADS) + lead - CORNER_LEADS
    x = up = 0.0
    out = [(0.0, 0.0, 0.0)]
    for i in range(STRIPS):
        s = (i + 0.5) / STRIPS
        a = math.pi * ease_open(max(0.0, min(1.0, clock - EDGE_LEADS * (1 - s))))
        x += math.cos(a) / STRIPS
        up += math.sin(a) / STRIPS
        out.append((x, up, a))
    return out


def page_lines(w, h, t):
    """The same page on the screen: its upper and its lower outline."""
    lines = []
    for lead, y in ((0.0, 0.0), (CORNER_LEADS, float(h))):
        line = []
        for x, up, _a in page_curve(t, lead):
            near = CAMERA / (CAMERA - up)
            line.append(QPointF(w / 2 + (x * w - w / 2) * near, h / 2 + (y - h / 2) * near))
        lines.append(line)
    return lines


def page_color(a, front):
    """The page's colour where it stands at this angle: the dark screen in front, paper on its back."""
    if front:
        shine = math.sin(a) ** 2
        return QColor(round(13 + 44 * shine), round(11 + 36 * shine), round(9 + 27 * shine))
    # paper: darkest in the bend, lighter where it lies towards us
    lit = 0.30 + 0.46 * max(0.0, -math.cos(a)) ** 0.8
    return QColor(*(round(c * lit) for c in (243, 228, 198)))


def _logo_on_page(p, intro, upper, lower, pieces):
    """What was on the screen goes along on the page."""
    w, h, front, place = intro.width(), intro.height(), intro.front, intro.front_at
    ratio, high = front.devicePixelRatio(), place.height()
    for first, last in pieces:
        x0, x1 = max(place.left(), w * first / STRIPS), min(place.right(), w * last / STRIPS)
        if x1 <= x0:
            continue
        q = upper[first], upper[last], lower[last], lower[first]

        def at(x, y):
            k, d = (x * STRIPS / w - first) / (last - first), y / h
            top, low = q[0] + (q[1] - q[0]) * k, q[3] + (q[2] - q[3]) * k
            return top + (low - top) * d
        # a piece this narrow is as good as a parallelogram, and that is drawn ten times faster
        y0, y1 = place.top(), place.bottom()
        o, u, v = at(x0, (y0 + y1) / 2), at(x1, (y0 + y1) / 2), at((x0 + x1) / 2, y1) - at((x0 + x1) / 2, y0)
        wide = x1 - x0
        more = min(2.5, place.right() - x1)                        # it runs on a little under the next piece
        p.save()
        p.setTransform(QTransform((u - o).x() / wide, (u - o).y() / wide, v.x() / high, v.y() / high, o.x(), o.y()), True)
        p.drawPixmap(QRectF(0, -high / 2, wide + more, high), front,
                     QRectF((x0 - place.left()) * ratio, 0, (wide + more) * ratio, front.height()))
        p.restore()


def opening(p, intro, t):
    """The screen turns over like the page of a book; the program lies under it."""
    w, h = intro.width(), intro.height()
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    p.fillRect(intro.rect(), QColor(0, 0, 0, round(120 * (1 - ease_open(part(t, 0.1, 0.85))))))     # the program lies in its shade
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    if t >= 1:
        return
    upper, lower = page_lines(w, h, t)
    angles = [a for _x, _up, a in page_curve(t, CORNER_LEADS / 2)]
    p.setPen(Qt.PenStyle.NoPen)
    # the shadow it throws beside its furthest bend
    ends = max(q.x() for q in upper), max(q.x() for q in lower)
    middle, reach = (ends[0] + ends[1]) / 2, w * 0.16
    if middle > -reach:
        shade = QLinearGradient(middle, 0, middle + reach, 0)
        for i in range(6):
            shade.setColorAt(i / 5, QColor(0, 0, 0, round(150 * (1 - i / 5) ** 2 * min(1.0, (1 - t) * 4))))
        p.setBrush(shade)
        p.drawPolygon(QPolygonF([QPointF(ends[0] - 2, 0), QPointF(ends[0] + reach * 1.2, 0), QPointF(ends[1] + reach * 1.2, h), QPointF(ends[1] - 2, h)]))

    def facing(k):
        return upper[k + 1].x() + lower[k + 1].x() > upper[k].x() + lower[k].x()

    def pieces(first, last, bend):
        """Neighbouring strips that lie in one plane, or nearly, taken together."""
        while first < last:
            end = first + 1
            while end < last and abs(angles[end + 1] - angles[first + 1]) < bend:
                end += 1
            yield first, end
            first = end

    fold = next((k for k in range(STRIPS) if not facing(k)), STRIPS)       # from here on we see the back
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)       # smooth edges on every strip cost ten times the page itself
    for start, stop in ((0, fold), (fold, STRIPS)):
        for first, last in pieces(start, stop, 0.004):
            q = [upper[first], upper[last], lower[last], lower[first]]
            if max(k.x() for k in q) >= 0 and min(k.x() for k in q) <= w:
                over = QPointF(1.2 if start < fold else -1.2, 0)       # a hair wider, so no gap shows between two strips
                p.setBrush(page_color(angles[first + 1], start < fold))
                p.drawPolygon(QPolygonF([q[0], q[1] + over, q[2] + over, q[3]]))
        if start == 0 and intro.front is not None:
            steep = next((k for k in range(fold) if angles[k + 1] > 1.35), fold)       # seen edge-on, letters would only sparkle
            _logo_on_page(p, intro, upper, lower, pieces(0, steep, 0.05))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # the free edge catches the light
    p.setPen(QPen(tint('#fff3d6', 0.55 * min(1.0, t * 8)), max(1.0, h / 900)))
    p.drawLine(upper[-1], lower[-1])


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


class Clock(QTimer):
    """0 to 1 in `ms`. 15 ms and precise: 16 skips pictures at Windows' own 15.6 ms tick.
    With `step` (seconds) it stands still while the program is busy, instead of jumping ahead."""
    def __init__(self, parent, ms, moved, done=None, step=None):
        super().__init__(parent)
        self.setTimerType(Qt.TimerType.PreciseTimer)
        self.setInterval(15)
        self.ms, self.moved, self.done, self.step = ms, moved, done, step
        self.last, self.gone = 0.0, 0.0
        self.timeout.connect(self._tick)

    def start(self):
        self.last, self.gone = time.perf_counter(), 0.0
        super().start()

    def _tick(self):
        at = time.perf_counter()
        self.gone += at - self.last if self.step is None else min(self.step, at - self.last)
        self.last = at
        now = min(1.0, self.gone * 1000 / self.ms)
        if now >= 1.0:
            self.stop()
        self.moved(now)
        if now >= 1.0 and self.done is not None:
            self.done()


class Intro(QWidget):
    def __init__(self, name, logo_path, accent):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)      # the program shows beside the turning page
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
        self.front, self.front_at = None, QRectF()      # logo and name as they lie on the page that turns
        self._finished = False
        self.anim = Clock(self, STORY_MS, self._moved)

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
        """Opens onto the main window, which is already behind it, as soon as that has come to rest.
        The first 3D picture blocks the program for about a second; an opening that began before it was over unseen."""
        if self._finished:
            return
        self._finished = True
        self.end = Clock(self, OPEN_MS if self.motion else 280,
                         self._opening if self.motion else lambda v: self.setWindowOpacity(1 - v), self.close, STEP)
        began = time.perf_counter()
        seen = [began, began]                         # the last look, and since when the program is free
        self.calm = QTimer(self)
        self.calm.setTimerType(Qt.TimerType.PreciseTimer)
        self.calm.setInterval(15)

        def look():
            now = time.perf_counter()
            if now - seen[0] > 0.06:                  # it was busy just now
                seen[1] = now
            seen[0] = now
            if now - seen[1] >= CALM or now - began > LONGEST_CALM:
                self.calm.stop()
                self.lay_on_page()
                self.end.start()
        self.calm.timeout.connect(look)
        self.calm.start()

    def lay_on_page(self):
        """Logo and name as one picture without a background, for the page that turns away with them."""
        side = 330 * self.zoom
        self.front_at = QRectF(self.width() / 2 - side, self.height() / 2 - side * 0.6, side * 2, side * 1.2)
        ratio = self.devicePixelRatioF()
        self.front = QPixmap(round(side * 2 * ratio), round(side * 1.2 * ratio))
        self.front.setDevicePixelRatio(ratio)
        self.front.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.front)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(side, side * 0.6)
        p.scale(self.zoom, self.zoom)
        story(p, self, 1.0, QPointF(0, 0))
        p.end()

    def _opening(self, value):
        self.opened = float(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setClipRect(event.rect())
        self.draw(p)
        p.end()

    def draw(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.opened > 0:
            opening(p, self, self.opened)
            return
        p.fillRect(self.rect(), BACKGROUND)
        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.zoom, self.zoom)
        story(p, self, self.progress, QPointF(0, 0))
        p.restore()
