"""Written by: HENRY II · 2026-12-11. Copy, paste, empty pages; undo/redo of any change (zoom, camera, pages)."""
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import conftest  # noqa: F401,E402  (throwaway settings and folders)

from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402


def main():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    w._pages_changed()
    w.zoom.setValue(100)
    w.turn.setValue(0)
    w._commit_change()
    z0, t0 = w.zoom.value(), w.turn.value()
    for _ in range(5):                                 # a burst of wheel steps = one undo step
        w.zoom.setValue(w.zoom.value() + 10)
    w._commit_change()
    w.turn.setValue(t0 + 20)
    w._undo_pages()                                    # back to before the turn
    assert w.turn.value() == t0 and w.zoom.value() == z0 + 50
    w._undo_pages()                                    # back to before the zoom
    assert w.zoom.value() == z0
    w._redo_pages()
    assert w.zoom.value() == z0 + 50
    w._redo_pages()
    assert w.turn.value() == t0 + 20
    layer = {'image': 'x.png', 'w': 0.5, 'x': 0.5, 'y': 0.5}
    w.spreads.setCurrentRow(1)                         # pages 2-3
    w.pages.item(1).setData(w.LAYERS_ROLE, [layer])
    w._pages_changed()
    w._commit_change()
    assert w._page_layers(1) == [layer]
    w._copy_spread()
    w.spreads.setCurrentRow(2)                         # pages 4-5
    w._paste_spread()
    assert w._page_layers(3) == [layer]
    w._undo_pages()                                    # the paste is gone
    assert w._page_layers(3) == [] and w._page_layers(1) == [layer]
    w._redo_pages()
    assert w._page_layers(3) == [layer]
    w._commit_change()
    w.spreads.setCurrentRow(1)
    w._erase_spread()
    assert w._page_layers(1) == []
    w._undo_pages()
    assert w._page_layers(1) == [layer]
    w._commit_change()
    n = w.pages.count()
    w._add_blank()                                     # adding a sheet is undone too
    assert w.pages.count() == n + 2
    w._undo_pages()
    assert w.pages.count() == n
    print('undo ok')


def test_page_undo():
    main()


if __name__ == '__main__':
    main()
