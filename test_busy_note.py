"""Written by: HENRY II · 2026-12-11. Saving a book design: the note shows and the wait cursor always ends
(the note once shared a name with Studio._busy, crashed, and left the cursor spinning)."""
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import conftest  # noqa: F401,E402  (throwaway settings and folders)

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import app  # noqa: E402


class FakeDialog:
    seen = []

    def __init__(self, book, parent, preview=None):
        self.book, self.parent, self.new_images = dict(book), parent, {}

    def exec(self):
        return QDialog.DialogCode.Accepted

    def shape_changed(self):
        FakeDialog.seen.append(not self.parent._busy_note.isHidden() if hasattr(self.parent, '_busy_note') else None)
        return False

    def result_book(self):
        FakeDialog.seen.append(not self.parent._busy_note.isHidden())
        return self.book


def test_saving_a_design_shows_the_note_and_ends_the_wait_cursor():
    QApplication.instance() or QApplication(sys.argv)
    w = app.Studio()
    i = next(i for i, b in enumerate(w.books) if b.get('engine') == 'journal')
    w.book_combo.setCurrentIndex(i)
    old = app.JournalDialog
    app.JournalDialog = FakeDialog
    try:
        w._edit_book()
    finally:
        app.JournalDialog = old
    assert FakeDialog.seen[-1] is True                 # the note was up while saving
    assert w._busy_note.isHidden()                     # ...and gone after
    assert QApplication.overrideCursor() is None       # the wait cursor ended
    w._busy(False)                                     # the render buttons' helper still works
    assert 'Saved book' in w.status.text()


if __name__ == '__main__':
    test_saving_a_design_shows_the_note_and_ends_the_wait_cursor()
    print('ok')
