"""Look for pictures that were moved, by their file name (owner request 2026-12-11).

Read-only: it only lists folders. System and program folders are skipped, links are not followed.
When a name is found in several places, the one in a folder with the same name as the old folder
wins (a moved folder), otherwise the first one found.
"""
import ctypes
import os
import string
from pathlib import Path

SKIP = {'windows', 'program files', 'program files (x86)', 'programdata', 'appdata', 'node_modules',
        '__pycache__', 'system volume information', 'recovery', 'perflogs', 'msocache',
        'site-packages', '.git'}


def search_roots():
    """The user's own folder first, then every fixed drive (not network, CD or USB sticks)."""
    roots = [str(Path.home())]
    if os.name == 'nt':
        for letter in string.ascii_uppercase:
            root = f'{letter}:\\'
            try:
                if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:      # DRIVE_FIXED
                    roots.append(root)
            except (AttributeError, OSError):
                pass
    else:
        roots.append('/')
    return roots


def find(wanted, roots, cancelled=lambda: False, progress=lambda folder: None):
    """wanted: old full paths. Returns {old path: found path} for the ones found."""
    by_name = {}
    for old in wanted:
        by_name.setdefault(Path(old).name.lower(), []).append(old)
    best = {}                       # old path -> (score, found path); score 1 = same folder name
    seen = set()
    stack = list(reversed(roots))
    count = 0
    while stack and not cancelled():
        folder = stack.pop()
        key = os.path.normcase(os.path.abspath(folder))
        if key in seen:
            continue
        seen.add(key)
        count += 1
        if count % 200 == 0:
            progress(folder)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        subdirs = []
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    n = e.name.lower()
                    if not (n in SKIP or n.startswith('$') or n.startswith('.')):
                        subdirs.append(e.path)
                elif e.name.lower() in by_name:
                    for old in by_name[e.name.lower()]:
                        score = 1 if Path(old).parent.name.lower() == Path(folder).name.lower() else 0
                        if old not in best or score > best[old][0]:
                            best[old] = (score, e.path)
            except OSError:
                continue
        if len(best) == len(wanted) and all(s == 1 for s, _ in best.values()):
            break                   # every picture found in its moved folder: done
        stack.extend(reversed(subdirs))
    return {old: path for old, (_, path) in best.items()}
