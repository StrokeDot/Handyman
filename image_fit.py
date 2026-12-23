"""Crop an image to the exact size a book slot needs. What is kept is the ORIGINAL file and its
crop, {'mode', 'zoom', 'off'}; the cropped copy is made from them whenever a size is asked for, so
another book size crops the original again. The original file is never changed."""
import hashlib
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QSlider,
                               QVBoxLayout, QWidget)

import paths

MODES = {
    'Crop to fill (drag to position)': 'fill',
    'Fit inside (edges filled with its colour)': 'fit',
}
CROP = {'mode': 'fill', 'zoom': 1.0, 'off': [0.0, 0.0]}      # fills the shape, centred
KEEP_CROPS, KEEP_HOURS = 400, 24                             # the cache's limit; crops are remade when needed


def load_image(path):
    """The picture as it is meant to be seen (a phone photo turned the right way up)."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()


def size_of(path, _seen={}):
    """(width, height) of a picture without reading all of it; None when it can't be read."""
    try:
        key = (str(path), os.stat(path).st_mtime_ns)
    except (OSError, TypeError):
        return None
    if key not in _seen:
        size = QImageReader(str(path)).size()
        if not size.isValid():
            size = QImage(str(path)).size()
        _seen[key] = None if size.isEmpty() else (size.width(), size.height())
    return _seen[key]


def average_colour(img):
    small = img.scaled(16, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    r = g = b = 0
    for y in range(16):
        for x in range(16):
            c = small.pixelColor(x, y)
            r, g, b = r + c.red(), g + c.green(), b + c.blue()
    return QColor(r // 256, g // 256, b // 256)


def image_rect(img_w, img_h, out_w, out_h, mode, zoom=1.0, off=(0.0, 0.0)):
    """Where the source image goes inside an out_w x out_h frame (QRectF in frame pixels).
    off: (-1..1, -1..1) moves a cropped image so other parts of it show."""
    if mode == 'stretch':
        return QRectF(0, 0, out_w, out_h)
    if mode == 'fit':
        s = min(out_w / img_w, out_h / img_h)
    else:
        s = max(out_w / img_w, out_h / img_h) * max(1.0, zoom)
    w, h = img_w * s, img_h * s
    spare_x, spare_y = max(0.0, w - out_w), max(0.0, h - out_h)
    x = (out_w - w) / 2 - off[0] * spare_x / 2 if mode == 'fill' else (out_w - w) / 2
    y = (out_h - h) / 2 - off[1] * spare_y / 2 if mode == 'fill' else (out_h - h) / 2
    return QRectF(x, y, w, h)


def render(img, size, mode, zoom=1.0, off=(0.0, 0.0)):
    out_w, out_h = size
    out = QImage(out_w, out_h, QImage.Format.Format_ARGB32)
    out.fill(average_colour(img) if mode == 'fit' else QColor(0, 0, 0, 0))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = image_rect(img.width(), img.height(), out_w, out_h, mode, zoom, off)
    if r.width() < img.width() / 2 or r.height() < img.height() / 2:      # a big photo: shrink it cleanly first
        img = img.scaled(max(1, round(r.width())), max(1, round(r.height())), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    p.drawImage(r, img)
    p.end()
    return out


def cropped(path, size, crop=None):
    """A copy of the picture cropped to exactly `size` pixels (kept in the cache); the picture itself
    when it already has that size, or can't be read."""
    crop = dict(CROP, **(crop or {}))
    size = (int(size[0]), int(size[1]))
    look = [crop['mode'], round(float(crop['zoom']), 4), [round(float(v), 4) for v in crop['off']]]
    if size_of(path) == size and look[0] != 'fit' and look[1] == 1.0:
        return str(path)
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return str(path)
    tag = hashlib.sha1(json.dumps([str(path), stamp, size, look]).encode()).hexdigest()[:20]
    folder = paths.cache_dir('crops')
    out = folder / f'crop_{tag}.png'
    if not out.exists():
        img = load_image(path)
        if img.isNull():
            return str(path)
        tmp = out.with_suffix('.part')
        # light PNG compression: 6x faster to write, files ~10% bigger
        if not render(img, size, look[0], look[1], look[2]).save(str(tmp), 'PNG', 70):
            return str(path)
        os.replace(tmp, out)
        _trim(folder)
    return str(out)


def _trim(folder):
    files = sorted(folder.glob('crop_*.png'), key=lambda p: p.stat().st_mtime)
    for p in files[:-KEEP_CROPS]:
        if time.time() - p.stat().st_mtime > KEEP_HOURS * 3600:
            p.unlink(missing_ok=True)


class _Canvas(QWidget):
    moved = Signal()

    def __init__(self, img, size):
        super().__init__()
        self.img, self.size_px = img, size
        self.mode, self.zoom, self.off = 'fill', 1.0, [0.0, 0.0]
        self._drag = None
        self.setMinimumSize(420, 420)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def frame_rect(self):
        out_w, out_h = self.size_px
        s = min((self.width() - 40) / out_w, (self.height() - 40) / out_h)
        w, h = out_w * s, out_h * s
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h), s

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#1b1b20'))
        frame, s = self.frame_rect()
        r = image_rect(self.img.width(), self.img.height(), *self.size_px, self.mode, self.zoom, tuple(self.off))
        if self.mode == 'fit':
            p.fillRect(frame, average_colour(self.img))
        target = QRectF(frame.x() + r.x() * s, frame.y() + r.y() * s, r.width() * s, r.height() * s)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(0.35)                 # the parts that will be cut off, dimmed
        p.drawImage(target, self.img)
        p.setOpacity(1.0)
        p.setClipRect(frame)
        p.drawImage(target, self.img)
        p.setClipping(False)
        p.setPen(QPen(QColor('#e8c58a'), 2))
        p.drawRect(frame)
        p.setPen(QColor('#cfcfd6'))
        p.drawText(QRectF(0, frame.bottom() + 4, self.width(), 18), Qt.AlignmentFlag.AlignCenter,
                   f'{self.size_px[0]} × {self.size_px[1]} px')

    def mousePressEvent(self, e):
        if self.mode == 'fill':
            self._drag = (QPointF(e.position()), list(self.off))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if not self._drag:
            return
        start, off0 = self._drag
        frame, s = self.frame_rect()
        r = image_rect(self.img.width(), self.img.height(), *self.size_px, 'fill', self.zoom, (0, 0))
        spare_x = max(1e-6, (r.width() - self.size_px[0]) * s / 2)
        spare_y = max(1e-6, (r.height() - self.size_px[1]) * s / 2)
        d = e.position() - start
        self.off = [max(-1.0, min(1.0, off0[0] - d.x() / spare_x)),
                    max(-1.0, min(1.0, off0[1] - d.y() / spare_y))]
        self.update()

    def mouseReleaseEvent(self, _):
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self, e):
        if self.mode == 'fill':
            self.zoom = max(1.0, min(4.0, self.zoom * (1.1 if e.angleDelta().y() > 0 else 1 / 1.1)))
            self.moved.emit()
            self.update()


class ImageFitDialog(QDialog):
    """Shows the image inside a frame of the shape needed; after OK, `crop` says which part shows."""

    def __init__(self, path, size, caption='', parent=None, crop=None):
        super().__init__(parent)
        self.setWindowTitle(f'Move or zoom - {caption}' if caption else 'Move or zoom')
        self.path, self.size_px = str(path), (int(size[0]), int(size[1]))
        self.img = load_image(self.path)
        self.crop = dict(CROP, **{k: v for k, v in (crop or {}).items() if k in CROP})
        if self.crop['mode'] not in MODES.values():
            self.crop['mode'] = 'fill'
        lay = QVBoxLayout(self)
        info = QLabel(f'<b>{Path(path).name}</b>. The gold frame is what shows on the book.')
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel('How'))
        self.mode = QComboBox()
        self.mode.addItems(list(MODES))
        row.addWidget(self.mode, 1)
        row.addWidget(QLabel('Zoom'))
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(100, 400)
        self.zoom.setValue(100)
        row.addWidget(self.zoom, 1)
        lay.addLayout(row)
        self.canvas = _Canvas(self.img, self.size_px)
        self.canvas.zoom, self.canvas.off = float(self.crop['zoom']), list(self.crop['off'])
        self.zoom.setValue(round(self.canvas.zoom * 100))
        self.mode.setCurrentText(next(k for k, v in MODES.items() if v == self.crop['mode']))
        self.canvas.mode = self.crop['mode']
        self.zoom.setEnabled(self.canvas.mode == 'fill')
        self.mode.currentTextChanged.connect(self._mode_changed)
        self.zoom.valueChanged.connect(self._zoom_changed)
        self.canvas.moved.connect(lambda: self.zoom.setValue(round(self.canvas.zoom * 100)))
        lay.addWidget(self.canvas, 1)
        tip = QLabel('Drag the picture to choose which part shows; the mouse wheel zooms. '
                     'Your original file is not changed.')
        tip.setObjectName('hint')
        tip.setWordWrap(True)
        lay.addWidget(tip)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Use this')
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.resize(640, 720)

    def _mode_changed(self, text):
        self.canvas.mode = MODES[text]
        self.zoom.setEnabled(self.canvas.mode == 'fill')
        self.canvas.update()

    def _zoom_changed(self, v):
        self.canvas.zoom = v / 100
        self.canvas.update()

    def _accept(self):
        c = self.canvas
        self.crop = {'mode': c.mode, 'zoom': round(c.zoom, 4), 'off': [round(v, 4) for v in c.off]}
        self.accept()
