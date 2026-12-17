"""The owner's projects folder and the automatic save of the current work (owner request 2026-12-11).

Documents\\MotionCraft Projects holds the projects. The current work is also kept there as a normal
file, updated after every change and reopened at the next start, with the last few older copies
in Backups\\ (at most one every 10 minutes), so a mistake can be undone even after closing.
"""
import json
import os
import re
import time
from pathlib import Path

AUTOSAVE = 'Last work (saved automatically).hmproj'
STAMP = r' \d{4}-\d\d-\d\d \d\d-\d\d-\d\d'
KEEP = 5                      # older copies kept in Backups\
EVERY = 10 * 60               # seconds between two older copies


def documents_dir():
    """The Documents folder, also when Windows has moved it (for example to OneDrive)."""
    if os.name == 'nt':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:  # CSIDL_PERSONAL
                return Path(buf.value)
        except (AttributeError, OSError):
            pass
    return Path.home() / 'Documents'


def projects_dir(base=None):
    base = base or os.environ.get('MOTIONCRAFT_PROJECTS')          # tests point this elsewhere
    d = Path(base) if base else documents_dir() / 'MotionCraft Projects'
    d.mkdir(parents=True, exist_ok=True)
    return d


def autosave_path(base=None):
    return projects_dir(base) / AUTOSAVE


def write_autosave(state, base=None, now=None):
    """Write the current work; first keep an older copy in Backups\\ when the last one is 10+ min old."""
    path = autosave_path(base)
    text = json.dumps(state, indent=2)
    if path.exists():
        try:
            if path.read_text(encoding='utf-8') == text:
                return path                       # nothing changed
        except OSError:
            pass
        _backup(path, now if now is not None else time.time())
    tmp = path.with_name(path.name + '.part')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)                         # never a half-written file
    return path


def is_project(path):
    """A project of the owner's own: not the automatic save, not an older copy."""
    path = Path(path)
    return path.name != AUTOSAVE and path.parent.name != 'Backups'


def save(state, path, now=None):
    """Write a project file; its version before this one is kept in Backups\\ beside it."""
    path = Path(path)
    text = json.dumps(state, indent=2)
    if path.exists():
        if path.read_text(encoding='utf-8') == text:
            return path                           # nothing changed
        _backup(path, now if now is not None else time.time(), path.stem)
    tmp = path.with_name(path.name + '.part')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)
    return path


def same_work(state, base=None):
    """The newest project in the projects folder made of the same book and pages as this work (so
    the first Save goes on in it), or None."""
    if not any(state.get('pages') or []):
        return None
    want = json.loads(json.dumps([state.get('book'), state.get('pages')]))
    try:
        files = [p for p in projects_dir(base).glob('*.hmproj') if is_project(p)]
        files.sort(key=lambda q: q.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for p in files:
        try:
            data = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and [data.get('book'), data.get('pages')] == want:
            return p
    return None


def new_path(name, base=None):
    """A free file name in the projects folder for a project called `name`."""
    name = ''.join(c for c in str(name) if c.isprintable() and c not in '<>:"/\\|?*').strip(' .')[:80] or 'My book'
    folder, n = projects_dir(base), 1
    path = folder / f'{name}.hmproj'
    while path.exists():
        n += 1
        path = folder / f'{name} {n}.hmproj'
    return path


def _backup(path, now, name='Last work'):
    folder = path.parent / 'Backups'
    folder.mkdir(exist_ok=True)
    # (the date is matched too: "Book" must not count or delete the copies of "Book 2")
    old = sorted(p for p in folder.glob('*.hmproj') if re.fullmatch(re.escape(name) + STAMP, p.stem))
    if old and now - old[-1].stat().st_mtime < EVERY:
        return
    stamp = time.strftime('%Y-%m-%d %H-%M-%S', time.localtime(now))
    dest = folder / f'{name} {stamp}.hmproj'
    dest.write_bytes(path.read_bytes())
    os.utime(dest, (now, now))
    for extra in sorted(set(old) | {dest})[:-KEEP]:
        try:
            extra.unlink()
        except OSError:
            pass


def read_autosave(base=None):
    """The work saved last time, or None when there is none (or it can't be read)."""
    try:
        data = json.loads(autosave_path(base).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
