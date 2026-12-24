"""Saves the book as a normal Blender file (.blend) instead of rendering it.

Run by the app like a render job (blender_bridge.scene_script picks this script when the job has
`blend_path`). The book engine builds and moves the book exactly as for the video; instead of
drawing each frame, the Recorder notes where everything is, then writes it as ordinary keyframes
and shape keys. The file needs nothing from MotionCraft: pictures are packed inside and a text
called "READ ME" explains the parts, so another person or an AI can pick it up.
"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from book_scene import log  # noqa: E402

# How far a stored shape may be from the exact one, in page widths. Two neighbouring sheets are
# 0.0006 apart, so twice this still never lets them touch.
TOLERANCE = 0.0002


def breakpoints(values):
    """Positions where a list of shape numbers changes, plus the last one before each change."""
    n = len(values)
    return [i for i in range(n) if i in (0, n - 1) or values[i] != values[i - 1] or values[i] != values[i + 1]]


def thin(frames, shapes, tolerance=TOLERANCE):
    """Which positions to keep so that straight lines between them stay within `tolerance`."""
    def fits(a, b):
        for k in range(a + 1, b):
            t = (frames[k] - frames[a]) / (frames[b] - frames[a])
            if np.abs(shapes[a] + (shapes[b] - shapes[a]) * t - shapes[k]).max() > tolerance:
                return False
        return True
    keep, n = [0], len(frames)
    while keep[-1] < n - 1:
        a, b = keep[-1], keep[-1] + 1
        while b + 1 < n and fits(a, b + 1):
            b += 1
        keep.append(b)
    return keep


def shape_values(points):
    """points: [(frame, shape number)]. {shape number: {frame: 0 or 1}} so each shape fades into the next."""
    out = {s: {} for _, s in points}
    for i, (_, s) in enumerate(points):
        for f, other in points[max(0, i - 1):i + 2]:
            out[s][f] = 1.0 if other == s else 0.0
    return out


class Recorder:
    """Notes every object's place and shape on each frame, then turns them into keyframes."""

    def __init__(self):
        self.frames = []
        self.channels = {}      # (owner, property) -> one tuple per frame
        self.meshes = {}        # object -> (list of different shapes, one shape number per frame)

    def _note(self, owner, prop, value):
        self.channels.setdefault((owner, prop), []).append(value)

    def _place(self, owner):
        self._note(owner, 'location', tuple(owner.location))
        mode = 'rotation_quaternion' if owner.rotation_mode == 'QUATERNION' else 'rotation_euler'
        rot = getattr(owner, mode).copy()
        before = self.channels.get((owner, mode))
        if before:                       # the same way round as the frame before (no spin between two frames)
            rot.make_compatible(type(rot)(before[-1]))
        self._note(owner, mode, tuple(rot))
        self._note(owner, 'scale', tuple(owner.scale))

    def frame(self, f):
        self.frames.append(f)
        bpy.context.view_layer.update()
        for ob in bpy.context.scene.objects:
            self._place(ob)
            self._note(ob, 'hide_render', bool(ob.hide_render))
            if ob.type == 'CAMERA':
                self._note(ob.data, 'lens', float(ob.data.lens))
            elif ob.type == 'ARMATURE':
                for bone in ob.pose.bones:
                    self._place(bone)
            elif ob.type == 'MESH':
                if ob.data.shape_keys:
                    for key in ob.data.shape_keys.key_blocks[1:]:
                        self._note(key, 'value', float(key.value))
                elif not any(m.type == 'ARMATURE' for m in ob.modifiers):
                    self._shape(ob)

    def _shape(self, ob):
        co = np.empty(len(ob.data.vertices) * 3, np.float32)
        ob.data.vertices.foreach_get('co', co)
        shapes, numbers = self.meshes.setdefault(ob, ([], []))
        if not shapes or not np.array_equal(shapes[-1], co):
            shapes.append(co)
        numbers.append(len(shapes) - 1)

    def bake(self):
        from journal_scene import _linear_all
        moved = set()
        for (owner, prop), values in self.channels.items():
            if all(v == values[0] for v in values):
                setattr(owner, prop, values[0])
                continue
            for i in breakpoints(values):
                setattr(owner, prop, values[i])
                owner.keyframe_insert(prop, frame=self.frames[i])
                if prop == 'hide_render':            # hidden in the video = hidden while working on it too
                    owner.hide_viewport = values[i]
                    owner.keyframe_insert('hide_viewport', frame=self.frames[i])
            moved.add(owner.id_data)
        for ob, (shapes, numbers) in self.meshes.items():
            ob.data.vertices.foreach_set('co', shapes[0])
            ob.data.update()
            if len(shapes) > 1:
                self._bake_shapes(ob, shapes, numbers)
                moved.add(ob.data.shape_keys)
        for block in moved:
            _linear_all(block)

    def _bake_shapes(self, ob, shapes, numbers):
        at = breakpoints(numbers)
        kept = thin([self.frames[i] for i in at], [shapes[numbers[i]] for i in at])
        points = [(self.frames[at[k]], numbers[at[k]]) for k in kept]
        ob.shape_key_add(name='Basis', from_mix=False)
        for number, values in shape_values(points).items():
            if number == 0:
                continue                             # the first shape is the mesh itself
            first = next(f for f, v in sorted(values.items()) if v)
            key = ob.shape_key_add(name=f'Frame {first}', from_mix=False)
            key.data.foreach_set('co', shapes[number])
            for f, v in sorted(values.items()):
                key.value = v
                key.keyframe_insert('value', frame=f)


PARTS = {
    'journal': """Book            the whole book; move, turn or size this one
BackBoard       back cover (stays flat)
FrontHinge      turns the front cover; FrontBoard hangs on it
Spine, SpineCore, Joint   leather spine, the block's back and the gutter; they change shape as the book opens
Sheet01...      the paper sheets, first one on top; each has a front page, a back page and an edge material
Strap, StrapKeeper     a journal's leather strap (bends with shape keys) and the loop on the cover""",
    'classic': """Book            the whole book; move, turn or size this one
CoverRight      back cover (stays flat)
FrontCoverHinge turns the front cover; CoverLeft hangs on it
Spine, Hinge    leather spine and joint; they change shape as the book opens
PagesRight..., PagesLeft...   the resting block of pages
Sheet1...       the sheets that turn""",
}


def sizes(job):
    """(real width in cm of one Blender unit or None, lines about the book's size)."""
    book = job['book']
    if book.get('engine') == 'journal':
        import journal_geom as G
        cm = float((book.get('page_size_cm') or G.REF_PAGE_CM)[0])
        rows = [('Page (width x height)', (G.W, G.H)), ('Cover (width x height)', (G.WC, G.HC)),
                ('Page block thickness', (G.T + G.BK,)), ('Cover board thickness', (G.TB,))]
        count = G.N_SHEETS
    else:
        import book_scene as bs
        page = book.get('page_size_cm')
        cm = float(page[0]) if page else None
        rows = [('Page (width x height)', (bs.PAGE_W, bs.PAGE_H)),
                ('Cover (width x height)', (bs.PAGE_W + bs.COVER_MARGIN, bs.LAYOUT.cover_h))]
        count = int(job.get('page_count', 50))
    lines = []
    for name, dims in rows:
        line = f'{name}: ' + ' x '.join(f'{d:.4f}' for d in dims) + ' units'
        if cm:
            line += ' = ' + ' x '.join(f'{d * cm:.2f}' for d in dims) + ' cm'
        lines.append(line)
    lines.append(f'Sheets of paper: {count}')
    scale = (job.get('transform') or {}).get('scale') or (1, 1, 1)
    if any(abs(float(s) - 1) > 1e-6 for s in scale):
        lines.append('These sizes are before the book\'s own scale (x, y, z): ' + ', '.join(f'{float(s):g}' for s in scale))
    return cm, lines


def read_me(job, size_lines, sc, frames):
    opening = [f for f in frames if 0.0 < sc.evaluate(f)['cover_progress'] < 1.0]
    what = ('the book with only its opening' if job.get('blend_kind') == 'design' else 'the whole animation')
    engine = 'journal' if job['book'].get('engine') == 'journal' else 'classic'
    lines = [f'{job.get("blend_title") or "Book"} - {what}', 'Made with MotionCraft.', '',
             f'TIME: frames {frames[0]} to {frames[-1]} at {job["fps"]} frames per second.']
    if opening:
        lines.append(f'The cover first moves at frame {opening[0]}.')
    lines += ['', 'SIZE (x = across the page, y = up the page, z = up from the table; the spine is at x = 0)', *size_lines,
              '', 'PARTS', PARTS[engine],
              '', 'HOW IT MOVES',
              'Place and rotation are keyframes on the objects. Pages and spine bend with shape keys named after the',
              'frame they show; each fades straight into the next, so everything is plain Blender animation.',
              'No scripts, drivers or outside files are needed; all pictures are packed in this file.',
              '', 'TO USE THE BOOK IN ANOTHER ANIMATION',
              '- Append the "Book" object with everything under it, or work in this file.',
              '- Parent "Book" (or "Book Placement", when there is one) to your own empty to move the whole book.',
              '- The opening is spread over the hinge, spine and sheets: move or stretch all their keyframes together.']
    return '\n'.join(lines)


def tidy_file(job, cm):
    """Pictures inside the file, under plain names instead of this PC's folders; a ready-to-look view."""
    scene = bpy.context.scene
    if cm:
        scene.unit_settings.system = 'METRIC'
        scene.unit_settings.scale_length = cm / 100.0
        scene.unit_settings.length_unit = 'CENTIMETERS'
    scene.render.filepath = '//render/'
    for mat in bpy.data.materials:                   # picture nodes joined to nothing (left in the hand model)
        nodes = mat.node_tree.nodes if mat.node_tree else []
        for node in [n for n in nodes if n.type == 'TEX_IMAGE' and not any(o.links for o in n.outputs)]:
            nodes.remove(node)
    for img in bpy.data.images:
        if img.source != 'FILE' or not img.users:
            continue
        if not img.packed_file:
            try:
                img.pack()
            except RuntimeError as exc:
                log(f'WARNING picture {img.name} could not be put in the file: {exc}')
        name = os.path.basename(bpy.path.abspath(img.filepath).replace('\\', '/'))
        img.filepath_raw = '//textures/' + (name or img.name)
        for packed in img.packed_files:
            packed.filepath = img.filepath_raw
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.shading.type = 'MATERIAL'
                    space.region_3d.view_perspective = 'CAMERA'


def save(job, recorder, sc):
    frames = recorder.frames
    log('INFO writing the Blender file')
    recorder.bake()
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = frames[0], frames[-1]
    cm, lines = sizes(job)
    bpy.data.texts.new('READ ME').write(read_me(job, lines, sc, frames))
    tidy_file(job, cm)
    scene.frame_set(frames[0])
    path = job['blend_path']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, relative_remap=False)
    log('DONE')


def main():
    with open(sys.argv[sys.argv.index('--') + 1], encoding='utf-8') as fh:
        job = json.load(fh)
    if job['book'].get('engine') == 'journal':
        import journal_scene as engine
    else:
        import book_scene as engine
    recorder = Recorder()
    sc = engine.main(recorder)
    save(job, recorder, sc)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # report clearly to the app, then exit non-zero
        import traceback
        traceback.print_exc()
        log(f'ERROR {exc}')
        sys.stdout.flush()
        os._exit(1)
