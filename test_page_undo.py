"""Written by: HENRY II · 2026-12-11. Copy, paste, empty and undo/redo of pages in the main window."""
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['APPDATA'] = tempfile.mkdtemp()

from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402


def main():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    w._pages_changed()
    layer = {'image': 'x.png', 'w': 0.5, 'x': 0.5, 'y': 0.5}
    w.spreads.setCurrentRow(1)                         # pages 2-3
    w.pages.item(1).setData(w.LAYERS_ROLE, [layer])
    w._pages_changed()
    assert w._page_layers(1) == [layer]
    w._copy_spread()
    w.spreads.setCurrentRow(2)                         # pages 4-5
    w._paste_spread()
    assert w._page_layers(3) == [layer]
    w._undo_pages()                                    # the paste is gone
    assert w._page_layers(3) == [] and w._page_layers(1) == [layer]
    w._redo_pages()
    assert w._page_layers(3) == [layer]
    w.spreads.setCurrentRow(1)
    w._erase_spread()
    assert w._page_layers(1) == []
    w._undo_pages()
    assert w._page_layers(1) == [layer]
    n = w.pages.count()
    w._add_blank()                                     # adding a sheet is undone too
    assert w.pages.count() == n + 2
    w._undo_pages()
    assert w.pages.count() == n
    print('page undo ok')


def test_page_undo():
    main()


if __name__ == '__main__':
    main()
