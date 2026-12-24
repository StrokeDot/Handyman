"""Live preview of a journal-engine book (OpenGL), drawn from journal_geom.

The final render (journal_scene.py) and this preview take every shape from the same
functions - sheets, cover hinge, spine, camera - so what you see while editing is the book
that gets rendered. Only the lighting and materials are simpler here.
"""
import math

import numpy as np

import cover_shape
import journal_geom as G

try:
    import OpenGL
    OpenGL.ERROR_CHECKING = False      # (checking every call roughly doubles each call's cost while drawing)
    from OpenGL import GL as gl
except Exception:  # the caller (live_view) already reports a missing OpenGL
    gl = None


def _faces(rows, cols):
    """Triangles of a rows x cols grid, plus the rim of the solid sheet (top + bottom layers)."""
    idx = lambda i, k: i * cols + k  # noqa: E731
    top = []
    for i in range(rows - 1):
        for k in range(cols - 1):
            a, b, c, d = idx(i, k), idx(i, k + 1), idx(i + 1, k + 1), idx(i + 1, k)
            top += [a, b, c, a, c, d]
    nv = rows * cols
    bottom = [nv + x for tri in zip(top[0::3], top[2::3], top[1::3]) for x in tri]   # reversed winding
    ring = ([idx(0, k) for k in range(cols)] + [idx(i, cols - 1) for i in range(1, rows)] +
            [idx(rows - 1, k) for k in range(cols - 2, -1, -1)] + [idx(i, 0) for i in range(rows - 2, 0, -1)])
    rim = []
    for m in range(len(ring)):
        a, b = ring[m], ring[(m + 1) % len(ring)]
        rim += [a, nv + a, nv + b, a, nv + b, b]
    return (np.array(top, np.uint32), np.array(bottom, np.uint32), np.array(rim, np.uint32))


def _normals(v, tris):
    n = np.zeros_like(v)
    t = tris.reshape(-1, 3)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    for c in range(3):
        np.add.at(n, t[:, c], fn)
    return (n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)).astype(np.float32)


class JournalPreview:
    """Holds cached meshes; draw() paints one frame with the current GL matrices."""

    def __init__(self, book, page_count, page_shape='flat', turn_style='natural'):
        G.configure(int(page_count or book.get('page_count') or 10), float(book.get('page_aspect', 1.4318)),
                    **G.book_dims(book),
                    page_shape=page_shape, turn_style=turn_style)
        self.rows = len(G.rows(G.NY))
        self.cols = G.NX
        self.top, self.bottom, self.rim = _faces(self.rows, self.cols)
        uv = G.sheet_uvs(G.NY).astype(np.float32)
        uv_back = uv.copy()
        uv_back[:, 0] = 1.0 - uv_back[:, 0]
        pad = np.zeros_like(uv)
        self.uv_front = np.concatenate([uv, pad]).astype(np.float32)
        self.uv_back = np.concatenate([pad, uv_back]).astype(np.float32)
        self._cache = {}
        # the boards' fore-edge corners are cut as round as the cover picture's own corners
        import templates
        self.corner = cover_shape.corner_radius(templates._texture_path(book, book.get('front_exterior_image')))
        if G.SOFT:
            self.corner = G.RC / G.WC                      # a paper cover is cut together with its pages
        self._lines = None                                 # the drawn page edges of a thick book
        self.edge_rgb = templates._edge_rgb(book)          # board edges in the cover's colour (or None)
        self.has_strap = templates.has_strap(book)
        self.end_papers = templates.end_papers(book)
        self.strap_u, self.strap_hangs = 0.0, False        # set by the live view before drawing
        # which winding faces outwards: the top face's first triangle against the sheet's up direction
        v = G.solid_from_grid(G.sheet_state(0, 0.0, 0.0))
        t = self.top[:3]
        n = np.cross(v[t[1]] - v[t[0]], v[t[2]] - v[t[0]])
        self.front_face = gl.GL_CCW if (gl is None or n[2] > 0) else gl.GL_CW

    # ------------------------------------------------------------------ meshes
    def sheet(self, k, t, curve=1.0):
        key = (k, round(float(t), 4), round(G.OPEN_W, 4), round(G.OPEN_B, 4), round(float(curve), 4),
               round(G.TURNED, 4), None if (t <= 0 and not G.BK) or G.COVER_THETA is None else round(G.COVER_THETA, 4), G.SPLIT,
               G.SHEET_T, G.TB)
        hit = self._cache.get(key)
        if hit is None:
            if len(self._cache) > 600:      # make room first: clearing after storing lost this sheet
                self._cache.clear()         # and stopped the drawing halfway (the book disappeared)
            v = G.solid_from_grid(G.sheet_state(k, t, curve)).astype(np.float32)
            n = _normals(v, np.concatenate([self.top, self.bottom]))
            hit = self._cache[key] = (v, n)
        return hit

    # ------------------------------------------------------------------ drawing
    def draw(self, pose, tex, leather_rgb, paper_rgb, own=None):
        """tex: {'front_ext','back_ext','front_in','back_in','spine', ('page', i) or 'paper_odd'/'paper_even'}.
        own: with the owner's hands, own_hands.book_now()'s answer plus the strap's (points, corners, uv)."""
        if own is not None:
            gl.glPushMatrix()
            try:
                self._draw(own[0], 0.0, pose, tex, leather_rgb, paper_rgb, own)
            finally:
                gl.glPopMatrix()
            return
        theta = G.pose_cover_angle(pose)
        G.set_split(pose.get('block_split', 0.0))
        prog = pose['sheet_progress']
        G.set_turned([float(p) for p in prog][:G.N_SHEETS])   # (a thick book's cover hinge follows it)
        G.set_opening(theta)          # pages flat while closed, curved once the cover lifts off them
        slide = float(pose.get('cover_slide', 0.0))
        gl.glPushMatrix()
        try:
            self._draw(theta, slide, pose, tex, leather_rgb, paper_rgb)
        finally:
            gl.glPopMatrix()

    def _draw(self, theta, slide, pose, tex, leather_rgb, paper_rgb, own=None):
        gl.glTranslatef(slide, 0, 0)
        self._board(G.XB, tex.get('back_in'), tex.get('back_ext'), leather_rgb)
        self._end_paper(False, G.XB, tex.get('paper_odd'), paper_rgb)
        gl.glPushMatrix()
        pv = G.cover_pivot(theta) if own is None else own[1]
        gl.glTranslatef(float(pv[0]), 0.0, float(pv[1]))
        gl.glRotatef(math.degrees(-theta), 0, 1, 0)
        self._board(0.0, tex.get('front_ext'), tex.get('front_in'), leather_rgb)
        self._end_paper(True, 0.0, tex.get('paper_even'), paper_rgb)
        if self.has_strap:
            if own is None and self.strap_u < 1.0:
                self._strap_shadow()
            self._strip('keeper', G.keeper_mesh, G.KEEPER_N, tex.get('strap'), leather_rgb)
        gl.glPopMatrix()
        if self.has_strap and own is not None:
            self._own_strap(own[4], tex.get('strap'), leather_rgb)
        elif self.has_strap:
            u, hangs = round(self.strap_u, 4), self.strap_hangs
            self._strip(('strap', u, hangs), lambda: G.strap_mesh(u, hangs), G.STRAP_N, tex.get('strap'), leather_rgb)
        self._spine(theta, tex.get('spine'), leather_rgb)
        edge = tuple(np.array(paper_rgb) * 0.78)
        prog = pose['sheet_progress']
        ts = [float(prog[k]) if k < len(prog) else 0.0 for k in range(G.N_SHEETS)] if own is None else own[3]
        cw = G.curve_weights(ts)          # only the visible spread is curved; pages under it are flat
        G.set_turned(ts)                  # the spine's crest sits between the turned and unturned pages
        if G.BK > 0.0:
            self._thick_book(tex, leather_rgb, paper_rgb)
        for k in range(G.N_SHEETS):
            front = tex.get(('page', 2 * k)) or tex.get('paper_odd')
            back = tex.get(('page', 2 * k + 1)) or tex.get('paper_even')
            self._sheet(k, ts[k], front, back, edge, cw[k], None if own is None else own[2][k])

    def _own_strap(self, strap, tex, colour):
        """The strap as the owner's fingers move it."""
        v, corner, uv = strap
        tris = corner.reshape(-1, 3).astype(np.int64)
        v = v.astype(np.float32)
        n = self._kept(('own strap', hash(v.tobytes())), lambda: _normals(v, tris))
        self._mesh(np.ascontiguousarray(v[corner]), np.ascontiguousarray(n[corner]), np.arange(len(corner), dtype=np.uint32),
                   tex, (1, 1, 1) if tex else tuple(colour), uv)

    # ------------------------------------------------------------------ thick books
    def _thick_book(self, tex, leather_rgb, paper_rgb):
        """The still pages under the sheets, the end papers' hinges and the hollow behind the pages."""
        state = (round(G.OPEN_B, 4), round(G.TURNED, 4), round(G.COVER_THETA, 4), G.SPLIT, G.BK, G.N_SHEETS, G.TB, G.H)
        for side in 'RL':
            if G.block_height(side) > 0.002:
                self._block(side, state, tex, paper_rgb)
            hinge = self._kept(('hinge', side) + state, lambda s=side: self._ribbon(G.hinge_strip(s), G.HC / 2 - 0.01))
            page = tex.get('paper_odd') if side == 'R' else tex.get('paper_even')     # paper, as in a real book
            n = len(hinge[0]) // 2
            uv = np.array([(k / n, y) for y in (0, 1) for k in range(n)], np.float32)
            self._mesh(*hinge, page, (1, 1, 1) if page else tuple(paper_rgb), uv)
        back = self._kept(('back',) + state, lambda: self._hollow())
        gl.glDisable(gl.GL_LIGHTING)
        self._mesh(*back, None, tuple(np.array(paper_rgb) * (0.70, 0.60, 0.44)))
        gl.glEnable(gl.GL_LIGHTING)

    def _kept(self, key, make):
        hit = self._cache.get(key)
        if hit is None:
            if len(self._cache) > 600:
                self._cache.clear()
            hit = self._cache[key] = make()
        return hit

    @staticmethod
    def _ribbon(line, half):
        """(points, normals, triangles) of a line across the book, drawn from -half to +half."""
        n = len(line)
        v = np.array([(x, y, z) for y in (-half, half) for x, z in line], np.float32)
        tris = np.array([t for k in range(n - 1) for t in (k, k + 1, n + k + 1, k, n + k + 1, n + k)], np.uint32)
        return v, _normals(v, tris), tris

    @staticmethod
    def _hollow():
        """The two ends of the space between the pages' backs and the spine."""
        c, line = G.spine_curve(G.COVER_THETA, 24), G.thick_back(24)
        v, tris = [], []
        for y in (-G.H / 2 + 0.002, G.H / 2 - 0.002):
            o = len(v)
            v += [(x, y, z) for x, z in c] + [(x, y, z) for x, z in line]
            for k in range(23):
                a, b, d, e = o + k, o + k + 1, o + 24 + k + 1, o + 24 + k
                tris += [a, b, d, a, d, e]
        v = np.array(v, np.float32)
        return v, np.tile(np.array([0, 0, 1], np.float32), (len(v), 1)), np.array(tris, np.uint32)

    def _block(self, side, state, tex, paper_rgb):
        if side not in self.__dict__.setdefault('_block_faces', {}):
            top, bottom, edge, uv = G.block_faces(side)
            tri = lambda quads: np.array([t for a, b, c, d in quads for t in (a, b, c, a, c, d)], np.uint32)  # noqa: E731
            uv = uv.astype(np.float32)
            self._block_faces[side] = (tri(top), tri(bottom), tri(edge), uv)
        top, bottom, edge, uv = self._block_faces[side]

        def make():
            v = G.block_mesh(side)[0].astype(np.float32)
            return v, _normals(v, np.concatenate([top, bottom, edge]))
        v, n = self._kept(('block', side) + state, make)
        page = tex.get('paper_odd') if side == 'R' else tex.get('paper_even')
        self._mesh(v, n, np.concatenate([top, bottom]), page, (1, 1, 1) if page else tuple(paper_rgb), uv)
        lines = uv.copy()
        lines[:, 1] *= G.block_height(side) / 0.10          # the same fine lines on a thin and a thick pile
        self._mesh(v, n, edge, self._line_texture(), tuple(np.array(paper_rgb) * (1.05, 0.92, 0.70)), lines)

    def _line_texture(self):
        """Fine uneven lines: many thin pages seen from their edge."""
        if self._lines is None:
            rng = np.random.default_rng(7)
            a = np.clip(0.86 + 0.10 * rng.standard_normal((128, 1)) + 0.02 * rng.standard_normal((128, 32)), 0.55, 1.0)
            pix = np.repeat((a * 255).astype(np.uint8)[:, :, None], 3, axis=2)
            self._lines = gl.glGenTextures(1)
            gl.glBindTexture(gl.GL_TEXTURE_2D, self._lines)
            gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_GENERATE_MIPMAP, gl.GL_TRUE)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGB, 32, 128, 0, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, pix.tobytes())
        return self._lines

    @staticmethod
    def _mesh(v, n, tris, tex, colour, uv=None):
        if tex:
            gl.glEnable(gl.GL_TEXTURE_2D)
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
            gl.glEnableClientState(gl.GL_TEXTURE_COORD_ARRAY)
            gl.glTexCoordPointer(2, gl.GL_FLOAT, 0, uv)
        else:
            gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glColor3f(*[float(c) for c in colour])
        gl.glEnableClientState(gl.GL_VERTEX_ARRAY)
        gl.glEnableClientState(gl.GL_NORMAL_ARRAY)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, v)
        gl.glNormalPointer(gl.GL_FLOAT, 0, n)
        gl.glDrawElements(gl.GL_TRIANGLES, len(tris), gl.GL_UNSIGNED_INT, tris)
        for state in (gl.GL_VERTEX_ARRAY, gl.GL_NORMAL_ARRAY, gl.GL_TEXTURE_COORD_ARRAY):
            gl.glDisableClientState(state)
        gl.glDisable(gl.GL_TEXTURE_2D)

    def _strip(self, key, make, rows, tex, colour):
        """The strap or its keeper (the same points the render uses)."""
        key = (key, G.WC, G.HC, G.TB, G.PITCH, G.N_SHEETS)
        hit = self._cache.get(key)
        if hit is None:
            quads, uv = G.strip_faces(rows)
            v, n = make()
            tris = np.array([t for a, b, c, d in quads for t in (a, b, c, a, c, d)], np.uint32)
            hit = self._cache[key] = (v.astype(np.float32), n.astype(np.float32), uv.astype(np.float32), tris)
        v, n, uv, tris = hit
        if tex:
            gl.glEnable(gl.GL_TEXTURE_2D)
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
            gl.glColor3f(1, 1, 1)
        else:
            gl.glDisable(gl.GL_TEXTURE_2D)
            gl.glColor3f(*colour)
        for state in (gl.GL_VERTEX_ARRAY, gl.GL_NORMAL_ARRAY, gl.GL_TEXTURE_COORD_ARRAY):
            gl.glEnableClientState(state)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, v)
        gl.glNormalPointer(gl.GL_FLOAT, 0, n)
        gl.glTexCoordPointer(2, gl.GL_FLOAT, 0, uv)
        gl.glDrawElements(gl.GL_TRIANGLES, len(tris), gl.GL_UNSIGNED_INT, tris)
        for state in (gl.GL_VERTEX_ARRAY, gl.GL_NORMAL_ARRAY, gl.GL_TEXTURE_COORD_ARRAY):
            gl.glDisableClientState(state)
        gl.glDisable(gl.GL_TEXTURE_2D)

    def _strap_shadow(self):
        """The strap's soft shadow on the front cover (the live view's lights cast none): it falls to
        the lower right, away from the key light, and fades as the strap slides off."""
        m, _n = G.strap_mesh(round(self.strap_u, 4), self.strap_hangs)
        over = m[2 * G.STRAP_N:4 * G.STRAP_N, 2] < G.strap_dims()[2] + 0.03            # still on the cover
        x = m[2 * G.STRAP_N:4 * G.STRAP_N, 0][over]
        x0 = float(x.min()) - G.XB if len(x) else G.WC
        if x0 >= G.WC - 0.02:
            return
        y, w = G.STRAP_UP * G.HC, G.STRAP_W / 2
        gl.glDisable(gl.GL_LIGHTING)
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glColor4f(0.0, 0.0, 0.0, 0.11)
        gl.glBegin(gl.GL_QUADS)
        for k in range(5):
            g, z = 0.004 + 0.006 * k, G.TB + 0.0006 + 0.0001 * k
            for xx, yy in ((x0 + 0.006 - g, y - w - 0.008 - g), (G.WC, y - w - 0.008 - g),
                           (G.WC, y + w - 0.008 + g), (x0 + 0.006 - g, y + w - 0.008 + g)):
                gl.glVertex3f(xx, yy, z)
        gl.glEnd()
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
        gl.glEnable(gl.GL_LIGHTING)

    def _outline(self, x0):
        """Board outline: straight along the spine (x0), fore-edge corners rounded like the art."""
        x1, hy = x0 + G.WC, G.HC / 2
        rad = min(self.corner * G.WC, 0.3)
        pts = [(x0, -hy)]
        for k in range(9):                         # bottom fore-edge corner
            a = -math.pi / 2 + k * (math.pi / 2) / 8
            pts.append((x1 - rad + rad * math.cos(a), -hy + rad + rad * math.sin(a)))
        for k in range(9):                         # top fore-edge corner
            a = k * (math.pi / 2) / 8
            pts.append((x1 - rad + rad * math.cos(a), hy - rad + rad * math.sin(a)))
        pts.append((x0, hy))
        return pts

    def _board(self, x0, tex_top, tex_bottom, colour):
        """A cover board in its own frame: x x0..x0+WC, y +-HC/2, z 0..TB, with the cover art's
        rounded fore-edge corners. tex_top on z = TB, tex_bottom on z = 0 (as the Blender board's
        two caps; the bottom one mirrored, as it is seen from below)."""
        hy, z1 = G.HC / 2, G.TB
        pts = self._outline(x0)
        cx = x0 + G.WC / 2
        for z, tex, nz in ((z1, tex_top, 1.0), (0.0, tex_bottom, -1.0)):
            if tex:
                gl.glEnable(gl.GL_TEXTURE_2D)
                gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
                gl.glColor3f(1, 1, 1)
            else:
                gl.glDisable(gl.GL_TEXTURE_2D)
                gl.glColor3f(*colour)
            gl.glNormal3f(0, 0, nz)
            ring = pts if nz > 0 else pts[::-1]
            gl.glBegin(gl.GL_TRIANGLE_FAN)
            for x, y in [(cx, 0.0)] + ring + [ring[0]]:
                s_ = (x - x0) / G.WC
                gl.glTexCoord2f(s_ if nz > 0 else 1 - s_, (y + hy) / (2 * hy))
                gl.glVertex3f(x, y, z)
            gl.glEnd()
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glColor3f(*(np.array(self.edge_rgb if self.edge_rgb else colour) * 0.8))
        gl.glBegin(gl.GL_QUADS)
        for (xa, ya), (xb, yb) in zip(pts, pts[1:] + pts[:1]):
            nx_, ny_ = yb - ya, -(xb - xa)
            ln = math.hypot(nx_, ny_) or 1.0
            gl.glNormal3f(nx_ / ln, ny_ / ln, 0.0)
            for x, y, z in ((xa, ya, 0.0), (xb, yb, 0.0), (xb, yb, z1), (xa, ya, z1)):
                gl.glVertex3f(x, y, z)
        gl.glEnd()

    def _end_paper(self, front, x0, tex, paper_rgb):
        """The paper on the inside of a thick book's cover board."""
        if G.BK <= 0.0 or not self.end_papers[0 if front else 1]:
            return
        v = G.end_paper(front).astype(np.float32) + np.array((x0, 0, 0), np.float32)
        n = np.tile(np.array((0, 0, -1 if front else 1), np.float32), (4, 1))
        uv = np.array(((0, 0), (1, 0), (1, 1), (0, 1)), np.float32)
        self._mesh(v, n, np.array((0, 2, 1, 0, 3, 2) if front else (0, 1, 2, 0, 2, 3), np.uint32), tex, (1, 1, 1) if tex else tuple(paper_rgb), uv)

    def _spine(self, theta, tex, colour):
        c = G.spine_curve(theta, 24)
        hy = G.HC / 2
        if tex:
            gl.glEnable(gl.GL_TEXTURE_2D)
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
            gl.glColor3f(1, 1, 1)
        else:
            gl.glDisable(gl.GL_TEXTURE_2D)
            gl.glColor3f(*colour)
        gl.glBegin(gl.GL_QUADS)
        n = len(c)
        for i in range(n - 1):
            (xa, za), (xb, zb) = c[i], c[i + 1]
            tx, tz = xb - xa, zb - za
            gl.glNormal3f(tz, 0, -tx)
            for x, y, z, s, t in ((xa, -hy, za, i / (n - 1), 0), (xb, -hy, zb, (i + 1) / (n - 1), 0),
                                  (xb, hy, zb, (i + 1) / (n - 1), 1), (xa, hy, za, i / (n - 1), 1)):
                gl.glTexCoord2f(s, t)
                gl.glVertex3f(x, y, z)
        gl.glEnd()
        gl.glDisable(gl.GL_TEXTURE_2D)

    def _own_sheet(self, mid):
        v = G.solid_from_grid(mid).astype(np.float32)
        return v, _normals(v, np.concatenate([self.top, self.bottom]))

    def _sheet(self, k, t, tex_front, tex_back, edge, curve=1.0, mid=None):
        v, n = self.sheet(k, t, curve) if mid is None else \
            self._kept(('own', hash(np.round(mid, 5).tobytes())), lambda: self._own_sheet(mid))
        gl.glEnableClientState(gl.GL_VERTEX_ARRAY)
        gl.glEnableClientState(gl.GL_NORMAL_ARRAY)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, v)
        gl.glNormalPointer(gl.GL_FLOAT, 0, n)
        gl.glEnableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        # A sheet is thinner than the depth buffer can tell apart from far away, so its two faces
        # fought and the back page's ink showed through the front. Draw only the face turned to us.
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glCullFace(gl.GL_BACK)
        gl.glFrontFace(self.front_face)
        for tris, tex, uv in ((self.top, tex_front, self.uv_front), (self.bottom, tex_back, self.uv_back)):
            if tex:
                gl.glEnable(gl.GL_TEXTURE_2D)
                gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
                gl.glColor3f(1, 1, 1)
            else:
                gl.glDisable(gl.GL_TEXTURE_2D)
                gl.glColor3f(0.9, 0.82, 0.66)
            gl.glTexCoordPointer(2, gl.GL_FLOAT, 0, uv)
            gl.glDrawElements(gl.GL_TRIANGLES, len(tris), gl.GL_UNSIGNED_INT, tris)
        gl.glDisableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glFrontFace(gl.GL_CCW)
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glColor3f(*edge)
        gl.glDrawElements(gl.GL_TRIANGLES, len(self.rim), gl.GL_UNSIGNED_INT, self.rim)
        gl.glDisableClientState(gl.GL_VERTEX_ARRAY)
        gl.glDisableClientState(gl.GL_NORMAL_ARRAY)
