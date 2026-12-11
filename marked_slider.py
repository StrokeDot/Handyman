"""Play slider with marks where each action starts (SPEC-001 item 1): a small tick and a label
under the bar - 'Open', 1, 2, 3... for each page turn - so you can see where a turn begins."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSlider, QStyle, QStyleOptionSlider

LABEL_H = 14       # room under the bar for the labels


class MarkedSlider(QSlider):
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._marks = []
        self.setMinimumHeight(22 + LABEL_H)

    def set_marks(self, marks):
        """marks: [(frame, label)]; redraws only when they change."""
        marks = list(marks)
        if marks != self._marks:
            self._marks = marks
            self.setToolTip('Drag to move through the animation frame by frame.\n'
                            'Marks: where the cover opens and where each page turn (1, 2, 3...) starts.'
                            if marks else 'Drag to move through the animation frame by frame')
            self.update()

    def mark_x(self, frame):
        """x (pixels) of `frame` on the bar, the same place the handle's centre goes."""
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt,
                                             QStyle.SubControl.SC_SliderGroove, self)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt,
                                             QStyle.SubControl.SC_SliderHandle, self)
        span = max(1, groove.width() - handle.width())
        pos = QStyle.sliderPositionFromValue(self.minimum(), self.maximum(), int(frame), span)
        return groove.x() + handle.width() // 2 + pos

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._marks or self.maximum() <= self.minimum():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(self.palette().highlight().color())
        f = QFont(self.font())
        f.setPointSizeF(max(6.5, f.pointSizeF() * 0.8))
        p.setFont(f)
        base = self.height() - LABEL_H
        last_right = -10_000
        for frame, label in self._marks:
            if not self.minimum() <= frame <= self.maximum():
                continue
            x = self.mark_x(frame)
            p.setPen(QPen(col, 2))
            p.drawLine(x, base - 5, x, base + 1)
            w = p.fontMetrics().horizontalAdvance(label) + 4
            r = QRect(x - w // 2, base + 1, w, LABEL_H - 1)
            if r.left() > last_right:          # skip a label that would overlap the one before
                p.setPen(self.palette().text().color())
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
                last_right = r.right() + 2
        p.end()
