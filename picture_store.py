"""MotionCraft's own copies of the pictures put on pages.

A page keeps a copy of each picture in the app's data folder (pictures\\), so moving, renaming or
deleting the original never empties a page (owner report 2026-12-11: a moved folder emptied two
pages). One copy per picture file: the same file placed twice is stored once.
"""
import hashlib
import os
import shutil
from pathlib import Path

import paths

_done = {}          # (original path, size, mtime) -> copy path, so a refresh costs one stat per picture


def folder():
    d = paths.user_dir() / 'pictures'
    d.mkdir(parents=True, exist_ok=True)
    return d


def _generated(p):
    """Pictures the app makes itself (text pages, flattened pages) live in its cache and are remade."""
    try:
        p.resolve().relative_to((paths.user_dir() / 'cache').resolve())
        return True
    except ValueError:
        return False


def keep(path):
    """The path to use for a picture: MotionCraft's own copy of it (made the first time).
    Blank, missing, generated or already-copied pictures come back unchanged."""
    if not path:
        return path
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return path                      # missing: the caller reports it
    if p.parent.resolve() == folder().resolve() or _generated(p):
        return path
    key = (str(p.resolve()), st.st_size, st.st_mtime_ns)
    hit = _done.get(key)
    if hit and os.path.exists(hit):
        return hit
    tag = hashlib.sha1(f'{key[0]}|{key[1]}|{key[2]}'.encode('utf-8')).hexdigest()[:10]
    dest = folder() / f'{p.stem}-{tag}{p.suffix.lower()}'
    if not dest.exists():
        tmp = dest.with_name(dest.name + '.part')
        try:
            shutil.copyfile(p, tmp)
            os.replace(tmp, dest)
        except OSError:                  # disk full or locked: keep using the original for now
            return path
    _done[key] = str(dest)
    return str(dest)


def keep_layers(layers):
    """The same layers, each picture pointing at MotionCraft's own copy."""
    out = []
    for layer in layers or []:
        layer = dict(layer)
        if layer.get('image'):
            layer['image'] = keep(layer['image'])
        out.append(layer)
    return out
