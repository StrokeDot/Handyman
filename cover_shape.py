"""The shape of a cover image: how round its corners are (read from its transparent pixels), and a
copy of it with the transparent pixels filled with the colour next to them.

The 3D cover board is cut with the image's own corner radius, so a cover drawn with rounded
corners gets a rounded board (the live view and the render alike). Where the board still covers a
transparent pixel (the corners on the spine side, a worn edge) it shows the leather beside it,
never black.
"""
import hashlib
import math
from pathlib import Path

import numpy as np

DEFAULT_CORNER = 0.035 / 1.08    # fore-edge corner radius as a share of the board width (no transparency)
_CACHE = {}


def _alpha(path):
    from PIL import Image
    with Image.open(path) as im:
        if im.mode not in ('RGBA', 'LA', 'PA') and 'transparency' not in im.info:
            return None, im.size
        return np.asarray(im.convert('RGBA'))[..., 3], im.size


def corner_radius(path, side='right'):
    """Fore-edge corner radius of a cover image as a share of its width (side: which edge is the
    fore edge in the image - 'right' for a front cover's outside). DEFAULT_CORNER when it has no
    transparent corners."""
    if not path or not Path(path).exists():
        return DEFAULT_CORNER
    try:
        key = ('r', str(path), Path(path).stat().st_mtime_ns, side)
        if key in _CACHE:
            return _CACHE[key]
        a, (w, h) = _alpha(path)
        r = DEFAULT_CORNER
        if a is not None:
            cx = w - 1 if side == 'right' else 0
            dx = -1 if side == 'right' else 1
            ds = []
            for cy, dy in ((0, 1), (h - 1, -1)):
                t = 0
                while t < min(w, h) // 3 and a[cy + dy * t, cx + dx * t] <= 128:
                    t += 1
                ds.append(t)
            d = sum(ds) / 2.0
            if d >= 1.0:
                # a rounded corner of radius r leaves r * (sqrt 2 - 1) clear along the diagonal; each
                # diagonal step is sqrt 2 pixels long (+1.5 px: the cut stays inside the art)
                r = min(0.3, (d * math.sqrt(2) / (math.sqrt(2) - 1.0) + 1.5) / w)
        _CACHE[key] = r
        return r
    except Exception:
        return DEFAULT_CORNER


def _push_pull(rgb, have):
    """Fill the pixels where `have` is False with the colour of the opaque pixels around them.
    Coarse-to-fine ("push-pull"): halve the picture until every cell has some opaque colour, then
    paint the holes back from the coarser levels. A few hundredths of a second for a 4K cover; the
    old 96 full-picture passes took several seconds per cover and froze the window."""
    w = have.astype(np.float32)
    levels = [(rgb * w[..., None], w)]
    while not (levels[-1][1] > 0).all() and min(levels[-1][1].shape) > 1:
        c, m = levels[-1]
        h2, w2 = (m.shape[0] + 1) // 2 * 2, (m.shape[1] + 1) // 2 * 2
        c = np.pad(c, ((0, h2 - m.shape[0]), (0, w2 - m.shape[1]), (0, 0)))
        m = np.pad(m, ((0, h2 - m.shape[0]), (0, w2 - m.shape[1])))
        c = c.reshape(h2 // 2, 2, w2 // 2, 2, 3).sum(axis=(1, 3))
        m = m.reshape(h2 // 2, 2, w2 // 2, 2).sum(axis=(1, 3))
        levels.append((c, m))
    c, m = levels[-1]
    col = np.where(m[..., None] > 0, c / np.maximum(m, 1e-6)[..., None],
                   (c.sum(axis=(0, 1)) / max(m.sum(), 1e-6))[None, None, :])
    for c, m in reversed(levels[:-1]):
        up = np.repeat(np.repeat(col, 2, axis=0), 2, axis=1)[:m.shape[0], :m.shape[1]]
        col = np.where(m[..., None] > 0, c / np.maximum(m, 1e-6)[..., None], up)
    out = rgb.copy()
    out[~have] = col[~have]
    return out


def filled(path, out_dir):
    """Path of a copy of the image whose transparent pixels take the colour of the opaque pixels
    next to them (the original when nothing is transparent). Reused while the picture's content is
    the same, so saving a book that rewrites an unchanged cover does not do it again."""
    if not path or not Path(path).exists():
        return path
    try:
        tag = hashlib.sha1(Path(path).read_bytes()).hexdigest()[:16]
        out = Path(out_dir) / f'filled_{tag}.png'
        if out.exists():
            return str(out)
        from PIL import Image
        a, _ = _alpha(path)
        if a is None or a.min() > 250:
            return str(path)
        with Image.open(path) as im:
            rgba = np.asarray(im.convert('RGBA')).astype(np.float32)
        have = rgba[..., 3] > 128
        rgb = _push_pull(rgba[..., :3], have) if have.any() else rgba[..., :3]
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        img = np.dstack([rgb, np.full(have.shape, 255.0)]).clip(0, 255).astype(np.uint8)
        tmp = Path(out).with_suffix('.tmp.png')
        Image.fromarray(img, 'RGBA').save(tmp, compress_level=1)
        tmp.replace(out)
        return str(out)
    except Exception:
        return str(path)


def edge_colour(path):
    """The cover's colour near its edge (0..1 RGB), for the board's edges: the leather band just
    inside the outer rim of the cover picture. None when the picture can't be read."""
    if not path or not Path(path).exists():
        return None
    try:
        key = ('e', str(path), Path(path).stat().st_mtime_ns)
        if key in _CACHE:
            return _CACHE[key]
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert('RGBA')
            im.thumbnail((400, 400))
            a = np.asarray(im).astype(np.float32)
        h, w = a.shape[:2]
        m = np.zeros((h, w), bool)
        o, i = max(1, int(0.008 * w)), max(2, int(0.03 * w))      # skip the very rim, take a thin band
        m[o:i, :] = m[h - i:h - o, :] = True
        m[:, w - i:w - o] = True                                  # top, bottom and fore edge (not the spine)
        m &= a[..., 3] > 200
        if not m.any():
            return None
        rgb = np.median(a[..., :3][m], axis=0) / 255.0
        _CACHE[key] = tuple(float(c) for c in rgb)
        return _CACHE[key]
    except Exception:
        return None


def tinted_leather(leather_path, rgb, out_dir, size=1024):
    """A leather texture recoloured to rgb (keeps the grain, takes the colour), as a PNG path."""
    try:
        from PIL import Image
        tag = hashlib.sha1(f'{leather_path}|{rgb}'.encode()).hexdigest()[:16]
        out = Path(out_dir) / f'edge_{tag}.png'
        if out.exists():
            return str(out)
        if leather_path and Path(leather_path).exists():
            with Image.open(leather_path) as im:
                g = np.asarray(im.convert('L').resize((size, size))).astype(np.float32)
            g = g / max(1.0, g.mean())
        else:
            g = np.ones((size, size), np.float32)
        col = np.asarray(rgb, np.float32)[None, None, :] * 255.0 * g[..., None]
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), 'RGB').save(out)
        return str(out)
    except Exception:
        return leather_path


def strap_leather(covers, out_dir, width, length):
    """A strip of the covers' own leather for a journal's strap, as a PNG path (None when no cover
    can be read). It is cut from the plainest band across a cover's middle - no border, no emblem -
    at the cover's own scale, so the colour and the grain are the book's.
    covers: cover pictures to look in; width, length: the strap, as shares of the cover's width."""
    covers = [str(p) for p in covers if p and Path(p).exists()]
    if not covers:
        return None
    try:
        tag = hashlib.sha1(b'strap1' + b''.join(hashlib.sha1(Path(p).read_bytes()).digest() for p in covers)
                           + f'{width:.4f}|{length:.4f}'.encode()).hexdigest()[:16]
        out = Path(out_dir) / f'strap_{tag}.png'
        if out.exists():
            return str(out)
        from PIL import Image
        best = None
        for p in covers:
            with Image.open(p) as im:
                rgb = np.asarray(im.convert('RGB')).astype(np.float32)
            h, w = rgb.shape[:2]
            band = max(8, int(round(width * w)))
            x0, x1 = int(0.17 * w), int(0.83 * w)
            if h * 0.72 <= band:
                continue
            inner = rgb[:, x0:x1]
            plain = np.median(inner[int(0.14 * h):int(0.86 * h)].reshape(-1, 3), axis=0)
            off = np.square(inner - plain).sum(axis=2).mean(axis=1)         # how unlike plain leather each row is
            sums = np.concatenate([[0.0], np.cumsum(off)])
            tops = np.arange(int(0.14 * h), int(0.86 * h) - band + 1)
            score = (sums[tops + band] - sums[tops]) / band
            k = int(score.argmin())
            if best is None or score[k] < best[0]:
                best = (float(score[k]), inner[tops[k]:tops[k] + band], w)
        if best is None:
            return None
        _, strip, w = best
        need = max(16, int(round(length * w)))
        while strip.shape[1] < need:                         # longer than a cover: mirrored, so no seam shows
            strip = np.concatenate([strip, strip[:, ::-1]], axis=1)
        strip = strip[:, :need]
        n = strip.shape[0]
        edge = np.minimum(np.arange(n), np.arange(n)[::-1]) / max(1.0, 0.09 * n)      # worn, darker long edges
        strip = strip * (0.62 + 0.38 * np.clip(edge, 0, 1) ** 0.7)[:, None, None]
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix('.tmp.png')
        Image.fromarray(strip.clip(0, 255).astype(np.uint8), 'RGB').save(tmp, compress_level=1)
        tmp.replace(out)
        return str(out)
    except Exception:
        return None
