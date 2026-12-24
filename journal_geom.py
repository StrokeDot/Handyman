"""Journal engine: book geometry and motion. Pure numpy (no Blender, no Qt), so the Blender
render and the live view can draw from the same shapes.

Call configure(page_count, page_aspect) before use (defaults: the 20-page journal).

Book space: x across (spine near x = 0, right-hand pages at x > 0), y up the page
(head at +y), z up from the table (table at z = 0).

Every sheet is inextensible: each row of a sheet is a planar curve in (x, z) defined by
its tangent angle a(s) along the arc length s from the binding, so paper never stretches.
"""
import math
import numpy as np
from page_curl import CINEMATIC_LAG, cinematic_bend, ease

# ---- dimensions ------------------------------------------------------------------------
W = 1.0                    # page width (binding to fore-edge)
H = 1.4318                 # page height (parchment aspect 1406 / 982)
N_SHEETS = 10             # 20 pages: a slim journal
PITCH = 0.0030             # spacing of sheets in the stack (~0.45 mm on a 15 cm page)
SHEET_T = 0.0024           # physical sheet thickness (the gap between sheets reads as page lines)
T = N_SHEETS * PITCH       # text block thickness
TB = 0.028                 # board thickness
XB = -0.03                 # spine edge of the boards (the joint sits a little outside the text block)
WC = 1.08                  # board width
HC = 1.60                  # board height
ZJ = TB + T                # front-board hinge height (inner face of the closed front board)
GUTTER_DIP = 0.006         # how far the top page dips into the gutter
SPINE_BULGE = 0.03
BK = 0.0                   # the still block: the paper of a thick book that never turns (0 = only the sheets)
SPLIT = 0.0                # share of the still block that lies on the left, under the turned pages
SOFT = False               # a paper cover: no boards sticking out round the pages
RC = 0.035                 # fore-edge corner radius of every sheet (measured from the parchment art)

NX, NY = 64, 24            # grid of a turning sheet (NY = rows between the corner bands)
NX_REST, NY_REST = 40, 2   # grid of a sheet that never moves


def pchip(xk, yk):
    """Monotone cubic interpolation through keyframes (no overshoot), returns f(x)."""
    xk = np.asarray(xk, float)
    yk = np.asarray(yk, float)
    h = np.diff(xk)
    d = np.diff(yk) / h
    m = np.zeros_like(yk)
    for i in range(1, len(xk) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]
    if d[0] * m[0] <= 0:
        m[0] = 0.0
    if d[-1] * m[-1] <= 0:
        m[-1] = 0.0

    def f(x):
        x = np.clip(np.asarray(x, float), xk[0], xk[-1])
        i = np.clip(np.searchsorted(xk, x, side='right') - 1, 0, len(xk) - 2)
        t = (x - xk[i]) / h[i]
        h00 = (1 + 2 * t) * (1 - t) ** 2
        h10 = t * (1 - t) ** 2
        h01 = t * t * (3 - 2 * t)
        h11 = t * t * (t - 1)
        return h00 * yk[i] + h10 * h[i] * m[i] + h01 * yk[i + 1] + h11 * h[i] * m[i + 1]
    return f


# ---- curves from angle functions --------------------------------------------------------
S = np.linspace(0.0, W, NX)


def integrate(a, s=S, p0=(0.0, 0.0)):
    """Positions along a curve with tangent angle a(s) (trapezoid rule)."""
    ds = np.diff(s)
    c, n = np.cos(a), np.sin(a)
    x = np.concatenate([[0.0], np.cumsum((c[1:] + c[:-1]) * 0.5 * ds)])
    z = np.concatenate([[0.0], np.cumsum((n[1:] + n[:-1]) * 0.5 * ds)])
    return x + p0[0], z + p0[1]


def profile(s, L, p=2.0):
    return np.clip(1.0 - s / L, 0.0, 1.0) ** p


def bisect(f, lo, hi, it=60):
    flo = f(lo)
    for _ in range(it):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ---- the front board when open ----------------------------------------------------------
def rot(theta, v):
    c, s = math.cos(theta), math.sin(theta)
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def _open_angle():
    # The open cover lies flat on the table, level with the back cover (the hinge flexes, as in
    # a real book), so the two halves of the open book are mirror images.
    return math.pi, 0.0


SPINE_GAP = T + 0.006      # (+ BK) open book: space between the covers' spine edges = width of the spine
THETA_OPEN, BETA = _open_angle()
J = np.array([XB, ZJ])                      # hinge of the closed cover: top of the text block
J_OPEN = np.array([XB - SPINE_GAP, TB])     # hinge of the open cover: flat on the table


def cover_pivot(theta, n=None):
    """Where the cover's hinge is at cover angle theta. It stays at the top of the text block
    while the cover rises, then drops to table level as the cover goes over, so the open cover
    lies flat beside the back cover instead of tilting down from the top of the pages."""
    if BK > 0.0:
        return _thick(theta, TURNED if n is None else n)['pivot']
    f = min(1.0, max(0.0, (float(theta) / THETA_OPEN - 0.45) / 0.55))
    f = f * f * (3.0 - 2.0 * f)
    return J + (J_OPEN - J) * f


# ---- sheet stack: binding points and resting shapes --------------------------------------
LR = 0.26      # length of the gutter curve on the right
LL = 0.30      # length of the gutter curve on the left


OPEN_B = 1.0       # how far the spine has rolled open (0 = closed book, 1 = open)
COVER_THETA = None  # the front cover's angle now (None = lying open); turned pages lie on it


def spine_hump_height():
    """Height of the spine's hump between the open covers (the bent hinge)."""
    return 0.35 * T + 0.004


TURNED = 0.0      # how many pages are turned (sum of every page's turn progress), set per frame
_LAYOUT = 0.0     # the turned count the seams are laid out for while a shape is worked out


def set_turned(progress):
    """Tell the spine how far through the book we are (each page's turn progress, 0..1)."""
    global TURNED
    TURNED = float(min(max(sum(float(p) for p in progress), 0.0), N_SHEETS))
    return TURNED


def _hump_pieces(n):
    """The open spine's hump with its crest between the pages turned and the pages not turned:
    (rising piece from the front cover to the crest, falling piece from the crest to the back
    cover), each as points along it. Like a real rounded spine, the crest travels through the
    book as you read it."""
    lp = np.array([J_OPEN[0], TB + 0.0006])
    rp = np.array([XB, TB + 0.0006])
    h = spine_hump_height()
    xp = lp[0] + float(n) / N_SHEETS * (rp[0] - lp[0])
    top = np.array([xp, lp[1] + h])
    up = bezier(lp, lp + np.array([0.0, h]), top - np.array([0.5 * (xp - lp[0]), 0.0]), top, 48)
    down = bezier(top, top + np.array([0.5 * (rp[0] - xp), 0.0]), rp + np.array([0.0, h]), rp, 48)
    return up, down


def _along(c, frac):
    L = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))])
    t = float(frac) * L[-1]
    return np.array([np.interp(t, L, c[:, 0]), np.interp(t, L, c[:, 1])])


def open_seam(k, n=None):
    """Where sheet k (0 = first sheet) is sewn on the open spine when n pages are turned. Seams sit
    side by side along the hump in book order, and the crest is between the last page turned and
    the first page not turned: so the top page of each stack is sewn highest, above the pages
    under it, and the two pages you see meet at the crest. (With the crest fixed in the middle,
    the first pages were sewn below their neighbours and cut through them at the gutter.)"""
    n = _LAYOUT if n is None else n
    up, down = _hump_pieces(n)
    # The two pages you see touch at the crest (seams one sheet thickness apart), as in a real
    # book; with half a slot each side there was a dark slot between them down to the spine.
    # Only when there is a page on both sides (not next to a cover) and the book lies open; the
    # pages under them keep their places.
    touch = 0.55 * SHEET_T
    pull = OPEN_B ** 4          # while the spine rolls (closing or opening) they need their room
    if k + 0.5 < n:                                    # turned: on the rising piece, last one at the top
        frac = (k + 0.5) / max(n, 1e-6)
        if k == n - 1 and n < N_SHEETS:
            frac += (max(frac, 1.0 - touch / _arclen(up)) - frac) * pull
        return _along(up, frac)
    frac = (k + 0.5 - n) / max(N_SHEETS - n, 1e-6)
    if k == n and n > 0:
        frac += (min(frac, touch / _arclen(down)) - frac) * pull
    return _along(down, frac)


# ---- thick books: a still block of pages under the sheets ----------------------------------
# A Bible is 25 to 40 mm of paper; the ten turning sheets are at most 1 cm of it. The rest is a
# block that never turns, split where the book is opened: closed, the pile is back board, right
# block, sheets, left block, front board. Opening, the left half swings about the crest (the seam
# between the last page on the left and the first on the right), then both backs lean apart.
def set_split(share):
    """Where the still block is parted (0 = all of it on the right .. 1 = all on the left)."""
    global SPLIT
    SPLIT = min(1.0, max(0.0, float(share)))
    return SPLIT


def _smooth(x):
    x = min(1.0, max(0.0, float(x)))
    return x * x * (3.0 - 2.0 * x)


_THICK = {}


def _thick(theta, n):
    """The two halves of a thick book with the cover at theta and n pages turned: the crest, the
    cover's hinge and, for each half ('R', 'L'), its frame (origin at the board's hinge on the
    inner face, direction along the board, normal into the book), its height, the way its seams
    go down from the crest and the length of its gutter curve."""
    key = (round(float(theta), 7), round(float(n), 6), SPLIT, BK, N_SHEETS, PITCH, TB, XB)
    hit = _THICK.get(key)
    if hit is not None:
        return hit
    if len(_THICK) > 2000:
        _THICK.clear()
    f = _spine_roll(theta)
    dl, dr = BK * SPLIT + n * PITCH, BK * (1.0 - SPLIT) + (N_SHEETS - n) * PITCH
    share = dl / (dl + dr)
    # open: the crest stands over the gap between the boards, nearer the thicker half, a little
    # lower than the higher pile (the gutter)
    c0 = np.array([0.0, TB + dr])
    c1 = np.array([2.0 * share * (XB - SPINE_GAP / 2),
                   TB + max(dl, dr) - (GUTTER_DIP + 0.30 * min(dl, dr) + 0.15 * abs(dl - dr))])
    crest = c0 + (c1 - c0) * f
    v0, v1 = np.array([-XB, -dl]), J_OPEN - c1
    pivot = crest - rot(theta, v0 + (v1 - v0) * f)
    over = pivot[1] - TB                                  # the cover comes down onto the table, never into it
    pivot[1] = TB + 0.5 * (over + math.sqrt(over * over + (0.12 * f * (1.0 - f)) ** 2))
    apart = np.array([0.55 * SHEET_T * f, 0.0])           # the two pages you see touch, side by side
    out = dict(pivot=pivot)
    for side, d, base in (('R', dr, 0.0), ('L', dl, 2.0 * (XB - SPINE_GAP / 2))):
        climb = d - (c1[1] - TB)                          # + the pages rise out of the gutter, - they drape down
        lean = 0.0
        if climb > 0.0:
            lean = math.atan2(abs(c1[0] - base), c1[1] - TB) * _smooth(climb / (0.15 * d + 1e-9))
        start = min(0.9, 3.0 * max(0.0, climb) / LR)      # how steeply the pages leave their seams
        wide = min(1.35, 1.0 / max(0.2, math.cos(lean - start)))
        wide = min(wide, (c1[1] - TB) / (max(d, 1e-9) * math.cos(lean)))       # its lowest seam: not under the table
        wide = 1.0 + (wide - 1.0) * f
        if side == 'R':
            frame = (np.array([XB, TB]), np.array([1.0, 0.0]), np.array([0.0, 1.0]))
            down = np.array([math.sin(lean * f), -math.cos(lean * f)])
        else:
            frame = (pivot, rot(theta, (1.0, 0.0)), rot(theta, (0.0, -1.0)))
            down = rot(theta - lean * f, (0.0, 1.0))
        out[side] = dict(origin=frame[0], along=frame[1], up=frame[2], height=d, down=down * wide,
                         top=crest + apart if side == 'R' else crest - apart,
                         drape=min(0.85, max(0.30, 3.4 * max(0.0, -climb))))
    _THICK[key] = out
    return out


def _thick_leaf(side, depth, s=S, arch=0.0, half=None):
    """(seam, tangent angles) of the page lying `depth` under the top of its half."""
    h = half or _thick(THETA_OPEN if COVER_THETA is None else COVER_THETA, _LAYOUT)
    a = h[side]
    seam = a['top'] + a['down'] * depth
    rise = a['height'] - depth - float((seam - a['origin']) @ a['up'])
    if rise >= 0.0:
        bend = profile(s, LR)
    else:                                                 # leaves its seam level, slides down, lands level
        bend = np.where(s < a['drape'], np.sin(math.pi * np.minimum(s / a['drape'], 1.0)) ** 2, 0.0)
    ds = np.diff(s)

    def off(d):
        z = np.sin(d * bend + arch)
        return float(np.sum((z[1:] + z[:-1]) * 0.5 * ds)) - rise
    lo, hi = (-0.6, 1.5) if rise >= 0.0 else (-1.5, 0.6)
    flo, fhi = off(lo), off(hi)
    d = 0.0
    for _ in range(40):                                   # regula falsi (Illinois): a few steps are enough
        if flo * fhi > 0.0:
            d = lo if abs(flo) < abs(fhi) else hi
            break
        d = (lo * fhi - hi * flo) / (fhi - flo)
        fd = off(d)
        if abs(fd) < 1e-9:
            break
        if fd * fhi < 0.0:
            lo, flo = hi, fhi
        else:
            flo *= 0.5
        hi, fhi = d, fd
    ang = d * bend + arch
    if side == 'R':
        return seam, ang
    return seam, (math.atan2(a['along'][1], a['along'][0]) % (2 * math.pi)) - ang


BLOCK_ROWS = 9            # pages worked out through the depth of a still block (its edges follow them)
_BLOCKS = {}


def block_height(side):
    return BK * (SPLIT if side == 'L' else 1.0 - SPLIT)


def _block_at(side, n):
    h = _thick(THETA_OPEN if COVER_THETA is None else COVER_THETA, n)
    top = (n if side == 'L' else N_SHEETS - n) * PITCH + 0.1 * PITCH
    out = []
    for q in np.linspace(0.0, 1.0, BLOCK_ROWS):
        p, ang = _thick_leaf(side, top + q * (h[side]['height'] - top), half=h)
        out.append(np.stack(integrate(ang, S, p), axis=1))
    return np.array(out)


def block_lines(side):
    """(BLOCK_ROWS, NX, 2): pages through a still block, from its top one to the one on the board,
    for the current opening and number of turned pages (blended like the sheets, sheet_state)."""
    lo = int(math.floor(TURNED))
    f = TURNED - lo
    out = 0.0
    for n, w in ((lo, 1.0 - f), (min(lo + 1, N_SHEETS), f)):
        if w <= 1e-9:
            continue
        key = (side, n, SPLIT, BK, N_SHEETS, PITCH, TB, XB, None if COVER_THETA is None else round(COVER_THETA, 6))
        if key not in _BLOCKS:
            if len(_BLOCKS) > 400:
                _BLOCKS.clear()
            _BLOCKS[key] = _block_at(side, n)
        out = out + _BLOCKS[key] * w
    return out


def block_mesh(side):
    """(points, m) of a still block: its top page (rows x NX), its lowest page (the same), then its
    edge as BLOCK_ROWS rings of m points, so the edges can have a look of their own."""
    lines = block_lines(side)
    v = rows(NY_REST)
    keep = [S * smax(vv) / W for vv in v]

    def page(line, only=None):
        g = np.zeros((len(v), NX, 3))
        for i, s2 in enumerate(keep):
            g[i, :, 0], g[i, :, 2] = np.interp(s2, S, line[:, 0]), np.interp(s2, S, line[:, 1])
            g[i, :, 1] = -H / 2 + v[i] * H
        return g
    pages = [page(line) for line in lines]
    ny = len(v)
    ring = lambda g: np.concatenate([g[0], g[1:, -1], g[-1, -2::-1], g[-2:0:-1, 0]])  # noqa: E731
    edge = [ring(g) for g in pages]
    return np.concatenate([pages[0].reshape(-1, 3), pages[-1].reshape(-1, 3)] + edge), 2 * NX + 2 * ny - 4


def block_faces(side):
    """(top quads, bottom quads, edge quads, texture coordinates per point) of block_mesh, all
    facing outwards. On the edges the second coordinate runs through the pile (0 top .. 1 bottom)."""
    v = rows(NY_REST)
    ny, m, off = len(v), 2 * NX + 2 * len(v) - 4, 2 * len(v) * NX
    at = lambda i, k: i * NX + k  # noqa: E731
    top = [(at(i, k), at(i, k + 1), at(i + 1, k + 1), at(i + 1, k)) for i in range(ny - 1) for k in range(NX - 1)]
    bottom = [tuple(ny * NX + x for x in q[::-1]) for q in top]
    edge = [(off + r * m + k, off + (r + 1) * m + k, off + (r + 1) * m + (k + 1) % m, off + r * m + (k + 1) % m)
            for r in range(BLOCK_ROWS - 1) for k in range(m)]
    if side == 'L':                                       # its pages run the other way: turn every face round
        top, bottom, edge = ([q[::-1] for q in part] for part in (top, bottom, edge))
    page = sheet_uvs(NY_REST)
    if side == 'L':
        page = np.c_[1.0 - page[:, 0], page[:, 1]]
    uv = [page, page] + [np.c_[np.linspace(0, 4, m), np.full(m, r / (BLOCK_ROWS - 1))] for r in range(BLOCK_ROWS)]
    return top, bottom, edge, np.concatenate(uv)


HINGE_N = 28


def hinge_strip(side):
    """(HINGE_N, 2): the end paper from the crest down to the board, under the lowest page, so there
    is no hole beside a thin half."""
    h = _thick(THETA_OPEN if COVER_THETA is None else COVER_THETA, TURNED)
    a = dict(h[side])
    a['drape'] = max(0.30, 0.7 * a['drape'])             # steeper than the pages: it stays under them
    p, ang = _thick_leaf(side, a['height'], half={side: a})
    x, z = integrate(ang, S, p)
    reach = np.linspace(0.0, min(0.95, a['drape'] + 0.02), HINGE_N)
    line = np.stack([np.interp(reach, S, x), np.interp(reach, S, z)], axis=1)
    return line + a['up'] * 0.0006


def end_paper(front):
    """Corners of the paper glued to the inside of a thick book's cover board, in the board's own frame
    (x from its spine edge). A narrow border of the cover stays free round it."""
    gap = 0.012 if SOFT else 0.03
    z = -0.0006 if front else TB + 0.0006
    y = HC / 2 - gap
    return np.array([(0.0, -y, z), (WC - gap, -y, z), (WC - gap, y, z), (0.0, y, z)])


def thick_back(n=40):
    """(n, 2): the backs of the pages from the right half's lowest seam over the crest to the left
    half's lowest one."""
    h = _thick(THETA_OPEN if COVER_THETA is None else COVER_THETA, TURNED)
    ends = [h[side]['top'] + h[side]['down'] * h[side]['height'] for side in 'RL']
    pts = np.array([ends[0], (h['R']['top'] + h['L']['top']) / 2, ends[1]])
    if OPEN_B < 0.5 and abs(pts[0] - pts[1]).sum() < 1e-6:
        pts[0] = pts[0] - (0.0, 1e-6)
    at = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    t = np.linspace(0.0, at[-1], n)
    return np.c_[np.interp(t, at, pts[:, 0]), np.interp(t, at, pts[:, 1])]


def binding(j):
    """Binding point (seam) of sheet j (0 = bottom, next to the back board). Closed book: a
    column at the back of the text block. As the book opens the spine rolls into the hump
    between the covers, carrying every seam to its spot on the hump."""
    if BK > 0.0:
        return _thick_leaf('R', (N_SHEETS - 1 - j - _LAYOUT + 0.5) * PITCH)[0]
    closed = closed_binding(j)
    if OPEN_B <= 0.0:
        return closed
    return closed + (open_seam(N_SHEETS - 1 - j) - closed) * OPEN_B


def core_seam(j):
    """The top of the block's back between the covers (the filler under the seams), now."""
    closed = closed_binding(j)
    if OPEN_B <= 0.0:
        return closed
    return closed + (open_seam(N_SHEETS - 1 - j, TURNED) - closed) * OPEN_B


def closed_binding(j):
    zhi = TB + T - GUTTER_DIP
    # bound edges at least one sheet thickness apart (thin books: the gutter dip gives way)
    step = max((zhi - TB - 0.004) / N_SHEETS, 1.06 * SHEET_T)
    zlo = max(TB + 0.0003, zhi - N_SHEETS * step)
    step = (zhi - zlo) / N_SHEETS
    return np.array([0.0, zlo + (j + 0.5) * step])


BSTEP = (T - GUTTER_DIP - 0.004) / N_SHEETS
UP_LEFT = np.array([0.5, 0.866])     # each turned page binds just above the one turned before it


def binding_left(layer):
    """Seam of the sheet that landed on the left as `layer` (0 = first turned): the same seam -
    a page turns about its own seam.
    While the spine rolls (the book closing or opening with pages on the left), the turned pages'
    seams swing over the spine's crest like a hinge, then settle into the closed spine: moved in
    straight lines they slid through each other (on the hump the last page turned is sewn highest,
    in the closed book the first one is)."""
    if BK > 0.0:
        return _thick_leaf('L', (_LAYOUT - layer - 0.5) * PITCH)[0]
    j = N_SHEETS - 1 - layer
    if OPEN_B <= 0.0 or OPEN_B >= 1.0:
        return binding(j)
    closed = closed_binding(j)
    # swing over the crest like a hinge (a turn keeps the seams' spacing), then settle into the
    # closed spine
    crest = _hump_pieces(_LAYOUT)[0][-1]
    phi = (1.0 - OPEN_B) * math.pi
    c, s_ = math.cos(phi), math.sin(phi)
    r = open_seam(layer) - crest
    swung = crest + np.array([c * r[0] + s_ * r[1], -s_ * r[0] + c * r[1]])
    w = 1.0 - OPEN_B
    w = w * w * (3 - 2 * w)
    return swung + (closed - swung) * w


CURVE = 0.0        # page "pillow": 0 = flat pages; ~0.15 gentle, ~0.26 strong (radians at the spine)
OPEN_W = 1.0       # how far the pages have relaxed into their curve (0 = closed book, pages flat)
PAGE_SHAPES = {'flat': 0.0, 'curved': 0.15, 'very curved': 0.26}


def pillow(s=S):
    """Extra angle that makes a resting page rise out of the spine and come back down at the
    fore-edge (cos: + near the spine, - near the edge; its height gain over the page is ~0)."""
    return CURVE * OPEN_W * SHEET_W * np.cos(np.pi * np.asarray(s) / W)


SHEET_W = 1.0      # curve of the sheet being computed (0 = flat, 1 = full curve); see curve_weights


def curve_weights(progress):
    """How curved each sheet is, from every sheet's turn progress (0 = right, 1 = left).

    Only the two pages you can see are curved; every page under them is flat:
      * a page curves while the page before it turns away (it is being revealed) or while it
        turns itself - so the first spread, just opened, is still flat;
      * it goes flat again while the next page lands on top of it;
      * the last page goes flat as it lands, as the first page started flat (nothing is left on
        the right to make a spread with, so it lies like a page under the stack).
    w[k] = max(p[k-1], p[k]) * (1 - p[k+1]), with p[n] = p[n-1] for the last page."""
    p = [float(x) for x in progress]
    n = len(p)
    out = []
    for k in range(n):
        before = p[k - 1] if k > 0 else 0.0
        after = p[k + 1] if k + 1 < n else p[k]
        out.append(max(before, p[k]) * (1.0 - after))
    return out


def set_opening(theta):
    """Pages are pressed flat while the book is closed and relax into their curve as the cover
    lifts off them: flat at 0, fully curved once the cover is 45% open. (Checked: at every cover
    angle the curved pages stay below the cover.)"""
    global OPEN_W, OPEN_B, COVER_THETA
    COVER_THETA = float(theta)
    f = min(1.0, max(0.0, (float(theta) / THETA_OPEN) / 0.45))
    OPEN_W = f * f * (3.0 - 2.0 * f)
    OPEN_B = _spine_roll(theta)
    return OPEN_W


def flat_right(j):
    return TB + BK * (1.0 - SPLIT) + (j + 0.5) * PITCH


def right_rest_angle(j, s=S):
    """Tangent angle along a resting right-hand sheet: rises out of the gutter, then flat."""
    if BK > 0.0:
        return _thick_leaf('R', (N_SHEETS - 1 - j - _LAYOUT + 0.5) * PITCH, s, pillow(s))[1]
    p = binding(j)
    rise = flat_right(j) - p[1]
    arch = pillow(s)
    g = lambda d: integrate(d * profile(s, LR) + arch, s)[1][-1] - rise
    d = bisect(g, -0.5, 1.2)
    return d * profile(s, LR) + arch


def left_line(layer):
    """Support line for a sheet landed on the left: (point, direction, normal). The turned pages
    lie on the front cover wherever it is, so they go with it when the book closes (and rise with
    it when it opens at a page). Open cover: flat on the table."""
    th = THETA_OPEN if COVER_THETA is None else COVER_THETA
    d = rot(th, (1.0, 0.0))                    # along the board, away from the spine
    nrm = rot(th, (0.0, -1.0))                 # inner-face normal (away from the board, into the book)
    off = (layer + 0.5) * PITCH + 0.0012 * min(1.0, th / THETA_OPEN)   # closed: no room to spare
    return cover_pivot(th) + nrm * off, d, nrm


def left_rest_angle(j, layer, s=S):
    if BK > 0.0:
        return _thick_leaf('L', (_LAYOUT - layer - 0.5) * PITCH, s, pillow(s))[1]
    p = binding_left(layer)
    q, d, nrm = left_line(layer)
    final = math.atan2(d[1], d[0]) % (2 * math.pi)

    arch = pillow(s)
    k0 = int(np.searchsorted(s, LL))

    def g(gam):
        a = final - gam * profile(s, LL) - arch
        x, z = integrate(a, s, p)
        pts = np.stack([x[k0:], z[k0:]], axis=1)
        # lowest point of the page beyond the gutter curve sits exactly on its support (a flat
        # page: everywhere beyond LL; a curved page: its fore-edge, the arch floats above)
        return float(np.min((pts - q) @ nrm))
    gam = bisect(lambda gm: g(gm), -2.0, 2.5)
    return final - gam * profile(s, LL) - arch


# ---- the turn -----------------------------------------------------------------------------
# root: how far the sheet has rotated from its right-hand shape to its left-hand shape
E = pchip([0.0, 0.14, 0.24, 0.50, 0.74, 0.88, 1.0],
          [0.0, 0.0, 0.05, 0.50, 0.93, 1.0, 1.0])
# bend: extra angle at the outer edge; + = outer edge leads (lift), - = trails (air drag, landing)
B = pchip([0.0, 0.07, 0.17, 0.30, 0.42, 0.52, 0.62, 0.72, 0.84, 0.94, 1.0],
          [0.0, 0.30, 0.95, 1.00, 0.90, 0.50, 0.0, -0.42, -0.36, -0.07, 0.0])
LEAD = 0.16        # how far the top outer corner trails the bottom outer corner
SIG = 1.4          # how much the bend is concentrated at the outer edge (higher = only the edge)

TURN_STYLES = {
    # V9: lift the leading corner, carry the curl across, and let the sheet settle.
    'cinematic': dict(E=ease, B=lambda t: .62 * cinematic_bend(ease(t)), LEAD=CINEMATIC_LAG, SIG=1.0),
    # the original: the page lifts and swings over in one smooth arc
    'natural': dict(E=E, B=B, LEAD=0.16, SIG=1.4),
    # like a hand-made After Effects turn: the bottom corner peels up slowly, the page whips over
    # quickly, then lands with its corner still curled and relaxes
    'corner peel': dict(
        E=pchip([0.0, 0.40, 0.52, 0.58, 0.64, 0.71, 0.80, 1.0],
                [0.0, 0.02, 0.10, 0.30, 0.62, 0.92, 1.0, 1.0]),
        B=pchip([0.0, 0.15, 0.32, 0.48, 0.56, 0.64, 0.72, 0.84, 0.94, 1.0],
                [0.0, 0.45, 1.05, 1.45, 1.10, 0.10, -0.50, -0.28, -0.06, 0.0]),
        LEAD=0.45, SIG=2.6),
    # quick and light: little lift, almost no bend - for fast flips through many pages
    'quick': dict(
        E=pchip([0.0, 0.08, 0.50, 0.90, 1.0], [0.0, 0.03, 0.50, 0.98, 1.0]),
        B=pchip([0.0, 0.15, 0.40, 0.65, 0.85, 1.0], [0.0, 0.35, 0.40, -0.25, -0.08, 0.0]),
        LEAD=0.10, SIG=1.6),
    # pushed by a hand (as Arthur Morgan turns his journal's pages): the fingers lift the edge, the
    # page stands up straight (no twist), the palm pushes it over from behind so its edge trails
    'pushed': dict(
        E=pchip([0.0, 0.10, 0.22, 0.50, 0.76, 0.90, 1.0], [0.0, 0.02, 0.10, 0.50, 0.90, 1.0, 1.0]),
        B=pchip([0.0, 0.10, 0.24, 0.40, 0.55, 0.70, 0.86, 1.0], [0.0, 0.30, 0.30, 0.0, -0.28, -0.28, -0.08, 0.0]),
        LEAD=0.03, SIG=1.4),
}


def turning_angles(aR, aL, u, v):
    """Angle function for each row v (0 = bottom edge .. 1 = top edge) at turn progress u.

    Every point runs on its own clock: the binding edge (s = 0) and the whole bottom edge run
    on the sheet's clock, while points further out towards the top edge run a little behind,
    so the bottom outer corner (where the hand grabs) leads and the top outer corner trails.
    The binding never twists, and every point reaches the rest shape at u = 1."""
    sig = (S / W) ** SIG
    rows = []
    for vv in v:
        lag = LEAD * vv * (S / W) ** 0.8
        ue = np.clip((u - lag) / (1.0 - lag), 0.0, 1.0)
        e = E(ue)
        rows.append((1 - e) * aR + e * aL + B(ue) * sig)
    return np.array(rows)


def rows(n_mid):
    """Row positions v (0 = bottom edge .. 1 = top edge): dense bands at the head and tail so
    the rounded fore-edge corners are cut cleanly, n_mid rows in between."""
    phi = np.linspace(0.0, math.pi / 2, 7)
    d = RC * (1.0 - np.cos(phi)) / H
    mid = np.linspace(RC / H, 1.0 - RC / H, n_mid + 2)[1:-1]
    return np.concatenate([d, mid, (1.0 - d)[::-1]])


def smax(v):
    """Width of the sheet along row v: the fore-edge corners are rounded with radius RC."""
    d = min(v, 1.0 - v) * H
    if d >= RC:
        return W
    return W - RC + math.sqrt(max(0.0, RC * RC - (RC - d) ** 2))


def sheet_grid(j, state, layer_left=0, u=0.0, ny=NY, curve=1.0):
    """Mid-surface vertices (rows, NX, 3) of sheet j, cut to the page outline.
    state: 'right', 'left', or 'turn' (with progress u and landing layer).
    curve: how much of the page-shape curve this sheet has (see curve_weights)."""
    global SHEET_W
    saved, SHEET_W = SHEET_W, float(curve)
    try:
        return _sheet_grid(j, state, layer_left, u, ny)
    finally:
        SHEET_W = saved


def _sheet_grid(j, state, layer_left, u, ny):
    v = rows(ny)
    ny = len(v)
    p = binding(j)
    aR = right_rest_angle(j)
    if state == 'left':
        p = binding_left(layer_left)
    elif state == 'turn':
        w = float(E(u))
        q = binding_left(layer_left)
        p = (1 - w) * p + w * q
    if state == 'right':
        A = np.repeat(aR[None, :], ny, 0)
    else:
        aL = left_rest_angle(j, layer_left)
        if state == 'left':
            A = np.repeat(aL[None, :], ny, 0)
        else:
            A = turning_angles(aR, aL, u, v)
    out = np.zeros((ny, NX, 3))
    for i in range(ny):
        x, z = integrate(A[i], S, p)
        s2 = S * smax(v[i]) / W                  # same paper, trimmed at the rounded corners
        out[i, :, 0] = np.interp(s2, S, x)
        out[i, :, 2] = np.interp(s2, S, z)
        out[i, :, 1] = -H / 2 + v[i] * H
    return out


# ---- spine leather ----------------------------------------------------------------------
def bezier(p0, p1, p2, p3, n=40):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def _arclen(c):
    return float(np.sum(np.linalg.norm(np.diff(c, axis=0), axis=1)))


def spine_curve(theta, n=40):
    """Outer surface of the spine leather from the back board to the front board.
    The back stays rounded (hollow back); opening the cover creases the leather at the joint."""
    a = np.array([XB, 0.0])
    b = cover_pivot(theta) + rot(theta, (0.0, TB))
    k = 4 / 3 * SPINE_BULGE * (1.0 - 0.6 * min(1.0, theta / math.pi))   # draws in as the cover opens
    closed_a, closed_b = a + np.array([-k, 0.0]), b + np.array([-k, 0.0])
    # open: the leather arches up between the two covers, under the seams (the bent hinge)
    ch = 4.0 / 3.0 * (spine_hump_height() + TB - 0.0015)
    if BK > 0.0:                       # a wide spine lies on the table; the pages arch up from it
        ch = 4.0 / 3.0 * (TB + 0.006)
    open_a, open_b = a + np.array([0.0, ch]), b + np.array([0.0, ch])
    f = _spine_roll(theta)
    return bezier(a, closed_a + (open_a - closed_a) * f, closed_b + (open_b - closed_b) * f, b, n)


def _spine_roll(theta):
    f = min(1.0, max(0.0, (float(theta) / THETA_OPEN - 0.45) / 0.55))
    return f * f * (3.0 - 2.0 * f)


SPINE_LEN = _arclen(bezier(np.array([XB, 0.0]), np.array([XB - 4 / 3 * SPINE_BULGE, 0.0]),
                           np.array([XB - 4 / 3 * SPINE_BULGE, 2 * TB + T]), np.array([XB, 2 * TB + T])))


# ---- reconfigure for a template ------------------------------------------------------------
def cover_of(book):
    """(board width, board height) in page widths when the book has its own cover size, else None
    (then the cover follows the page: 1.08 wide, 0.17 taller)."""
    cm, page = (book or {}).get('cover_size_cm'), (book or {}).get('page_size_cm')
    try:
        return (float(cm[0]) / float(page[0]), float(cm[1]) / float(page[0])) if cm and page else None
    except (TypeError, ValueError, IndexError, ZeroDivisionError):
        return None


MAX_BLOCK = 0.15                   # thickest pile of turning sheets, in page widths (checked: no page touches another)
BOARD_MM, PAPER_MM = 4.2, 0.45     # the Leather Journal: cover board and one sheet of paper (15 cm page)


def book_dims(book):
    """configure() arguments for a book's own sizes: cover board, board and paper thickness.
    Thicknesses are kept in mm and turned into page widths with the page's real width."""
    book = book or {}
    try:
        page_cm = float((book.get('page_size_cm') or [15.0])[0])
    except (TypeError, ValueError, IndexError):
        page_cm = 15.0
    board = float(book.get('board_mm') or BOARD_MM)
    paper = min(1.0, float(book.get('paper_mm') or PAPER_MM))       # thicker paper: pages touched in the turns
    pitch = paper / (10.0 * page_cm)
    # all the paper of a thick book: what the sheets do not fill is the still block (see BK)
    block = min(80.0, max(0.0, float(book.get('block_mm') or 0.0))) / (10.0 * page_cm)
    return dict(cover=cover_of(book), board_t=board / (10.0 * page_cm), pitch=pitch,
                sheet_t=(0.74 if block > 0.0 else 0.8) * pitch,         # (they lean in a deep gutter: a little more room)
                block=block, soft=bool(book.get('soft_cover')))


def spine_width(book, sheets):
    """Width of the closed book's spine (page widths), round its curve: the shape a spine picture needs."""
    d = book_dims(book)
    top = 2 * d['board_t'] + max(d['block'], min(MAX_BLOCK, int(sheets) * d['pitch']))
    k = 4 / 3 * (SOFT_SPINE if d['soft'] else HARD_SPINE)[1]
    return _arclen(bezier(np.array([0.0, 0.0]), np.array([-k, 0.0]), np.array([-k, top]), np.array([0.0, top])))


HARD_SPINE, SOFT_SPINE = (-0.03, 0.03), (-0.006, 0.004)     # XB and SPINE_BULGE of the two kinds of cover


def min_cover(page_aspect, soft=False):
    """The smallest board (width, height) in page widths: it must still cover the pages (a soft
    cover is cut together with them, so it may be exactly as big)."""
    if soft:
        return W, float(page_aspect) * W
    return (W - HARD_SPINE[0] + 0.005, float(page_aspect) * W + 0.02)


def configure(page_count=None, page_aspect=None, pitch=None, sheet_t=None, page_shape=None, turn_style=None,
              cover=None, board_t=None, block=None, soft=False):
    """Set the book's sheet count and page shape, and recompute everything derived from them.
    cover: (board width, board height) in page widths; None = the default cover for the page.
    block: all the paper of a thick book in page widths (None = only the sheets).
    soft: a paper cover, flush with the pages."""
    global N_SHEETS, H, PITCH, SHEET_T, T, ZJ, THETA_OPEN, BETA, J, J_OPEN, SPINE_GAP, BSTEP, HC, WC, CURVE, E, B
    global LEAD, SIG, COVER_MARGIN, TB, BK, SOFT, XB, SPINE_BULGE, RC
    SOFT = bool(soft)
    XB, SPINE_BULGE = SOFT_SPINE if SOFT else HARD_SPINE
    RC = 0.004 if SOFT else 0.035                          # a paper book is cut square
    if page_shape is not None:
        CURVE = PAGE_SHAPES.get(str(page_shape), 0.0) if isinstance(page_shape, str) else float(page_shape)
    if turn_style is not None:
        st = TURN_STYLES.get(str(turn_style), TURN_STYLES['natural'])
        E, B, LEAD, SIG = st['E'], st['B'], st['LEAD'], st['SIG']
    if page_count:
        N_SHEETS = int(page_count)
    if page_aspect:
        H = float(page_aspect) * W
        WC, HC = 1.08, H + 0.17
    if cover:
        lo_w, lo_h = min_cover(H / W, SOFT)
        WC, HC = max(float(cover[0]), lo_w), max(float(cover[1]), lo_h)
        if SOFT:
            WC -= XB                                       # (the strip beside the pages' backs is the spine's)
    # the camera keeps the cover's overhang (whichever side sticks out more) in the picture
    COVER_MARGIN = max(XB + WC - W, (HC - H) / 2) + 0.005
    if board_t:
        TB = float(board_t)
    if pitch:
        PITCH = float(pitch)
    if sheet_t:
        SHEET_T = float(sheet_t)
    # a page block thicker than 15% of the page width lets the turning pages touch: very thick
    # books (many pages of thick paper) are kept to that
    if N_SHEETS * PITCH > MAX_BLOCK:
        SHEET_T *= MAX_BLOCK / (N_SHEETS * PITCH)
        PITCH = MAX_BLOCK / N_SHEETS
    T = N_SHEETS * PITCH
    BK = max(0.0, float(block or 0.0) - T)
    if BK < PITCH:                                         # the sheets are the whole book
        BK = 0.0
    ZJ = TB + T + BK
    J = np.array([XB, ZJ])
    SPINE_GAP = T + BK + 0.006
    J_OPEN = np.array([XB - SPINE_GAP, TB])
    THETA_OPEN, BETA = _open_angle()
    BSTEP = (T - GUTTER_DIP - 0.004) / N_SHEETS
    global COVER_THETA
    COVER_THETA = None


# ---- shared by the Blender render and the live preview -----------------------------------
COVER_MARGIN = 0.09        # cover overhang the camera keeps in frame (around the pages)


def solid_from_grid(mid, thick=None):
    """Top/bottom vertices (2 * rows * cols, 3) of a solid sheet from its mid-surface grid."""
    thick = SHEET_T if thick is None else thick
    dx = np.gradient(mid, axis=1)
    dy = np.gradient(mid, axis=0)
    nrm = np.cross(dx, dy)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True) + 1e-12
    top = mid + nrm * thick / 2
    bot = mid - nrm * thick / 2
    return np.concatenate([top.reshape(-1, 3), bot.reshape(-1, 3)])


def sheet_uvs(n_mid, nx=None):
    """UVs (rows * cols, 2) of the front face; the picture is trimmed where the paper is."""
    nx = NX if nx is None else nx
    vv = rows(n_mid)
    return np.array([(k / (nx - 1) * smax(v) / W, v) for v in vv for k in range(nx)], dtype=float)


_STATES = {}


def sheet_state(k, t, curve=1.0):
    """(mid-surface grid) of sheet k (0 = first sheet inside the cover) at turn progress t,
    with `curve` of the page-shape curve (see curve_weights), for the current TURNED count.
    Shapes are worked out with the seams laid out for whole numbers of turned pages and blended
    between the two nearest, so a page turning only costs its own shape plus a blend."""
    global _LAYOUT
    lo = int(math.floor(TURNED))
    hi = min(lo + 1, N_SHEETS)
    f = TURNED - lo
    out = None
    for n, w in ((lo, 1.0 - f), (hi, f)):
        if w <= 1e-9 and out is not None:
            continue
        if w <= 1e-9:
            continue
        key = (k, round(float(t), 5), round(float(curve), 5), n, round(OPEN_W, 6), round(OPEN_B, 6),
               N_SHEETS, H, PITCH, SHEET_T, CURVE, LEAD, SIG, id(E), id(B), round(float(THETA_OPEN), 6),
               BK, SPLIT, XB, RC, TB, None if (t <= 0.0 and not BK) or COVER_THETA is None else round(COVER_THETA, 6))
        if key not in _STATES:
            if len(_STATES) > 3000:
                _STATES.clear()
            saved, _LAYOUT = _LAYOUT, n
            try:
                _STATES[key] = _sheet_state_at(k, t, curve)
            finally:
                _LAYOUT = saved
        out = _STATES[key] * w if out is None else out + _STATES[key] * w
    return out


def _sheet_state_at(k, t, curve=1.0):
    j = N_SHEETS - 1 - k
    if t <= 0.0:
        return sheet_grid(j, 'right', ny=NY, curve=curve)
    if t >= 1.0:
        return sheet_grid(j, 'left', k, ny=NY, curve=curve)
    return sheet_grid(j, 'turn', k, float(t), ny=NY, curve=curve)


THETA_EASE = pchip([0.0, 0.25, 0.55, 0.80, 0.92, 1.0], [0.0, 0.10, 0.47, 0.88, 0.985, 1.0])


def cover_angle(opening):
    """Hinge angle of the front cover for opening progress 0..1."""
    return float(THETA_EASE(opening)) * THETA_OPEN


def pose_cover_angle(pose):
    if pose.get('opening_style') == 'cinematic':
        return (1.0 - pose['cover_angle'] / math.pi) * THETA_OPEN
    return cover_angle(float(pose['cover_progress']))


_TURN_PTS = {}


def turn_points():
    """Points of a page mid-turn (the real journal motion), for framing: the camera keeps the
    whole standing page in the picture, not just the flat book."""
    global OPEN_W
    key = (N_SHEETS, H, PITCH, CURVE, LEAD, SIG, BK)
    if key not in _TURN_PTS:
        global OPEN_B
        global _LAYOUT
        saved, OPEN_W = OPEN_W, 1.0
        saved_b, OPEN_B = OPEN_B, 1.0
        saved_l, _LAYOUT = _LAYOUT, 0.5
        global COVER_THETA
        saved_c, COVER_THETA = COVER_THETA, None
        saved_s = SPLIT
        set_split(0.5)                      # one framing, wherever the book is opened
        pts = []
        for u in np.linspace(0.1, 0.9, 17):
            g = sheet_grid(N_SHEETS - 1, 'turn', 0, float(u), ny=2)
            cols = sorted(set(list(range(0, g.shape[1], 6)) + [g.shape[1] - 1]))   # include the outer edge
            pts.append(g[:, cols].reshape(-1, 3))
        _TURN_PTS[key] = np.concatenate(pts)
        OPEN_W, OPEN_B, _LAYOUT = saved, saved_b, saved_l
        COVER_THETA = saved_c
        set_split(saved_s)
    return _TURN_PTS[key]


REF_PAGE_CM = (15.0, 21.48)     # the shipped Leather Journal's page: the camera frames this size


def real_size(book):
    """How big this book's page is compared with the Leather Journal's (by width), or None when
    the book has no real size set. A smaller book then looks smaller in the picture."""
    cm = (book or {}).get('page_size_cm')
    try:
        return float(cm[0]) / REF_PAGE_CM[0] if cm else None
    except (TypeError, ValueError, IndexError):
        return None


def camera(cam_settings, frac, aspect, real=None, cinematic=False, slide=True, smoothness=1.0):
    """The app's camera settings applied to this book: (position, right, up, forward, lens).
    Same controls as the classic book (presets, zoom, shift, slow moves). The framing keeps the
    open book AND the page standing up mid-turn inside the picture, aiming a little above the
    book so the rising page has room."""
    import camera_fit as cf
    c = cam_settings
    tilt, turn, roll, lens, zoom = c['tilt'], c['turn'], c['roll'], c['lens'], c['zoom']
    detail_scale = cf.closeup_lens_scale(zoom)
    a = frac * frac * (3 - 2 * frac)
    move = c.get('move', 'none')
    if move == 'push':
        zoom *= 1.0 + 0.15 * a
    elif move == 'pull':
        zoom *= 1.15 - 0.15 * a
    elif move == 'drift':
        turn += -5.0 + 10.0 * a
    top = ZJ
    corners = cf.book_points(W, H, COVER_MARGIN, top)[:cf.BOOK_CORNERS]
    pts = np.concatenate([corners, turn_points()])
    if cinematic:
        envelope = cf.opening_points(W, WC + SPINE_GAP, HC, (ZJ + TB) / 2, TB, slide, smoothness)
        pts = np.concatenate((pts, envelope))
    # Centre the open book and the standing page together in the picture, then fit them with a
    # margin all round: no cut-off page tip, no wasted empty band under the book.
    base = np.array([0.0, 0.0, top])
    th = cf.SENSOR / 2 / lens
    tv = th / aspect
    for _ in range(5):
        dist = cf.fit_distance(pts, tilt, turn, roll, lens, aspect, base, fill=0.86)
        cam, r, u, f = cf.pose(tilt, turn, roll, dist, base)
        x, y, _d = cf.project(pts, cam, r, u, f, lens, aspect)
        xs, ys = (x.max() + x.min()) / 2, (y.max() + y.min()) / 2
        base = base + (r * xs * th + u * ys * tv) * dist
    if real:
        # Real size: frame the Leather Journal's size (and shape) instead of this book, so a smaller
        # book looks smaller. A bigger book is still kept whole in the picture.
        ref_h = REF_PAGE_CM[1] / REF_PAGE_CM[0]
        k = np.array([1.0, ref_h / H, 1.0]) / float(real)
        dist = max(dist, cf.fit_distance(base + (pts - base) * k, tilt, turn, roll, lens, aspect, base, fill=0.86))
    if c.get('zoom_mode', 'lens') == 'closer':
        # the camera walks closer: stronger 3D, the near end of the book looks bigger (before 0.10.2)
        dist /= zoom / detail_scale
        lens *= detail_scale
    else:
        # zoom like a real camera lens: the camera stays where it is and the lens gets longer, so
        # zooming in never changes how the book looks, only how big it is
        lens = lens * zoom
    target = base + np.array([c.get('shift_x', 0.0) * (W + COVER_MARGIN),
                              c.get('shift_y', 0.0) * (H / 2 + COVER_MARGIN), 0.0])
    cam, r, u, f = cf.pose(tilt, turn, roll, dist, target)
    return cam, r, u, f, lens


# ------------------------------------------------------------------ the journal's strap
# One flexible strip of leather, as on Arthur Morgan's journal (measured in the game's pictures):
# from the back cover round the fore-edge, under a small loop (the keeper) and about two thirds
# of the way over the front cover. Its length never changes; only its bending does.
STRAP_W = 0.14            # width (page widths)
STRAP_T = 0.012           # leather thickness
STRAP_REACH = 0.66        # how far it reaches in over the front cover (share of the cover's width)
STRAP_UP = 0.063          # its middle above the cover's middle (share of the cover's height)
STRAP_CUT = 0.28          # its end is cut at a slant: one corner this much shorter (strap widths)
STRAP_N = 72              # points along it
KEEPER_AT = 0.72          # the keeper's middle (share of the cover's width, from the spine)
KEEPER_W = 0.06           # ...and its width
STRAP_GRIP = 0.20         # where the fingers take it: between the keeper and the fore-edge (cover widths in)
STRAP_SLID = 0.55         # undone by this much it has slid out of the keeper; then it falls open


def _ease(x):
    x = min(1.0, max(0.0, float(x)))
    return x * x * (3 - 2 * x)


def strap_dims():
    """(x where it starts, z where it starts, z over the closed cover, length over the cover)."""
    top = cover_pivot(0.0)[1] + TB + STRAP_T / 2 + 0.0015
    return XB + WC + STRAP_T / 2 + 0.002, STRAP_T / 2 + 0.001, float(top), STRAP_REACH * WC


def _strap_fine(u, hang=False, n=1600):
    """(arc length, x, z, heading) finely along the strap's middle, undone by u (0 = fastened,
    1 = open). First it slides out of the keeper and bows out past the fore-edge, then its end
    lifts off the cover and falls over to the right: flat on the table, or hanging down (hang)
    when the book is held up."""
    ax, z0, top, L = strap_dims()
    h = top - z0
    total = h + L
    s = np.linspace(0.0, total, n)
    slide = (L - (1 - KEEPER_AT) * WC + KEEPER_W / 2 + 0.03) * _ease(u / STRAP_SLID)
    loop = h + slide                                    # the part that bows out, from z0 up to the cover
    half = math.pi * h / 2
    if loop <= half:                                    # a shallow bow: an arc over the height h
        lo, hi = 0.0, math.pi / 2
        for _ in range(40):
            a = (lo + hi) / 2
            if math.sin(a) * loop > h * a:              # too much leather for this arc: bow more
                lo = a
            else:
                hi = a
        a = (lo + hi) / 2
        head = np.where(s < loop, (math.pi / 2 - a) + 2 * a * s / loop, math.pi)
    else:                                               # out, round and back
        head = math.pi * np.clip((s - (loop - half) / 2) / half, 0.0, 1.0)
    fall = _ease((u - 0.5) / 0.5)
    if fall > 0:
        rest = np.zeros(n)
        if hang:
            t = np.clip(s / 0.45, 0.0, 1.0)
            rest = -math.radians(72) * t * t * (3 - 2 * t)
        head = head * (1 - fall) + rest * fall
    mid = (head[1:] + head[:-1]) / 2
    ds = s[1] - s[0]
    x = ax + np.concatenate([[0.0], np.cumsum(np.cos(mid))]) * ds
    z = z0 + np.concatenate([[0.0], np.cumsum(np.sin(mid))]) * ds
    return s, x, z, head


def strap_grip(u, hang=False):
    """Where the fingers hold it: (point, direction from the back cover to its end, outer face)."""
    s, x, z, head = _strap_fine(u, hang)
    at = strap_dims()[2] - strap_dims()[1] + STRAP_GRIP * WC
    p = np.array((np.interp(at, s, x), STRAP_UP * HC, np.interp(at, s, z)))
    a = float(np.interp(at, s, head))
    return p, np.array((math.cos(a), 0.0, math.sin(a))), np.array((math.sin(a), 0.0, -math.cos(a)))


def strap_lift(u):
    """How far the held part has turned up from the cover (radians)."""
    s, _x, _z, head = _strap_fine(u)
    at = strap_dims()[2] - strap_dims()[1] + STRAP_GRIP * WC
    return min(math.pi, max(0.0, math.pi - float(np.interp(at, s, head))))


def _strip(rows_lo, rows_hi, n_out, t, side=(0.0, 1.0, 0.0)):
    """A solid strip from its middle line's two long edges (N x 3 each), its outward normals and
    its thickness: (points, normals). Every face has its own points, so its edges stay crisp."""
    o, n = n_out * t / 2, len(rows_lo)
    side = np.tile(side, (n, 1))                                 # from the lo edge to the hi edge
    pts = [rows_lo + o, rows_hi + o, rows_lo - o, rows_hi - o,               # outer face, inner face
           rows_lo - o, rows_lo + o, rows_hi + o, rows_hi - o]               # the two long edges
    nrm = [n_out, n_out, -n_out, -n_out, -side, -side, side, side]
    ends = []
    for k, sign in ((0, -1.0), (n - 1, 1.0)):
        ends += [pts[0][k], pts[1][k], pts[3][k], pts[2][k]]
        other = 1 if k == 0 else n - 2
        d = rows_lo[k] - rows_lo[other]
        nrm.append(np.tile(d / (np.linalg.norm(d) + 1e-12), (4, 1)))
    return np.concatenate(pts + [np.array(ends)]), np.concatenate(nrm)


def strip_faces(n):
    """(quads, texture coordinates per point) of a _strip with n rows; s runs along it, t across."""
    quads = []
    for k in range(n - 1):
        quads += [(k, k + 1, n + k + 1, n + k), (3 * n + k, 3 * n + k + 1, 2 * n + k + 1, 2 * n + k),
                  (4 * n + k, 4 * n + k + 1, 5 * n + k + 1, 5 * n + k),
                  (6 * n + k, 6 * n + k + 1, 7 * n + k + 1, 7 * n + k)]
    e = 8 * n
    quads += [(e, e + 1, e + 2, e + 3), (e + 7, e + 6, e + 5, e + 4)]
    s = np.linspace(0, 1, n)
    t = (0.0, 1.0, 0.0, 1.0, 0.0, 0.02, 0.98, 1.0)
    uv = [np.c_[s, np.full(n, v)] for v in t]
    uv += [np.array([(v, w) for w in (0.0, 1.0, 1.0, 0.0)]) for v in (0.0, 1.0)]
    return quads, np.concatenate(uv)


def strap_mesh(u, hang=False):
    """(points, normals) of the strap undone by u, in the book's space (STRAP_N rows)."""
    s, x, z, head = _strap_fine(u, hang)
    total = s[-1]
    a = np.linspace(0.0, total, STRAP_N)
    end = np.clip((a - (total - 2 * STRAP_W)) / (2 * STRAP_W), 0.0, 1.0)
    b = a - STRAP_CUT * STRAP_W * end * end * (3 - 2 * end)          # the upper corner is cut shorter
    y = STRAP_UP * HC
    line = lambda q, yy: np.c_[np.interp(q, s, x), np.full(len(q), yy), np.interp(q, s, z)]  # noqa: E731
    h = np.interp(a, s, head)
    return _strip(line(b, y + STRAP_W / 2), line(a, y - STRAP_W / 2),
                  np.c_[np.sin(h), np.zeros(len(h)), -np.cos(h)], STRAP_T, side=(0.0, -1.0, 0.0))


KEEPER_N = 25


def keeper_mesh():
    """(points, normals) of the keeper, the loop on the front cover the strap goes through, in the
    front board's own space (KEEPER_N rows across the strap)."""
    w = STRAP_W / 2
    gap = STRAP_T + 0.0015 + 0.003                                   # clear over the strap
    t = 0.008
    ys = np.array([-w - 0.036, -w - 0.016, -w - 0.006, -w + 0.004, 0.0, w - 0.004, w + 0.006, w + 0.016, w + 0.036])
    zs = np.array([0.0, 0.0, 0.35 * gap, gap, gap + 0.002, gap, 0.35 * gap, 0.0, 0.0]) + t / 2
    q = np.linspace(0, len(ys) - 1, KEEPER_N)
    k = np.arange(len(ys))
    yy, zz = np.interp(q, k, ys), np.interp(q, k, zs)
    d = np.c_[np.gradient(yy), np.gradient(zz)]
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    n_out = np.c_[np.zeros(KEEPER_N), -d[:, 1], d[:, 0]]
    x, yc = KEEPER_AT * WC, STRAP_UP * HC
    row = lambda xx: np.c_[np.full(KEEPER_N, xx), yc + yy, TB + zz]  # noqa: E731
    return _strip(row(x + KEEPER_W / 2), row(x - KEEPER_W / 2), n_out, t, side=(-1.0, 0.0, 0.0))


def strap_u_at(f, c_start, fps, starts_closed):
    """How far the strap is undone at frame f (0 fastened .. 1 open): in the second before the cover
    starts to open, or in whatever time there is when the video opens the book sooner."""
    if not starts_closed:
        return 1.0
    end = c_start - min(round(0.45 * fps), int(0.3 * c_start))
    begin = max(0, end - round(1.0 * fps))
    return min(1.0, max(0.0, (f - begin) / max(1, end - begin)))
