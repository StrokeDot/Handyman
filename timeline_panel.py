"""The list of what happens in the video (SPEC-001 item 5): steps in plain words and seconds.

A thin Qt shell over `timeline_edit.TimelineEditor`: the list shows the steps, dragging reorders
them, the add buttons ask the app to insert a step, and "This step" edits the selected one at
once. `changed` tells the app to refresh; the app's Ctrl+Z / Ctrl+Y undo any of it.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from timeline_edit import TimelineEditor

NAMES = {'open': 'Open the book', 'close': 'Close the book', 'turn': 'Turn a page',
         'turn_back': 'Turn a page back', 'goto': 'Go to page'}


def clip_name(c):
    name = NAMES.get(c.kind, c.kind)
    if c.kind == 'open' and c.params.get('page') is not None:
        name += f" at page {c.params['page']}"
    if c.kind == 'goto':
        name += f" {c.params.get('page', 1)}"
    if c.kind == 'close':
        if c.params.get('cover_follows'):
            name += ' (pages back, cover right after)'
        else:
            name += ' (pages back first)' if c.params.get('riffle') else ' (keep the page)'
    return name


def clip_line(i, c, fps):
    """One line of the list: '2. Turn a page  ·  3.4 s -> 5.0 s'."""
    fps = float(fps) or 30.0
    return f'{i + 1}. {clip_name(c)}   ·   {c.start / fps:.1f} s → {(c.end + 1) / fps:.1f} s'


class TimelinePanel(QWidget):
    """The steps of the video; emits `changed` after every edit."""

    changed = Signal()
    closeRequested = Signal(str)           # 'riffle', 'follow' (cover right after the pages) or 'as_is'
    openRequested = Signal(object)         # None: where it was closed; 'ask': at a page
    turnRequested = Signal()
    gotoRequested = Signal()               # quickly to a page, forwards or backwards

    def __init__(self, parent=None):
        super().__init__(parent)
        self.editor = TimelineEditor()
        self.base_frames = 30
        self.fps = 30
        self.page_max = 2                  # pages in the book (the app keeps it up to date)
        self._updating = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel('<b>What happens in the video</b>'))
        hint = QLabel('The steps in order. Click one to change it, drag it to move it. Ctrl+Z undoes.')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        lay.addWidget(hint)

        add = QGridLayout()
        turn = QPushButton('+ Turn a page')
        turn.setToolTip('Add one page turn after the selected step (or at the end)')
        turn.clicked.connect(self.turnRequested.emit)
        back = QPushButton('+ Turn back')
        back.setToolTip('Turn the last turned page back again, after the selected step')
        back.clicked.connect(self._back)
        flip = QPushButton('+ Go to page…')
        flip.setToolTip('Flip quickly to a page, forwards or backwards, like riffling with your thumb')
        flip.clicked.connect(self.gotoRequested.emit)
        close = QPushButton('+ Close the book ▾')
        close.setToolTip('Close the book after the selected step (or at the end)')
        m = QMenu(close)
        m.addAction('Turn the pages back quickly, then close', lambda: self.closeRequested.emit('riffle'))
        m.addAction('Turn the pages back, the cover follows at once',
                    lambda: self.closeRequested.emit('follow'))
        m.addAction('Close it as it is (keep the page)', lambda: self.closeRequested.emit('as_is'))
        close.setMenu(m)
        opn = QPushButton('+ Open the book ▾')
        opn.setToolTip('Open the book again after the selected step (or at the end)')
        m = QMenu(opn)
        m.addAction('Open where you were before closing', lambda: self.openRequested.emit(None))
        m.addAction('Open at page…', lambda: self.openRequested.emit('ask'))
        opn.setMenu(m)
        for b in (turn, back, flip, close, opn):
            b.setObjectName('accent')
        add.addWidget(turn, 0, 0)
        add.addWidget(back, 0, 1)
        add.addWidget(flip, 0, 2)
        add.addWidget(close, 1, 0, 1, 2)
        add.addWidget(opn, 1, 2)
        lay.addLayout(add)

        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumHeight(140)
        self.list.itemSelectionChanged.connect(self._selection)
        self.list.model().rowsMoved.connect(self._moved)
        lay.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.del_btn = QPushButton('Delete step')
        self.del_btn.clicked.connect(self._delete)
        self.dup_btn = QPushButton('Duplicate step')
        self.dup_btn.clicked.connect(self._dup)
        row.addWidget(self.del_btn)
        row.addWidget(self.dup_btn)
        row.addStretch(1)
        lay.addLayout(row)

        self.step_box = QGroupBox('This step')
        f = QFormLayout(self.step_box)
        self.start = QDoubleSpinBox()
        self.start.setRange(0.0, 100000.0)
        self.start.setDecimals(2)
        self.start.setSingleStep(0.1)
        self.start.setSuffix(' s')
        self.start.setToolTip('When the step starts, in seconds from the beginning of the video')
        self.length = QDoubleSpinBox()
        self.length.setRange(0.05, 1000.0)
        self.length.setDecimals(2)
        self.length.setSingleStep(0.1)
        self.length.setSuffix(' s')
        self.length.setToolTip('How long the step takes')
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.25, 4.0)
        self.speed.setSingleStep(0.25)
        self.speed.setValue(1.0)
        self.speed.setSuffix(' ×')
        self.speed.setToolTip('1 × is the normal speed of a page turn; 2 × takes half the time')
        self.smooth = QSpinBox()
        self.smooth.setRange(0, 100)
        self.smooth.setValue(100)
        self.smooth.setSuffix(' %')
        self.smooth.setToolTip('0 % moves at an even pace; 100 % starts and ends gently')
        f.addRow('Starts at', self.start)
        f.addRow('Takes', self.length)
        f.addRow('Speed', self.speed)
        f.addRow('Smoothness', self.smooth)
        self.page = QSpinBox()
        self.page.setRange(0, 9999)
        self.page.setToolTip('The page the book shows after this step')
        self.page_label = QLabel('Page')
        f.addRow(self.page_label, self.page)
        lay.addWidget(self.step_box)
        self.page.valueChanged.connect(self._set_page)
        self.start.valueChanged.connect(self._set_start)
        self.length.valueChanged.connect(self._set_length)
        self.speed.valueChanged.connect(self._set_speed)
        self.smooth.valueChanged.connect(self._set_smooth)
        self._fields()

    # -------------------------------------------------------------- data
    def set_clips(self, clips):
        sel = self.editor.selected
        self.editor = TimelineEditor(clips)
        if sel is not None:
            self.editor.select(sel)
        self.refresh()

    def refresh(self):
        self._updating = True
        sel = self.editor.selected
        self.list.clear()
        for i, c in enumerate(self.editor.clips()):
            item = QListWidgetItem(clip_line(i, c, self.fps))
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.list.addItem(item)
        if sel is not None and sel < self.list.count():
            self.list.setCurrentRow(sel)
        self._updating = False
        self._fields()

    def _fields(self):
        clips = self.editor.clips()
        sel = self.editor.selected
        clip = clips[sel] if sel is not None and sel < len(clips) else None
        self.step_box.setEnabled(clip is not None)
        self.del_btn.setEnabled(clip is not None)
        self.dup_btn.setEnabled(clip is not None)
        self.step_box.setTitle(f'This step: {clip_name(clip)}' if clip is not None else
                               'This step (click a step in the list)')
        if clip is not None:
            fps = float(self.fps) or 30.0
            self._updating = True
            self.start.setValue(clip.start / fps)
            self.length.setValue(clip.duration / fps)
            self.smooth.setValue(round(clip.smoothness * 100))
            self.speed.setValue(max(0.25, min(4.0, self.base_frames / max(1, clip.duration))))
            self._show_page(clip)
            self._updating = False
        else:
            self._show_page(None)

    def _show_page(self, clip):
        """Open steps: which page it opens at (0 = where you were before closing).
        Go to page steps: the page."""
        kind = clip.kind if clip is not None else None
        on = kind in ('open', 'goto')
        self.page.setVisible(on)
        self.page_label.setVisible(on)
        if not on:
            return
        if kind == 'open':
            self.page_label.setText('Opens at page')
            self.page.setMinimum(0)
            self.page.setSpecialValueText('where you were before closing')
            self.page.setMaximum(max(1, self.page_max))
            self.page.setValue(int(clip.params.get('page') or 0))
        else:
            self.page_label.setText('Go to page')
            self.page.setSpecialValueText('')
            self.page.setMinimum(1)
            self.page.setMaximum(max(1, self.page_max))
            self.page.setValue(int(clip.params.get('page', 1)))

    def _edited(self):
        self.refresh()
        self.changed.emit()

    # ---------------------------------------------------------- handlers
    def _selection(self):
        if self._updating:
            return
        self.editor.select(self.list.currentRow())
        self._fields()

    def _moved(self, *_):
        if self._updating:
            return
        order = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        if self.editor.reorder(order):
            self._edited()

    def _delete(self):
        if self.editor.selected is not None and self.editor.delete(self.editor.selected):
            self._edited()

    def _dup(self):
        if self.editor.selected is not None and self.editor.duplicate(self.editor.selected):
            self._edited()

    def _back(self):
        """After the selected step (or the last one), turn the page back again."""
        idx = self.editor.selected if self.editor.selected is not None else len(self.editor.clips()) - 1
        if self.editor.add_turn_back(idx):
            self._edited()

    def _set_start(self, v):
        if not self._updating and self.editor.selected is not None:
            self.editor.trim(self.editor.selected, start=round(v * float(self.fps)))
            self._edited()

    def _set_length(self, v):
        if not self._updating and self.editor.selected is not None:
            self.editor.trim(self.editor.selected, duration=max(1, round(v * float(self.fps))))
            self._edited()

    def _set_speed(self, v):
        if not self._updating and self.editor.selected is not None:
            self.editor.set_speed(self.editor.selected, v, self.base_frames)
            self._edited()

    def _set_page(self, v):
        if self._updating or self.editor.selected is None:
            return
        clip = self.editor.clips()[self.editor.selected]
        if clip.kind == 'open':
            self.editor.set_param(self.editor.selected, 'page', v if v > 0 else None)
        elif clip.kind == 'goto':
            self.editor.set_param(self.editor.selected, 'page', max(1, v))
        else:
            return
        self._edited()

    def _set_smooth(self, v):
        if not self._updating and self.editor.selected is not None:
            self.editor.set_smoothness(self.editor.selected, v / 100)
            self._edited()
