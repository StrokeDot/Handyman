"""Brings the owner's own hand (Blender file of the '3D hands' project) into MotionCraft's format.

    blender -b hands.blend -P my_hands_export.py -- <output folder>

Writes hand.npz (one right hand: light mesh, bone weights, fold shapes, skin zones), moves.npz (its
movements, frame by frame) and three pictures (colour, relief, roughness). my_hands.py reads them; the left
hand is the same data mirrored. HENRY II, 2026-12-17. The output is the owner's own body: never commit it.
"""
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

OUT = sys.argv[sys.argv.index('--') + 1]
VERTS, PICTURE, INFLUENCES = 25000, 2048, 6
os.makedirs(OUT, exist_ok=True)
s = bpy.context.scene
L = bpy.data.objects['Hand.R | light (playback)']
H = bpy.data.objects['Hand.R']
rig = bpy.data.objects['Hands | Pose Controls']
mat = L.data.materials[0]
action, slot = rig.animation_data.action, rig.animation_data.action_slot
for m in s.timeline_markers:
    m.camera = None


def points(ob):
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    v = np.empty(len(e.data.vertices) * 3, np.float32)
    e.data.vertices.foreach_get('co', v)
    T = np.array(rig.matrix_world.inverted() @ ob.matrix_world)
    return v.reshape(-1, 3) @ T[:3, :3].T + T[:3, 3]


def put_mesh(name, src, co):
    """A plain copy of src's mesh (no shapes, no bones) at the given points, in the rig's space."""
    me = src.data.copy()
    ob = bpy.data.objects.new(name, me)
    s.collection.objects.link(ob)
    ob.shape_key_clear()
    me.vertices.foreach_set('co', np.ascontiguousarray(co, np.float32).ravel())
    me.update()
    return ob


# ------------------------------------------------------------ the open hand, lighter
rig.animation_data.action = None
for p in rig.pose.bones:
    p.matrix_basis.identity()
for o in (L, H):
    o.hide_viewport = False
    o.hide_set(False)
bpy.context.view_layer.update()
off = [m for o in (L, H) for m in o.modifiers if m.show_viewport]
for m in off:
    m.show_viewport = False
bpy.context.view_layer.update()
rest, rest_h = points(L), points(H)
for m in off:
    m.show_viewport = True
src = put_mesh('mh source', L, rest)
high = put_mesh('mh detailed', H, rest_h)
low = put_mesh('mh low', L, rest)
d = low.modifiers.new('lighter', 'DECIMATE')
d.ratio = VERTS / len(rest)
d.use_collapse_triangulate = True
dg = bpy.context.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(low.evaluated_get(dg), depsgraph=dg)
low.modifiers.clear()
low.data = me
me.calc_loop_triangles()
pos = np.empty(len(me.vertices) * 3, np.float32)
me.vertices.foreach_get('co', pos)
pos = pos.reshape(-1, 3)
corner = np.array([me.loops[i].vertex_index for t in me.loop_triangles for i in t.loops], np.int32)
uvl = me.uv_layers['UVMap'].data
uv = np.array([uvl[i].uv[:] for t in me.loop_triangles for i in t.loops], np.float32)

# everything on the light hand carried over from its nearest points
kd = KDTree(len(rest))
for i, x in enumerate(rest):
    kd.insert(x, i)
kd.balance()
near = [kd.find_n(x, 3) for x in pos]
ni = np.array([[q[1] for q in r] for r in near])
nw = 1.0 / np.maximum(np.array([[q[2] for q in r] for r in near]), 1e-6) ** 2
nw = (nw / nw.sum(1, keepdims=True)).astype(np.float32)


def carry(a):
    return np.einsum('vk,vk...->v...', nw, a[ni])


kb = L.data.shape_keys.key_blocks
T = np.array(rig.matrix_world.inverted() @ L.matrix_world)[:3, :3]


def key(k):
    v = np.empty(len(rest) * 3, np.float32)
    k.points.foreach_get('co', v)
    return v.reshape(-1, 3)


shapes = [k for k in kb[1:] if k.name != 'Flat triangles 42']
delta = np.stack([carry((key(k) - key(kb[0])) @ T.T) for k in shapes]).astype(np.float16)


def attr(name, n, field='color'):
    a = L.data.attributes[name]
    v = np.empty(len(a.data) * n, np.float32)
    a.data.foreach_get(field, v)
    return v.reshape(-1, n)


zones = carry(attr('Skin zones 41', 4))[:, :3]
fingers = carry(attr('Skin fingers 41', 4))
tone = carry(attr('MC11_tone', 3, 'vector'))

# ------------------------------------------------------------ bones (a bendy bone counts as one bone per piece)
DEF = [g.name for g in L.vertex_groups]
bones, start = [], {}
for n in DEF:
    b = rig.data.bones[n]
    start[n] = len(bones)
    bones += [(n, i) for i in (range(b.bbone_segments + 1) if b.bbone_segments > 1 else (None,))]
W = np.zeros((len(rest), len(DEF)), np.float32)
for v in L.data.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
W = carry(W)
full = np.zeros((len(pos), len(bones)), np.float32)
for j, n in enumerate(DEF):
    p = rig.pose.bones[n]
    if p.bone.bbone_segments > 1:
        for i in np.flatnonzero(W[:, j] > 1e-4):
            k, f = p.bbone_segment_index(Vector(pos[i]))          # (a point in the rig's space)
            full[i, start[n] + k] += W[i, j] * (1 - f)
            full[i, start[n] + min(k + 1, p.bone.bbone_segments)] += W[i, j] * f
    else:
        full[:, start[n]] += W[:, j]
bi = np.argsort(-full, axis=1)[:, :INFLUENCES]
bw = np.take_along_axis(full, bi, 1)
print('weight left out, most', float((full.sum(1) - bw.sum(1)).max()))
bw /= np.maximum(bw.sum(1, keepdims=True), 1e-6)

# ------------------------------------------------------------ pictures
s.render.engine = 'CYCLES'
s.cycles.samples = 4
s.cycles.device = 'CPU'
s.render.bake.margin = 12


def bake(name, ob, kind, noncolor=False, highres=None):
    img = bpy.data.images.new(name, PICTURE, PICTURE, alpha=False)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    mt = ob.data.materials[0]
    nd = mt.node_tree.nodes.new('ShaderNodeTexImage')
    nd.image = img
    for x in mt.node_tree.nodes:
        x.select = False
    nd.select = True
    mt.node_tree.nodes.active = nd
    for x in s.objects:
        x.select_set(False)
    ob.select_set(True)
    if highres:
        highres.select_set(True)
    bpy.context.view_layer.objects.active = ob
    kw = dict(use_selected_to_active=True, cage_extrusion=0.01, max_ray_distance=0.03) if highres else {}
    if kind == 'DIFFUSE':
        kw['pass_filter'] = {'COLOR'}
    bpy.ops.object.bake(type=kind, use_clear=True, **kw)
    img.filepath_raw = os.path.join(OUT, name + '.png')
    img.file_format = 'PNG'
    img.save()
    mt.node_tree.nodes.remove(nd)
    print('picture', name, flush=True)


plain = bpy.data.materials.new('mh plain')
plain.use_nodes = True
low.data.materials.clear()
low.data.materials.append(plain)
for x in (L, H):
    x.hide_render = True
bake('colour', src, 'DIFFUSE')
bake('roughness', src, 'ROUGHNESS', True)
bake('relief', low, 'NORMAL', True, high)

np.savez_compressed(os.path.join(OUT, 'hand.npz'), pos=pos, corner=corner, uv=uv, bi=bi.astype(np.int16), bw=bw,
                    shape_names=np.array([k.name for k in shapes]), shapes=delta, zones=zones.astype(np.float32),
                    fingers=fingers.astype(np.float32), tone=tone.astype(np.float32),
                    wrist=np.array(rig.data.bones['hand.R'].head_local, np.float32), unit_cm=np.float32(18.0))

# ------------------------------------------------------------ movements
for x in (src, high, low):
    bpy.data.objects.remove(x)
H.hide_viewport = True
rig.animation_data.action = action
if slot:
    rig.animation_data.action_slot = slot
restinv = {n: rig.data.bones[n].matrix_local.inverted() for n in DEF}
bend_nodes = [mat.node_tree.nodes['Living41 bend ' + k] for k in ('f_index', 'f_middle', 'f_ring', 'f_pinky', 'thumb')]
N = s.frame_end
mats = np.zeros((N, len(bones), 3, 4), np.float32)
vals = np.zeros((N, len(shapes)), np.float32)
bends = np.zeros((N, 5), np.float32)
rd = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
segrest = {(n, i): rig.pose.bones[n].bbone_segment_matrix(i, rest=True).inverted() for n, i in bones if i is not None}
check = {}
for f in range(1, N + 1):
    s.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    pb = rig.evaluated_get(dg).pose.bones
    for j, (n, i) in enumerate(bones):
        M = pb[n].matrix @ restinv[n] if i is None else \
            pb[n].matrix @ pb[n].bbone_segment_matrix(i, rest=False) @ segrest[(n, i)] @ restinv[n]
        mats[f - 1, j] = np.array(M)[:3]
    ks = L.evaluated_get(dg).data.shape_keys or L.data.shape_keys
    vals[f - 1] = [ks.key_blocks[k.name].value for k in shapes]
    me_ = mat.evaluated_get(dg).node_tree.nodes
    bends[f - 1] = [me_[x.name].outputs[0].default_value for x in bend_nodes]
    if f in (1, 60, 117, 270, 900, 1420, 1700, 3000, 3900):
        check[str(f)] = points(L)[::7].astype(np.float32)
marks = sorted((m.frame, m.name) for m in s.timeline_markers)
np.savez_compressed(os.path.join(OUT, 'moves.npz'), fps=np.int32(s.render.fps), mats=mats, shapes=vals, bends=bends,
                    mark_frame=np.array([a for a, _ in marks], np.int32), mark_name=np.array([b for _, b in marks]))
np.savez_compressed(os.path.join(OUT, '_check.npz'), **check)
print('DONE', len(pos), 'points', len(bones), 'bones', N, 'frames', flush=True)
