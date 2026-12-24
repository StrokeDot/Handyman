"""The owner's own hands in the live view: the graphics card bends the skin (24 bones a hand), so moving
hands cost the computer almost nothing. Where everything is comes from own_hands.py, as in the render."""
import ctypes
from pathlib import Path

import numpy as np

try:
    from OpenGL import GL as gl
except Exception:  # live_view reports a missing OpenGL
    gl = None

GOLD = (0.83, 0.62, 0.27)
SHADOW = 0.09            # how dark each of the soft shadow's passes is, right under the hand
FADE = 0.45              # ...and gone this high above the page (a page is 1 wide)
ATTRS = ('pos', 'nrm', 'tan', 'uv', 'bi', 'bw')


class OwnHandsLive:
    def __init__(self, folder):
        self.folder = Path(folder)
        with np.load(self.folder / 'own_live.npz') as z:
            self.data = {k: z[k] for k in z.files}
        self.gl_ready = False
        self._shapes, self._base = {}, {}

    # ------------------------------------------------------------ set up (once, with the view's OpenGL)
    def _start(self):
        from OpenGL.GL import shaders
        d = self.data
        self.prog = shaders.compileProgram(shaders.compileShader(_VERTEX, gl.GL_VERTEX_SHADER),
                                           shaders.compileShader(_FRAGMENT, gl.GL_FRAGMENT_SHADER), validate=False)
        self.at = {a: gl.glGetAttribLocation(self.prog, 'a_' + a) for a in ATTRS}
        self.uni = {u: gl.glGetUniformLocation(self.prog, u) for u in
                    ('bones', 'mode', 'plane', 'sun', 'shift', 'dark', 'fade', 'tex', 'relief', 'roughness', 'gold')}
        self.parts = {}
        for s in 'RL':
            n = len(d[f'{s}_of'])
            same = np.c_[d[f'{s}_tan'], d[f'{s}_uv'], d[f'{s}_bi'].astype(np.float32), d[f'{s}_bw']].astype(np.float32)
            self.parts[s] = dict(count=d[f'{s}_tri'].size, moving=self._buffer(np.zeros((n, 6), np.float32), gl.GL_DYNAMIC_DRAW),
                                 same=self._buffer(same), tri=self._buffer(d[f'{s}_tri'], target=gl.GL_ELEMENT_ARRAY_BUFFER),
                                 tex=[self._texture(f'{k}_{s}.jpg') for k in ('colour', 'relief', 'rough')])
        n = len(d['ring_pos'])
        same = np.zeros((n, 14), np.float32)
        same[:, 0], same[:, 3], same[:, 10] = 1.0, 1.0, 1.0
        self.parts['ring'] = dict(count=d['ring_tris'].size, tex=None, same=self._buffer(same),
                                  moving=self._buffer(np.c_[d['ring_pos'], d['ring_nrm']].astype(np.float32)),
                                  tri=self._buffer(d['ring_tris'], target=gl.GL_ELEMENT_ARRAY_BUFFER))
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, 0)
        gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, 0)
        self.gl_ready = True

    @staticmethod
    def _buffer(a, use=None, target=None):
        target = target or gl.GL_ARRAY_BUFFER
        a = np.ascontiguousarray(a)
        b = gl.glGenBuffers(1)
        gl.glBindBuffer(target, b)
        gl.glBufferData(target, a.nbytes, a, use or gl.GL_STATIC_DRAW)
        return b

    def _texture(self, name):
        from PIL import Image
        im = np.asarray(Image.open(self.folder / name).convert('RGB'), np.uint8)[::-1].copy()
        t = gl.glGenTextures(1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, t)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_GENERATE_MIPMAP, gl.GL_TRUE)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGB, im.shape[1], im.shape[0], 0, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, im)
        return t

    def release(self):
        """Gives the graphics card its memory back (with the view's OpenGL current)."""
        if self.gl_ready:
            for p in self.parts.values():
                gl.glDeleteBuffers(3, [p['moving'], p['same'], p['tri']])
                if p['tex']:
                    gl.glDeleteTextures(p['tex'])
            gl.glDeleteProgram(self.prog)
            self.gl_ready = False
            self._shapes = {}

    # ------------------------------------------------------------ each frame
    def _flesh(self, s, values, press):
        """Sends the skin's shape (muscles, creases, the pressed palm) when it changed."""
        w = [float(v) for v in values] + ([press] if s == 'L' and 'L_press_idx' in self.data else [])
        key = tuple(round(v, 2) for v in w)
        if self._shapes.get(s) == key:
            return
        self._shapes[s] = key
        d = self.data
        if s not in self._base:
            self._base[s] = np.c_[d[f'{s}_pos'], d[f'{s}_nrm']].astype(np.float32)
        a = self._base[s].copy()
        for i, v in enumerate(w):
            if abs(v) > 0.005:
                name = f'{s}_shape_{i}' if i < len(values) else 'L_press'
                a[d[name + '_idx']] += d[name + '_d'] * v
        a = np.take(a, d[f'{s}_of'], axis=0)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.parts[s]['moving'])
        gl.glBufferSubData(gl.GL_ARRAY_BUFFER, 0, a.nbytes, a)

    def _draw_part(self, part, bones):
        rows = np.ascontiguousarray(np.asarray(bones, np.float32).reshape(-1, 4))
        gl.glUniform4fv(self.uni['bones'], len(rows), rows)
        for buf, stride, items in ((part['moving'], 24, (('pos', 3, 0), ('nrm', 3, 12))),
                                   (part['same'], 56, (('tan', 4, 0), ('uv', 2, 16), ('bi', 4, 24), ('bw', 4, 40)))):
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, buf)
            for name, size, at in items:
                if self.at[name] >= 0:
                    gl.glEnableVertexAttribArray(self.at[name])
                    gl.glVertexAttribPointer(self.at[name], size, gl.GL_FLOAT, gl.GL_FALSE, stride, ctypes.c_void_p(at))
        gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, part['tri'])
        gl.glDrawElements(gl.GL_TRIANGLES, part['count'], gl.GL_UNSIGNED_INT, ctypes.c_void_p(0))

    def draw(self, p, right=True, left=True, ring=True, sun=(0.3, -0.3, 0.9), planes=None, clip=None):
        """p: own_hands.Player.at(). planes: height of the left and the right page (None = no shadow)."""
        if p['away'] >= 1.0:
            return
        if not self.gl_ready:
            self._start()
        show = [(self.parts[s], p[s + '_skin_mats']) for s, on in (('R', right), ('L', left)) if on]
        if right and ring:
            show.append((self.parts['ring'], p['ring'][None]))
        for s, on in (('R', right), ('L', left)):
            if on:
                self._flesh(s, p[s + '_shapes'], p['press'])
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glUseProgram(self.prog)
        try:
            for i, name in enumerate(('tex', 'relief', 'roughness')):
                gl.glUniform1i(self.uni[name], i)
            if planes is not None and right:
                self._shadow(show[:1], sun, planes, clip)
            gl.glUniform1i(self.uni['mode'], 0)
            for part, bones in show:
                gl.glUniform3f(self.uni['gold'], *(GOLD if part['tex'] is None else (0.0, 0.0, 0.0)))
                for i in (2, 1, 0):
                    gl.glActiveTexture(gl.GL_TEXTURE0 + i)
                    gl.glBindTexture(gl.GL_TEXTURE_2D, part['tex'][i] if part['tex'] else 0)
                self._draw_part(part, bones)
        finally:
            for a in self.at.values():
                if a >= 0:
                    gl.glDisableVertexAttribArray(a)
            for i in (2, 1, 0):
                gl.glActiveTexture(gl.GL_TEXTURE0 + i)
                gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, 0)
            gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, 0)
            gl.glUseProgram(0)

    def _shadow(self, parts, sun, planes, clip):
        """The right hand's soft shadow on the pages: the hand laid flat along the light, a few times with
        the light a little moved; each pass darkens a spot only once (stencil)."""
        sun = np.asarray(sun, float) / np.linalg.norm(sun)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_DST_COLOR, gl.GL_ZERO)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glClear(gl.GL_STENCIL_BUFFER_BIT)
        gl.glEnable(gl.GL_STENCIL_TEST)
        gl.glStencilOp(gl.GL_KEEP, gl.GL_KEEP, gl.GL_REPLACE)
        for i, eq in enumerate(((1, 0, 0, -clip[0]), (-1, 0, 0, clip[1]), (0, 1, 0, -clip[2]), (0, -1, 0, clip[3]))):
            gl.glClipPlane(gl.GL_CLIP_PLANE0 + i, eq)
            gl.glEnable(gl.GL_CLIP_PLANE0 + i)
        gl.glUniform1i(self.uni['mode'], 1)
        gl.glUniform2f(self.uni['plane'], *planes)
        gl.glUniform1f(self.uni['fade'], FADE)
        gl.glUniform1f(self.uni['dark'], SHADOW)
        for i in range(7):
            a = i * 2 * np.pi / 6
            r = 0.0 if i == 6 else 0.11
            jx, jy = r * np.cos(a), r * np.sin(a)
            gl.glUniform3f(self.uni['sun'], sun[0] + jx, sun[1] + jy, sun[2])
            gl.glUniform2f(self.uni['shift'], jx * 0.12, jy * 0.12)
            gl.glStencilFunc(gl.GL_GREATER, i + 1, 0xFF)
            for part, bones in parts:
                self._draw_part(part, bones)
        for i in range(4):
            gl.glDisable(gl.GL_CLIP_PLANE0 + i)
        gl.glDisable(gl.GL_STENCIL_TEST)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDisable(gl.GL_BLEND)


_VERTEX = """
#version 120
uniform vec4 bones[72];
uniform int mode;                 // 0 the hand, 1 its shadow on the page
uniform vec2 plane;
uniform vec3 sun;
uniform vec2 shift;
attribute vec3 a_pos;
attribute vec3 a_nrm;
attribute vec4 a_tan;
attribute vec2 a_uv;
attribute vec4 a_bi;
attribute vec4 a_bw;
varying vec3 vN;
varying vec3 vV;
varying vec4 vT;
varying vec2 vUV;
varying float vH;
void main() {
    vec4 r0 = vec4(0.0), r1 = vec4(0.0), r2 = vec4(0.0);
    for (int k = 0; k < 4; k++) {
        int b = int(a_bi[k] + 0.5) * 3;
        r0 += bones[b] * a_bw[k];
        r1 += bones[b + 1] * a_bw[k];
        r2 += bones[b + 2] * a_bw[k];
    }
    vec4 q = vec4(a_pos, 1.0);
    vec3 p = vec3(dot(r0, q), dot(r1, q), dot(r2, q));
    vec3 n = vec3(dot(r0.xyz, a_nrm), dot(r1.xyz, a_nrm), dot(r2.xyz, a_nrm));
    vec3 t = vec3(dot(r0.xyz, a_tan.xyz), dot(r1.xyz, a_tan.xyz), dot(r2.xyz, a_tan.xyz));
    vH = 0.0;
    if (mode == 1) {
        float z = p.x < 0.0 ? plane.x : plane.y;
        vH = p.z - z;
        p = vec3(p.xy - max(vH, 0.0) / sun.z * sun.xy + shift, z);
    }
    vec4 eye = gl_ModelViewMatrix * vec4(p, 1.0);
    vV = -eye.xyz;
    vN = gl_NormalMatrix * n;
    vT = vec4(gl_NormalMatrix * t, a_tan.w);
    vUV = a_uv;
    gl_ClipVertex = eye;
    gl_Position = gl_ProjectionMatrix * eye;
}
"""

_FRAGMENT = """
#version 120
uniform sampler2D tex;
uniform sampler2D relief;
uniform sampler2D roughness;
uniform int mode;
uniform vec3 gold;
uniform float dark;
uniform float fade;
varying vec3 vN;
varying vec3 vV;
varying vec4 vT;
varying vec2 vUV;
varying float vH;
void main() {
    if (mode == 1) {
        if (vH < -0.02) discard;
        float a = dark * pow(clamp(1.0 - vH / fade, 0.0, 1.0), 1.5);
        gl_FragColor = vec4(1.0 - a * (1.0 - vec3(0.42, 0.33, 0.27)), 1.0);
        return;
    }
    vec3 V = normalize(vV);
    vec3 N = normalize(vN);
    float flip = dot(N, V) < 0.0 ? -1.0 : 1.0;
    vec3 L0 = normalize(gl_LightSource[0].position.xyz);
    vec3 L1 = normalize(gl_LightSource[1].position.xyz);
    vec3 H = normalize(L0 + V);
    if (gold.r > 0.0) {
        N *= flip;
        float up = 0.5 + 0.5 * reflect(-V, N).y;
        vec3 c = gold * (0.22 + 0.55 * max(dot(N, L0), 0.0) + 0.45 * up * up);
        c += vec3(1.0, 0.9, 0.65) * pow(max(dot(N, H), 0.0), 60.0) * 0.8;
        gl_FragColor = vec4(c, 1.0);
        return;
    }
    vec3 r = texture2D(relief, vUV).xyz * 2.0 - 1.0;
    vec3 T = normalize(vT.xyz - N * dot(N, vT.xyz) + vec3(1e-6));
    N = normalize(T * r.x + cross(N, T) * vT.w * r.y + N * max(r.z, 0.05)) * flip;
    vec3 col = texture2D(tex, vUV).rgb;
    float gloss = 1.0 - clamp(texture2D(roughness, vUV).r, 0.2, 1.0);
    float nv = max(dot(N, V), 0.0), nl = dot(N, L0);
    // skin: light wraps round into the shadow side and glows red there
    float d0 = max((nl + 0.45) / 1.45, 0.0), d1 = max((dot(N, L1) + 0.45) / 1.45, 0.0);
    float glow = smoothstep(-0.5, 0.1, nl) * (1.0 - smoothstep(0.1, 0.65, nl));
    vec3 c = col * (0.27 + 0.86 * d0 * vec3(1.0, 0.97, 0.93) + 0.22 * d1 * vec3(0.86, 0.9, 1.0));
    c += col * glow * vec3(0.09, 0.03, 0.015);
    float sp = pow(max(dot(N, H), 0.0), mix(8.0, 70.0, gloss)) * mix(0.05, 0.34, gloss * gloss);
    c += vec3(1.0, 0.96, 0.92) * sp * step(0.0, nl);
    c += vec3(0.85, 0.88, 0.95) * pow(1.0 - nv, 3.0) * 0.06;
    gl_FragColor = vec4(c, 1.0);
}
"""
