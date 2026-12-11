"""The automatic save of the current work and its older copies (owner request 2026-12-11)."""
import project_files as pf


def test_the_work_is_saved_and_read_back(tmp_path):
    assert pf.read_autosave(tmp_path) is None
    pf.write_autosave({'pages': [None, {'kind': 'blank'}]}, tmp_path, now=1000)
    assert pf.read_autosave(tmp_path) == {'pages': [None, {'kind': 'blank'}]}
    assert (tmp_path / pf.AUTOSAVE).exists()


def test_older_copies_at_most_every_ten_minutes_and_only_five(tmp_path):
    t = 1_000_000
    pf.write_autosave({'n': 0}, tmp_path, now=t)
    for k in range(1, 9):
        pf.write_autosave({'n': k}, tmp_path, now=t + k * 60)          # a change a minute
    assert len(list((tmp_path / 'Backups').glob('*.hmproj'))) == 1       # one copy in 10 minutes
    for k in range(1, 9):
        pf.write_autosave({'n': 100 + k}, tmp_path, now=t + k * 700)    # every ~12 minutes
    backups = sorted((tmp_path / 'Backups').glob('*.hmproj'))
    assert len(backups) == pf.KEEP
    assert pf.read_autosave(tmp_path) == {'n': 108}


def test_a_broken_file_is_ignored(tmp_path):
    (tmp_path / pf.AUTOSAVE).write_text('{not json', encoding='utf-8')
    assert pf.read_autosave(tmp_path) is None
