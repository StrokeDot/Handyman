"""Journal design: swap every image of a journal-engine book (covers, spine, paper).

Each picture is cropped, from its original, to the shape of its place on the book (image_fit), and
cropped again when the book's size changes. Ready-made sizes: resources/book_types.json.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

import paths
import templates
from image_fit import CROP, ImageFitDialog, cropped, load_image, render as fit_render, size_of

# field, caption, file name in the bundled template, what to know when making it
SLOTS = [
    ('front_exterior_image', 'Front cover · outside', 'front_ext.png',
     'What you see on the closed book. Left edge = spine side.'),
    ('back_exterior_image', 'Back cover · outside', 'back_ext.png',
     'Seen when the book is turned over. Right edge = spine side.'),
    ('front_interior_image', 'Front cover · inside', 'front_in.png',
     'Left side of the first spread. Right edge = spine side.'),
    ('back_interior_image', 'Back cover · inside', 'back_in.png',
     'Under the last page. Left edge = spine side.'),
    ('spine_exterior_image', 'Spine', 'spine.png',
     'Your picture is cropped to the narrow spine. Top of image = top of book.'),
    ('leather_image', 'Leather (cover edges, inside of spine)', 'leather.png',
     'A plain leather texture.'),
    ('joint_image', 'Hinge strip', 'joint.png',
     'The thin strip between the open cover and the first page.'),
    ('paper_odd_image', 'Paper · right-hand pages', 'paper_odd.png',
     'Blank paper under page 1, 3, 5… Square corners on the LEFT (spine) edge.'),
    ('paper_even_image', 'Paper · left-hand pages', 'paper_even.png',
     'Blank paper under page 2, 4, 6… Square corners on the RIGHT (spine) edge.'),
]
THUMB = 56

OWN_SIZES = 'My own sizes'


def book_types():
    """The ready-made book types, with their real sizes."""
    path = paths.resource_dir() / 'resources' / 'book_types.json'
    return json.loads(path.read_text(encoding='utf-8'))['types']


COVER_EXTRA = 0.17          # a cover is this much taller than its page (page width = 1), see journal_geom
COVER_W = 1.08
PAGE_FIELDS = ('page', 'paper_odd_image', 'paper_even_image', 'paper_image', 'joint_image')


COVER_FIELDS = ('front_exterior_image', 'back_exterior_image', 'front_interior_image', 'back_interior_image')
PAGE_X = 0.03               # the pages start this far from the spine edge of a board (journal_geom.XB)


def _shape(v):
    """(page aspect, board width, board height) in page widths; a bare aspect = the default cover."""
    if isinstance(v, (int, float)):
        return float(v), COVER_W, float(v) + COVER_EXTRA
    return tuple(float(x) for x in v)


def sizes_for(sizes, old, new):
    """Pixel sizes for every image of a journal whose shape changes from old to new (each a page
    aspect, or (aspect, board width, board height) in page widths). Page-high images follow the
    page; covers follow the board's width and height; spine and leather follow its height."""
    (oa, ow, oh), (na, nw, nh) = _shape(old), _shape(new)
    out = {}
    for field, (w, h) in (sizes or {}).items():
        if field in PAGE_FIELDS:
            w2, h2 = w, h * na / oa
        elif field in COVER_FIELDS:
            w2, h2 = w * nw / ow, h * nh / oh
        else:
            w2, h2 = w, h * nh / oh
        out[field] = [max(8, int(round(w2))), max(8, int(round(h2)))]
    return out


def journal_cover(book):
    """(board width, board height) in page widths for a book (its own cover or the default)."""
    import journal_geom as G
    c = G.cover_of(book)
    a = float(book.get('page_aspect', 1.4318))
    return c if c else (COVER_W, a + COVER_EXTRA)


class ShapePreview(QWidget):
    """The closed book and the open spread drawn to scale with the new shape; the dashed gold
    outline is the shape the book has now."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(250)
        self.old = self.new = _shape(1.4318)
        self.images = {}            # field -> QImage
        self.crops = {}             # field -> its crop; without one the picture has the shape already
        self._cache = {}

    def set_state(self, images, old, new, crops):
        self.images, self.old, self.new, self.crops = images, _shape(old), _shape(new), crops
        self.update()

    def _fitted(self, field, w, h):
        img = self.images.get(field)
        if img is None or img.isNull() or w < 2 or h < 2:
            return None
        crop = self.crops.get(field) or {'mode': 'stretch'}
        key = (field, img.cacheKey(), int(w), int(h), str(crop))
        if key not in self._cache:
            if len(self._cache) > 30:
                self._cache.clear()
            self._cache[key] = fit_render(img, (int(w), int(h)), crop['mode'], crop.get('zoom', 1.0),
                                          crop.get('off', (0.0, 0.0)))
        return self._cache[key]

    def _draw(self, p, field, rect, fallback):
        img = self._fitted(field, rect.width(), rect.height())
        if img is not None:
            p.drawImage(rect, img)
        else:
            p.fillRect(rect, QColor(fallback))

    def _draw_strap(self, p, cover, s):
        """The journal's strap and its keeper on the closed book, where the 3D book has them."""
        import journal_geom as G
        img = self.images['strap']
        w, reach = G.STRAP_W * s, G.STRAP_REACH * cover.width()
        x0, y = cover.right() - reach, cover.center().y() - G.STRAP_UP * cover.height()
        path = QPainterPath(QPointF(x0 + G.STRAP_CUT * w, y - w / 2))
        for q in (QPointF(cover.right() + 2, y - w / 2), QPointF(cover.right() + 2, y + w / 2), QPointF(x0, y + w / 2)):
            path.lineTo(q)
        path.closeSubpath()
        p.fillPath(path.translated(1.5, 2.5), QColor(0, 0, 0, 110))
        p.save()
        p.setClipPath(path)
        p.drawImage(QRectF(x0, y - w / 2, reach + 2, w), img)
        p.restore()
        kw, kh = G.KEEPER_W * s, w * 1.35
        keeper = QRectF(cover.x() + G.KEEPER_AT * cover.width() - kw / 2, y - kh / 2, kw, kh)
        p.fillRect(keeper.translated(1.5, 2), QColor(0, 0, 0, 120))
        p.drawImage(keeper, img, QRectF(0, 0, img.height() * kw / kh, img.height()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor('#1b1b20'))
        (na, nw, nh), (oa, ow, oh) = self.new, self.old
        cw, gap, mid = max(nw, ow), 0.25, 0.06
        total_w = cw + gap + 2 * cw + mid
        total_h = max(nh, oh)
        s = min((self.width() - 30) / total_w, (self.height() - 40) / total_h)
        x0 = (self.width() - total_w * s) / 2
        cy = (self.height() - 30) / 2 + 4                 # books centred on one line, like on the table

        def board(x, w, h, spine_right=False):
            left = x + (cw - w) if spine_right else x     # boards grow away from the spine
            return QRectF(x0 + left * s, cy - h * s / 2, w * s, h * s)

        def page_on(rect, aspect, spine_right=False):
            ph = aspect * s
            x = rect.right() - PAGE_X * s - s if spine_right else rect.x() + PAGE_X * s
            return QRectF(x, rect.center().y() - ph / 2, s, ph)
        closed = board(0, nw, nh)                         # closed book (spine on its left)
        self._draw(p, 'front_exterior_image', closed, '#5a3018')
        if self.images.get('strap') is not None:
            self._draw_strap(p, closed, s)
        xl, xr = cw + gap, cw + gap + cw + mid            # open book: spine in the middle
        left, right = board(xl, nw, nh, True), board(xr, nw, nh)
        self._draw(p, 'front_interior_image', left, '#5a3018')
        self._draw(p, 'back_interior_image', right, '#5a3018')
        self._draw(p, 'paper_odd_image', page_on(right, na), '#e8cf9f')
        p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.PenStyle.DotLine))
        p.drawRect(page_on(closed, na))                   # where the pages sit under the cover
        p.setPen(QPen(QColor('#f0b94a'), 1.5, Qt.PenStyle.DashLine))
        for r in (board(0, ow, oh), board(xl, ow, oh, True), board(xr, ow, oh)):
            p.drawRect(r)
        p.setPen(QColor('#cfcfd6'))
        p.drawText(QRectF(0, self.height() - 22, self.width(), 18), Qt.AlignmentFlag.AlignCenter,
                   'Dashed gold line = the book now  ·  dotted line = where the pages sit')


def required_size(book, field):
    sizes = book.get('image_sizes') or {}
    s = sizes.get(field)
    return (int(s[0]), int(s[1])) if s else None


def bundled_original(field):
    name = next((f for fl, _, f, _ in SLOTS if fl == field), None)
    p = paths.resource_dir() / 'resources' / 'books' / 'leather-journal' / name if name else None
    return p if p and p.exists() else None


def show_in_folder(path):
    """Windows' file window on the file's folder, with the file selected."""
    path = str(Path(path).resolve())
    if os.name == 'nt':
        subprocess.Popen(f'explorer /select,"{path}"')      # (a Windows file name cannot hold a quote)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))


class JournalDialog(QDialog):
    def __init__(self, book, parent=None, preview=None):
        super().__init__(parent)
        self.orig_book = dict(book)
        self.preview_content = preview          # (page images, app values) for the 3D comparison
        self.setWindowTitle('Change book design')
        self.setMinimumWidth(900)
        self.book = dict(book)
        self.new_images = {}            # field -> the finished picture for a place that changed
        # field -> {'file': the original picture, 'mode', 'zoom', 'off'}
        self.crops = {f: dict({**CROP, **c}, file=str(Path(book.get('folder') or '') / Path(c['file']).name))
                      for f, c in (book.get('image_crops') or {}).items() if c.get('file')}
        self.sources = dict(book.get('image_sources') or {})     # field -> the file it was chosen from
        self._thumbs, self._names = {}, {}
        lay = QVBoxLayout(self)

        self.orig_aspect = float(book.get('page_aspect', 1.4318))
        self.orig_cover = journal_cover(book)
        self.orig_sizes = dict(book.get('image_sizes') or {})
        self._sizes = {}

        body = QWidget()
        lay_outer = lay
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        lay_outer.addWidget(scroll, 1)

        g = QGroupBox('Book')
        f = QFormLayout(g)
        self.name = QLineEdit(book['name'])
        f.addRow('Template name', self.name)
        self.types = book_types()
        self.type = QComboBox()
        self.type.addItems([t['name'] for t in self.types] + [OWN_SIZES])
        self.type.setToolTip('Sets the page, the cover, the thickness and the strap to a real book of that type.\n'
                             'You can change every size below afterwards.')
        self.type.activated.connect(self._type_chosen)
        f.addRow('Book type', self.type)
        self.kind = QComboBox()
        self.kind.addItem('Book', 'book')
        self.kind.addItem('Journal (a diary)', 'journal')
        self.kind.setCurrentIndex(max(0, self.kind.findData(book.get('kind') or 'book')))
        self.kind.setToolTip('A book is plain. A journal is a diary with a leather strap round it.')
        f.addRow('Book kind', self.kind)
        self.kind_note = QLabel()
        self.kind_note.setObjectName('hint')
        self.kind_note.setWordWrap(True)
        f.addRow('', self.kind_note)
        self.kind.currentIndexChanged.connect(lambda *_: self._size_changed())
        self.page_label = QLabel()
        if required_size(book, 'page'):
            f.addRow('Page images you add', self.page_label)
        lay.addWidget(g)

        g = QGroupBox('Size and shape')
        row = QHBoxLayout(g)
        form = QFormLayout()
        cm = book.get('page_size_cm') or [15.0, round(15.0 * self.orig_aspect, 2)]
        self.page_w, self.page_h = QDoubleSpinBox(), QDoubleSpinBox()
        self.cover_w, self.cover_h = QDoubleSpinBox(), QDoubleSpinBox()
        cover = [self.orig_cover[0] * cm[0], self.orig_cover[1] * cm[0]]
        for spin, val in ((self.page_w, cm[0]), (self.page_h, cm[1]), (self.cover_w, cover[0]),
                          (self.cover_h, cover[1])):
            spin.setRange(3.0, 80.0)
            spin.setDecimals(2)
            spin.setSingleStep(0.5)
            spin.setSuffix(' cm')
            spin.setValue(round(float(val), 2))
            spin.valueChanged.connect(self._size_changed)
        form.addRow('Page width', self.page_w)
        form.addRow('Page height', self.page_h)
        self.follow = QCheckBox('Cover follows the pages')
        self.follow.setToolTip('On: the cover is always a little bigger than the pages.\n'
                               'Off: set the cover size yourself (it can never be smaller than the pages).')
        self.follow.setChecked(not book.get('cover_size_cm'))
        self.follow.toggled.connect(self._size_changed)
        form.addRow('', self.follow)
        form.addRow('Cover width', self.cover_w)
        form.addRow('Cover height', self.cover_h)
        self.shape_note = QLabel()
        self.shape_note.setWordWrap(True)
        self.shape_note.setObjectName('hint')
        form.addRow(self.shape_note)
        self.compare_btn = QPushButton('Compare in the video view…')
        self.compare_btn.setObjectName('accent')
        self.compare_btn.setToolTip('See the book now and the new size side by side, animated, '
                                    'exactly as the video shows them')
        self.compare_btn.clicked.connect(self._compare)
        self.compare_btn.setEnabled(preview is not None)
        form.addRow(self.compare_btn)
        row.addLayout(form, 2)
        self.preview = ShapePreview()
        row.addWidget(self.preview, 3)
        lay.addWidget(g)

        g = QGroupBox('Thickness and edges')
        f = QFormLayout(g)
        self.board_mm = QDoubleSpinBox()
        self.board_mm.setRange(0.2, 10.0)
        self.board_mm.setSingleStep(0.2)
        self.board_mm.setDecimals(1)
        self.board_mm.setSuffix(' mm')
        self.board_mm.setValue(float(book.get('board_mm') or 4.2))
        self.board_mm.setToolTip('How thick each cover board is (the Leather Journal: 4.2 mm)')
        f.addRow('Cover thickness', self.board_mm)
        self.paper_mm = QDoubleSpinBox()
        self.paper_mm.setRange(0.15, 1.0)
        self.paper_mm.setSingleStep(0.05)
        self.paper_mm.setDecimals(2)
        self.paper_mm.setSuffix(' mm')
        self.paper_mm.setValue(float(book.get('paper_mm') or 0.45))
        self.paper_mm.setToolTip('How thick one sheet of paper is (the Leather Journal: 0.45 mm). '
                                 'Thicker paper makes a thicker book with the same number of pages.')
        f.addRow('Paper thickness (one sheet)', self.paper_mm)
        self.block_mm = QDoubleSpinBox()
        self.block_mm.setRange(0.0, 80.0)
        self.block_mm.setSingleStep(1.0)
        self.block_mm.setDecimals(1)
        self.block_mm.setSuffix(' mm')
        self.block_mm.setSpecialValueText('Only the pages that turn')
        self.block_mm.setValue(float(book.get('block_mm') or 0.0))
        self.block_mm.setToolTip('How thick all the paper of the closed book is, without the cover (a big Bible: 38 mm).\n'
                                 'The pages that turn lie on a still pile of paper that fills the rest.')
        f.addRow('All the paper together', self.block_mm)
        self.soft = QCheckBox('Soft paper cover, cut as big as the pages')
        self.soft.setChecked(bool(book.get('soft_cover')))
        f.addRow('', self.soft)
        note = QLabel('The number of pages ("Pages in the book" in the main window) also changes how thick '
                      'the book is: pages x paper thickness. A very thick book is limited so that the turning '
                      'pages never touch.')
        note.setObjectName('hint')
        note.setWordWrap(True)
        f.addRow(note)
        self.edge_mode = QComboBox()
        self.edge_mode.addItem('Match the cover picture', 'match')
        self.edge_mode.addItem('Use the leather image as it is', 'leather')
        self.edge_mode.setToolTip('The colour of the cover boards\' edges (the thickness of the cover) and of '
                                  'the inside of the spine. "Match" takes the colour from the edge of your cover '
                                  'picture, so a blue cover gets blue edges.')
        i = self.edge_mode.findData(book.get('edge_mode') or 'match')
        self.edge_mode.setCurrentIndex(max(0, i))
        f.addRow('Cover edges', self.edge_mode)
        lay.addWidget(g)
        self.board_mm.valueChanged.connect(self._size_changed)
        self.paper_mm.valueChanged.connect(self._size_changed)
        self.block_mm.valueChanged.connect(self._size_changed)
        self.soft.toggled.connect(self._soft_changed)
        self._start = [s.value() for s in (self.page_w, self.page_h, self.cover_w, self.cover_h)]

        g = QGroupBox('Images (cropped to the book for you; your own files are not changed)')
        grid = QGridLayout(g)
        for r, (field, caption, _, hint) in enumerate(SLOTS):
            thumb = QLabel()
            thumb.setFixedSize(THUMB, THUMB)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._thumbs[field] = thumb
            need = required_size(book, field)
            title = QLabel(f'<b>{caption}</b><br><span style="color:gray">{hint}</span>')
            title.setWordWrap(True)
            title.setMinimumHeight(THUMB)
            size = QLabel(f'{need[0]} × {need[1]} px' if need else 'any size')
            self._sizes[field] = size
            name = QLabel()
            self._names[field] = name
            choose = QPushButton('Choose…')
            choose.clicked.connect(lambda _=False, fl=field, cp=caption: self._choose(fl, cp))
            adjust = QPushButton('Move or zoom…')
            adjust.setToolTip('Choose which part of the picture shows')
            adjust.clicked.connect(lambda _=False, fl=field, cp=caption: self._adjust(fl, cp))
            adjust.setEnabled(bool(need))
            restore = QPushButton('Original')
            restore.setToolTip('Put back the image the Leather Journal shipped with')
            restore.clicked.connect(lambda _=False, fl=field: self._restore(fl))
            restore.setEnabled(bundled_original(field) is not None)
            source = QPushButton('Source')
            source.setToolTip('Show the file this picture was chosen from, in its folder')
            source.clicked.connect(lambda _=False, fl=field, cp=caption: self._show_source(fl, cp))
            grid.addWidget(source, r, 7)
            grid.addWidget(thumb, r, 0)
            grid.addWidget(title, r, 1)
            grid.addWidget(size, r, 2)
            grid.addWidget(name, r, 3)
            grid.addWidget(choose, r, 4)
            grid.addWidget(adjust, r, 5)
            grid.addWidget(restore, r, 6)
            self._show(field)
        grid.setColumnStretch(1, 1)
        lay.addWidget(g)

        row = QHBoxLayout()
        guide = QPushButton('Save size guides…')
        guide.setToolTip('Save the current images, named with their required size, to paint over')
        guide.clicked.connect(self._save_guides)
        row.addWidget(guide)
        row.addStretch(1)
        lay.addLayout(row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay_outer.addWidget(buttons)
        self.resize(1000, 860)
        self._size_changed()

    # ------------------------------------------------------------------ helpers
    def current_path(self, field):
        if field in self.new_images:
            return Path(self.new_images[field])
        p = templates._texture_path(self.book, self.book.get(field))
        return Path(p) if p else None

    def _entry(self, field):
        """The original picture of a place and how it is cropped."""
        crop = self.crops.get(field)
        if crop and Path(crop['file']).exists():
            return crop
        # From before crops were kept. Covers are cropped, from the file they were chosen from when it is
        # still there. The app's own paper, leather and spine are plain surfaces: they take any shape.
        own = self.current_path(field)
        if field not in COVER_FIELDS:
            return dict(CROP, mode='stretch', file=str(own)) if own else None
        src = self.sources.get(field)
        src = src if src and size_of(src) else own
        return dict(CROP, file=str(src)) if src else None

    def _need(self, field, mode='fill'):
        """The pixel size of a place. A spine picture of the owner's gets the spine's true shape; the
        app's own (mode 'stretch') is drawn wide and wrapped round it."""
        need = required_size(self.book, field)
        if need and field == 'spine_exterior_image' and mode != 'stretch':
            import journal_geom as G
            wide = G.spine_width(self._sized_book(), self.book.get('page_count') or 10)
            return max(8, round(need[1] * wide / self.new_shape()[2])), need[1]
        return need

    def _outdated(self, field):
        """The crop a place needs now, or None while its picture still has the right shape."""
        if field not in self.crops and not self.shape_changed():
            return None
        entry, own = self._entry(field), self.current_path(field)
        if not entry or not own:
            return None
        need = self._need(field, entry['mode'])
        return entry if need and size_of(own) not in (None, tuple(need)) else None

    def _finish(self, field, entry):
        self.crops[field] = entry
        need = self._need(field, entry['mode'])
        self.new_images[field] = cropped(entry['file'], need, entry) if need else entry['file']

    # ------------------------------------------------------------------ size and shape
    def new_aspect(self):
        return round(self.page_h.value() / max(0.1, self.page_w.value()), 4)

    def new_shape(self):
        """(page aspect, board width, board height) in page widths, as now set."""
        pw = max(0.1, self.page_w.value())
        return self.new_aspect(), self.cover_w.value() / pw, self.cover_h.value() / pw

    def orig_shape(self):
        return (self.orig_aspect,) + tuple(self.orig_cover)

    def shape_changed(self):
        return any(abs(a - b) > 3e-3 for a, b in zip(self.new_shape(), self.orig_shape()))

    def _fix_cover(self):
        """Cover follows the pages, or at least covers them (the smallest board allowed)."""
        import journal_geom as G
        pw, aspect = self.page_w.value(), self.new_aspect()
        if self.follow.isChecked():
            w, h = pw * COVER_W, pw * (aspect + COVER_EXTRA)
        else:
            lo = G.min_cover(aspect, self.soft.isChecked())
            w, h = max(self.cover_w.value(), pw * lo[0]), max(self.cover_h.value(), pw * lo[1])
        for spin, v in ((self.cover_w, w), (self.cover_h, h)):
            spin.blockSignals(True)
            spin.setValue(round(v, 2))
            spin.setEnabled(not self.follow.isChecked())
            spin.blockSignals(False)

    def _soft_changed(self, on):
        """A paper cover starts exactly as big as the pages; a hard one a little bigger."""
        self.follow.blockSignals(True)
        self.follow.setChecked(not on)
        self.follow.blockSignals(False)
        for spin, v in ((self.cover_w, self.page_w.value()), (self.cover_h, self.page_h.value())):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)
        self._size_changed()

    def _cover_follows(self, page, cover):
        w, h = page[0] * COVER_W, page[1] + page[0] * COVER_EXTRA
        return abs(cover[0] - w) < 0.02 and abs(cover[1] - h) < 0.02

    def _match_type(self):
        now = (self.page_w.value(), self.page_h.value(), self.cover_w.value(), self.cover_h.value(),
               self.board_mm.value(), self.paper_mm.value(), self.block_mm.value(), float(self.soft.isChecked()))
        i = next((i for i, t in enumerate(self.types) if t['kind'] == self.kind.currentData() and all(
            abs(a - b) < 0.02 for a, b in zip(now, (*t['page_size_cm'], *t['cover_size_cm'], t['board_mm'], t['paper_mm'],
                                                    t.get('block_mm', 0.0), float(t.get('soft_cover', False)))))),
                 len(self.types))
        self.type.setCurrentIndex(i)

    def _type_chosen(self, i):
        if i >= len(self.types):
            self._size_changed()
            return
        t = self.types[i]
        values = [(self.page_w, t['page_size_cm'][0]), (self.page_h, t['page_size_cm'][1]),
                  (self.cover_w, t['cover_size_cm'][0]), (self.cover_h, t['cover_size_cm'][1]),
                  (self.board_mm, t['board_mm']), (self.paper_mm, t['paper_mm']),
                  (self.block_mm, t.get('block_mm', 0.0))]
        widgets = [w for w, _ in values] + [self.follow, self.kind, self.soft]
        for w in widgets:
            w.blockSignals(True)
        for w, v in values:
            w.setValue(v)
        self.follow.setChecked(self._cover_follows(t['page_size_cm'], t['cover_size_cm']))
        self.kind.setCurrentIndex(self.kind.findData(t['kind']))
        self.soft.setChecked(bool(t.get('soft_cover')))
        for w in widgets:
            w.blockSignals(False)
        self._size_changed()
        self._type_covers(t['id'])

    def _type_covers(self, type_id):
        """The diary comes in the covers made for its shape, when they are on this PC, and goes back to the
        app's own for another type. A picture chosen for a place stays as it is."""
        import own_hands
        own = own_hands.folder() / 'diary'
        for field in ('front_exterior_image', 'back_exterior_image', 'spine_exterior_image'):
            chosen = self.sources.get(field)
            ours = bool(chosen) and Path(chosen).parent == own
            if chosen and not ours:
                continue
            if type_id == 'diary' and (own / f'{field}.png').exists():
                self._finish(field, dict(CROP, mode='fill', file=str(own / f'{field}.png')))
                self.sources[field] = str(own / f'{field}.png')
                self._show(field)
            elif type_id != 'diary' and ours:
                self._restore(field)

    def _resized(self):
        """Any size in cm changed, also when the shape stayed the same."""
        return self.shape_changed() or any(abs(s.value() - v) > 4e-3 for s, v in zip(
            (self.page_w, self.page_h, self.cover_w, self.cover_h), self._start))

    def _size_changed(self, *_):
        self._fix_cover()
        self._match_type()
        aspect = self.new_aspect()
        self.book['page_aspect'] = aspect
        self.book['page_size_cm'] = [round(self.page_w.value(), 2), round(self.page_h.value(), 2)]
        self.book['cover_size_cm'] = (None if self.follow.isChecked() else
                                      [round(self.cover_w.value(), 2), round(self.cover_h.value(), 2)])
        if not self._resized():               # unchanged (or only rounded): keep everything exactly as it was
            for key in ('page_size_cm', 'cover_size_cm'):
                self.book[key] = self.orig_book.get(key)
        if not self.shape_changed():
            self.book['page_aspect'] = self.orig_aspect
            if self.orig_sizes:
                self.book['image_sizes'] = dict(self.orig_sizes)
        elif self.orig_sizes:
            self.book['image_sizes'] = sizes_for(self.orig_sizes, self.orig_shape(), self.new_shape())
        for field, label in self._sizes.items():
            need = self._need(field, (self._entry(field) or CROP)['mode'])
            label.setText(f'{need[0]} × {need[1]} px' if need else 'any size')
        page = required_size(self.book, 'page')
        if page:
            self.page_label.setText(f'<b>{page[0]} × {page[1]} px</b> (full page; transparent areas show the paper)')
        if self.shape_changed():
            self.shape_note.setText('The preview shows the new shape. Your pictures are cropped to it, never '
                                    'stretched. To choose which part shows, press "Move or zoom" below.')
        else:
            self.shape_note.setText('Change the width or height to make the book taller, shorter, wider or '
                                    'narrower. The preview shows the result before anything is saved.')
        journal = self.kind.currentData() == 'journal'
        self.kind_note.setText('With a leather strap, made from your cover. It is undone before the book opens.'
                               if journal else 'A plain book, without a strap.')
        crops = {field: self._outdated(field) for field, *_ in SLOTS}
        images = {field: self._qimage(crops[field]['file'] if crops[field] else self.current_path(field))
                  for field, *_ in SLOTS}
        images['strap'] = self._strap_picture() if journal else None
        self.preview.set_state(images, self.orig_shape(), self.new_shape(), crops)

    def _strap_picture(self):
        """The strap's leather as it will be cut from the covers now chosen."""
        b = dict(self.book, kind='journal')
        for field in ('front_exterior_image', 'back_exterior_image'):
            b[field] = str(self.current_path(field) or '')
        cache = self.__dict__.setdefault('_straps', {})
        key = (b['front_exterior_image'], b['back_exterior_image'], str(b.get('cover_size_cm')), str(b.get('page_size_cm')))
        if key not in cache:
            cache[key] = templates._strap_image(b)
        return self._qimage(cache[key])

    def _qimage(self, path):
        """A small copy of the image for the 2D preview (full-size images made it lag)."""
        if not path or not Path(path).exists():
            return None
        cache = self.__dict__.setdefault('_qimages', {})
        key = (str(path), Path(path).stat().st_mtime_ns)
        if key not in cache:
            img = load_image(path)
            if not img.isNull() and max(img.width(), img.height()) > 420:
                img = img.scaled(420, 420, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            cache[key] = img
        return cache[key]

    def _compare(self):
        """Open the side-by-side 3D comparison of the book now and with the new size."""
        from PySide6.QtWidgets import QApplication
        from compare_view import CompareDialog
        images, values = self.preview_content
        new_book = self.result_book()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for field, *_ in SLOTS:
                entry = self._outdated(field)
                if entry:
                    new_book[field] = cropped(entry['file'], self._need(field, entry['mode']), entry)
                elif self.current_path(field):
                    new_book[field] = str(self.current_path(field))
            page = required_size(new_book, 'page')
            new_images = [cropped(p, page) if p and page else p for p in images]
        finally:
            QApplication.restoreOverrideCursor()
        CompareDialog(self.orig_book, new_book, images, values, self, new_images).exec()

    def _save(self):
        """Crop every picture whose place has another shape now, from its original, then accept."""
        for field in [fl for fl in self.book.get('image_sizes') or {} if fl != 'page']:
            entry = self._outdated(field)
            if entry:
                self._finish(field, entry)
        self.accept()

    def _show(self, field):
        p = self.current_path(field)
        pix = QPixmap(str(p)) if p and p.exists() else QPixmap()
        thumb = self._thumbs[field]
        if pix.isNull():
            thumb.setPixmap(QPixmap())
            thumb.setText('—')
        else:
            thumb.setPixmap(pix.scaled(THUMB, THUMB, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        mark = '  (new)' if field in self.new_images else ''
        src = self.sources.get(field)
        self._names[field].setText((Path(src).name if src else p.name if p else '(none)') + mark)
        self._names[field].setToolTip(f'Chosen from {src}' if src else '')
        if hasattr(self, 'preview'):
            self._size_changed()

    def _choose(self, field, caption):
        path, _ = QFileDialog.getOpenFileName(self, caption, self._start_folder(field),
                                              'Images (*.png *.jpg *.jpeg *.webp)')
        if not path:
            return
        path = str(Path(path))
        if size_of(path) is None:
            QMessageBox.warning(self, caption, f'{Path(path).name} could not be opened as a picture.')
            return
        # a spine painted over the size guide is drawn wide, like the app's own
        guide = field == 'spine_exterior_image' and size_of(path) == required_size(self.book, field)
        self._finish(field, dict(CROP, mode='stretch' if guide else 'fill', file=path))
        self.sources[field] = path
        self._show(field)

    def _adjust(self, field, caption):
        """Choose which part of the picture shows."""
        entry = self._entry(field)
        if not entry:
            return
        dlg = ImageFitDialog(entry['file'], self._need(field), caption, self, crop=entry)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._finish(field, dict(dlg.crop, file=entry['file']))
            self._show(field)

    def _restore(self, field):
        p = bundled_original(field)
        if p:
            self._finish(field, dict(CROP, mode='fill' if field in COVER_FIELDS else 'stretch', file=str(p)))
            self.sources.pop(field, None)
            self._show(field)

    def _start_folder(self, field):
        """Choosing starts where this picture came from, else where another one of this book did."""
        for src in [self.sources.get(field)] + list(self.sources.values()):
            if src and Path(src).parent.is_dir():
                return str(Path(src).parent)
        return ''

    def _show_source(self, field, caption):
        """Open the folder of the file a picture was chosen from, with the file selected."""
        src = self.sources.get(field)
        if src and Path(src).exists():
            show_in_folder(src)
            return
        own = self.current_path(field)
        if src:
            text = f'It was chosen from\n{src}\n\nbut that file is not there any more (moved, renamed or deleted).'
        else:
            text = ('MotionCraft has no note of where this picture came from. It notes it from now on, every '
                    'time you press "Choose…".')
        if not own or not own.exists():
            QMessageBox.information(self, caption, text)
            return
        if QMessageBox.question(self, caption, f'{text}\n\nThe book has its own copy. Show that one?') == \
                QMessageBox.StandardButton.Yes:
            show_in_folder(own)

    def _save_guides(self):
        folder = QFileDialog.getExistingDirectory(self, 'Save size guides to')
        if not folder:
            return
        saved = 0
        for field, caption, _, _ in SLOTS:
            p = self.current_path(field)
            need = required_size(self.book, field)
            if not p or not p.exists():
                continue
            tag = f' ({need[0]}x{need[1]})' if need else ''
            safe = caption.replace('·', '-').replace('/', '-').replace('(', '').replace(')', '')
            shutil.copyfile(p, Path(folder) / f'{safe}{tag}{p.suffix.lower()}')
            saved += 1
        QMessageBox.information(self, 'Size guides', f'Saved {saved} images to\n{folder}\n\n'
                                'Paint over them and keep the size exactly the same.')

    def _sized_book(self):
        """The book with the cover and paper thickness now set."""
        b = dict(self.book)
        b['board_mm'] = None if abs(self.board_mm.value() - 4.2) < 1e-6 else round(self.board_mm.value(), 2)
        b['paper_mm'] = None if abs(self.paper_mm.value() - 0.45) < 1e-6 else round(self.paper_mm.value(), 3)
        b['block_mm'] = round(self.block_mm.value(), 1) or None
        b['soft_cover'] = self.soft.isChecked() or None
        return b

    def result_book(self):
        b = self._sized_book()
        b['image_crops'] = self.crops or None
        b['name'] = self.name.text().strip() or 'Journal'
        b['edge_mode'] = self.edge_mode.currentData()
        b['kind'] = self.kind.currentData()
        b['image_sources'] = {k: v for k, v in self.sources.items() if v} or None
        return b
