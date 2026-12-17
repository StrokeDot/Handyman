"""Camera placement shared by the Blender scene and the app's live framing preview.

Pure numpy. The camera looks at the book from any tilt / turn / roll, and its distance is
found automatically so the whole book (including a page rising mid-turn) fits in frame.
"""
import math
from functools import lru_cache
import numpy as np

from page_curl import sheet_vertices

SENSOR = 36.0  # mm, Blender's default sensor width (horizontal for landscape frames)
MAX_ZOOM_PERCENT = 500
_DOLLY_ZOOM_LIMIT = 2.5


def closeup_lens_scale(zoom):
    """Past the original dolly stop, magnify through the lens instead of moving into the book."""
    return max(1.0, zoom / _DOLLY_ZOOM_LIMIT)

PRESETS = {
    'Eye level (reading at a desk)': dict(tilt=50, turn=0, roll=0, lens=35),
    'Top-down (like a game journal)': dict(tilt=89, turn=0, roll=0, lens=50),
    # from the reader's own eyes, as Arthur Morgan sees his journal: nearly straight down, the
    # book's near edge a little wider than its far edge, the hands coming in from below
    'First person (like Arthur Morgan)': dict(tilt=78, turn=0, roll=0, lens=35),
    'Angled': dict(tilt=60, turn=0, roll=0, lens=50),
    'Low angle': dict(tilt=32, turn=0, roll=0, lens=35),
}
MOVES = {'Still': 'none', 'Slow push-in': 'push', 'Slow pull-out': 'pull', 'Slow drift sideways': 'drift'}


BOOK_CORNERS = 8  # the first 8 book_points are the book itself; the rest are a rising page


def book_points(page_w, page_h, margin, top, cinematic=False):
    """Points the camera keeps in view: the open book's 8 corners, then a page rising mid-turn."""
    hx, hy = page_w + margin, page_h / 2 + margin
    pts = [(x, y, z) for x in (-hx, hx) for y in (-hy, hy) for z in (0.0, top)]
    times = np.linspace(.1, .9, 9) if cinematic else (0.45, 0.6, 0.75)
    for p in times:
        pts.extend(sheet_vertices(p, page_w, page_h, 9, 5, top, top, cinematic=cinematic).tolist())
    return np.array(pts, dtype=float)


@lru_cache(maxsize=64)
def opening_points(page_w, cover_w, cover_h, hinge, thickness, slide, smoothness):
    """A fixed framing envelope for the tilting boards throughout the opening."""
    from scene import cinematic_book_pose, cinematic_opening

    def axes(rx, ry, rz):
        x, y, z = np.radians((rx, ry, rz))
        cx, cy, cz = np.cos((x, y, z))
        sx, sy, sz = np.sin((x, y, z))
        return np.array(((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
                         (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
                         (-sy, cy * sx, cy * cx)))

    left = np.array([(x, y, z) for x in (-cover_w, 0) for y in (-cover_h / 2, cover_h / 2)
                     for z in (0, thickness)])
    right = left * (-1, 1, 1)
    points = []
    for progress in np.linspace(0, 1, 41):
        lift = cinematic_opening(progress, smoothness)
        angle = math.pi * (1 - lift)
        cover_rotation = axes(0, math.degrees(angle), 0)
        pivot = np.array((0, 0, hinge))
        front = (left - pivot) @ cover_rotation.T + pivot
        offset, rotation = cinematic_book_pose(progress, page_w)
        frame = np.concatenate((front, right))
        if slide:
            frame[:, 0] -= cover_w * (1 - lift) / 2
        points.append(frame @ axes(*rotation).T + offset)
    return np.concatenate(points)


def pose(tilt, turn, roll, dist, target):
    """Camera position and axes (right, up, forward) for the given angles in degrees.

    Tilt is the elevation: negative looks up from below the book, positive looks down. It is
    clamped just short of the poles so the up-vector stays well defined; everything in between
    (including directly behind and underneath) is reachable.
    """
    el = math.radians(max(-89.5, min(tilt, 89.5)))
    az, rl = math.radians(turn), math.radians(roll)
    target = np.asarray(target, dtype=float)
    offset = np.array([math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el)])
    cam = target + dist * offset
    f = target - cam
    f /= np.linalg.norm(f)
    r = np.cross(f, [0.0, 0.0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    r, u = r * math.cos(rl) + u * math.sin(rl), -r * math.sin(rl) + u * math.cos(rl)
    return cam, r, u, f


def project(points, cam, r, u, f, lens, aspect):
    """Normalised screen coordinates: -1..1 across the frame width and height."""
    d = points - cam
    depth = d @ f
    th = SENSOR / 2 / lens
    tv = th / aspect
    return (d @ r) / depth / th, (d @ u) / depth / tv, depth


def fit_distance(points, tilt, turn, roll, lens, aspect, target, fill=0.9):
    """Smallest distance at which every point sits inside `fill` of the frame (between 0.3 and 200).

    Worked out directly: moving the camera back along its line of sight does not turn it, so a
    point p (relative to the target) projects to x = (p.r) / ((p.f + d) th); it is inside the frame
    from d >= |p.r| / (fill th) - p.f on (the same for y), and in front of the camera from
    d > 0.05 - p.f. The answer is the largest of those (the same as searching for it, at once)."""
    _cam, r, u, f = pose(tilt, turn, roll, 1.0, target)
    p = np.asarray(points, dtype=float) - np.asarray(target, dtype=float)
    th = SENSOR / 2 / lens
    tv = th / aspect
    pf = p @ f
    need = np.concatenate([np.abs(p @ r) / (fill * th) - pf, np.abs(p @ u) / (fill * tv) - pf, 0.05 - pf])
    return float(min(max(need.max(), 0.3), 200.0))


def shot(cam_settings, frac, base_target, book_w, book_h, points, aspect, cinematic=False):
    """Camera at a point of the video (frac 0..1), including the chosen slow move.

    Returns (position, right, up, forward, lens).
    """
    c = cam_settings
    tilt, turn, roll, lens, zoom = c['tilt'], c['turn'], c['roll'], c['lens'], c['zoom']
    detail_scale = closeup_lens_scale(zoom)
    zoom /= detail_scale
    a = frac * frac * (3 - 2 * frac)
    move = c.get('move', 'none')
    if move == 'push':
        zoom *= 1.0 + 0.15 * a
    elif move == 'pull':
        zoom *= 1.15 - 0.15 * a
    elif move == 'drift':
        turn += -5.0 + 10.0 * a
    # The book fills most of the frame; the tip of a rising page may briefly pass the top edge.
    dist = max(fit_distance(points[:BOOK_CORNERS], tilt, turn, roll, lens, aspect, base_target, fill=0.9),
               fit_distance(points, tilt, turn, roll, lens, aspect, base_target,
                            fill=.9 if cinematic else 1.25)) / zoom
    target = np.asarray(base_target, dtype=float) + np.array([c.get('shift_x', 0.0) * book_w / 2,
                                                              c.get('shift_y', 0.0) * book_h / 2, 0.0])
    cam, r, u, f = pose(tilt, turn, roll, dist, target)
    return cam, r, u, f, lens * detail_scale


def matrix_rows(cam, r, u, f):
    """4×4 world matrix for a Blender camera (it looks down its -Z, up is +Y)."""
    return [[r[i], u[i], -f[i], cam[i]] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]
