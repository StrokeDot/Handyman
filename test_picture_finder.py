"""Finding moved pictures by file name (owner request 2026-12-11)."""
import picture_finder


def test_a_moved_folder_is_found_and_preferred(tmp_path):
    old = str(tmp_path / 'Downloads' / 'RDR 2 Drawing images' / 'Young Arthur.png')
    (tmp_path / 'Desktop' / 'Wedding').mkdir(parents=True)
    (tmp_path / 'Desktop' / 'Wedding' / 'young arthur.png').write_bytes(b'x')       # same name, other folder
    moved = tmp_path / 'D' / 'Channel' / 'RDR 2 Drawing images'
    moved.mkdir(parents=True)
    (moved / 'Young Arthur.png').write_bytes(b'x')
    (tmp_path / 'AppData').mkdir()
    (tmp_path / 'AppData' / 'gone.png').write_bytes(b'x')                            # skipped folder
    gone = str(tmp_path / 'old' / 'gone.png')
    found = picture_finder.find([old, gone], [str(tmp_path)])
    assert found[old] == str(moved / 'Young Arthur.png')
    assert gone not in found


def test_the_search_can_be_stopped(tmp_path):
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a' / 'pic.png').write_bytes(b'x')
    assert picture_finder.find([str(tmp_path / 'old' / 'pic.png')], [str(tmp_path)], lambda: True) == {}


def test_search_starts_in_the_users_own_folder():
    from pathlib import Path
    assert picture_finder.search_roots()[0] == str(Path.home())
