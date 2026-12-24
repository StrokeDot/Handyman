"""Makes the small file with the owner's own hands that MotionCraft shows (own_hands.blend).

    blender -b --disable-autoexec <the hands' book file> -P own_hands_export.py -- <templates folder> <output folder>

Only reads the book file. Written for `Book_Both_Hands_Anatomy_fixed.blend` (3D hands). In the new file:
both hands (the light mesh, its flesh shapes, its real skin) on a flat skeleton of the 24 bones that bend the
skin (own_hands.py sets each bone's place, frame by frame), their arm hair, the ring, the strap and its loop.
The owner's hand data is private: the output folder is on this PC only, never committed or shipped.
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

SRC, OUT = sys.argv[sys.argv.index('--') + 1:][:2]
O = bpy.data.objects
RIG = {'R': 'Right hand | Pose Controls.001', 'L': 'Left hand | Pose Controls.001'}
PRESS = 'Press kept | left hand'
H = np.load(os.path.join(SRC, 'hands.npz'))
META = json.loads(H['meta'].tobytes())
made, extra = [], {}


def new(name, data, parent=None):
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    made.append(ob)
    return ob


def coords(seq, attr='co'):
    v = np.empty(len(seq) * 3, 'f')
    seq.foreach_get(attr, v)
    return v.reshape(-1, 3)


def flat_rig(side, src):
    arm = bpy.data.armatures.new(f'OwnRig{side}')
    ob = new(f'OwnRig{side}', arm)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    for n in META[side]['bones']:
        b, e = src.data.bones[n], arm.edit_bones.new(n)
        e.head, e.tail = (0, 0, 0), (0, b.length, 0)
        e.matrix = b.matrix_local
        e.length = b.length
    bpy.ops.object.mode_set(mode='OBJECT')
    worst = max(abs(arm.bones[n].matrix_local[i][j] - src.data.bones[n].matrix_local[i][j])
                for n in META[side]['bones'] for i in range(4) for j in range(4))
    print('CHK rig', side, 'bones', len(arm.bones), 'worst', round(worst, 6))
    return ob


def make_hand(side):
    src, rig_src = O[f'Hand.{side} | light'], O[RIG[side]]
    keep = {k.name: coords(k.data) - coords(k.relative_key.data) for k in src.data.shape_keys.key_blocks[1:]
            if k.name in META[side]['shapes'] or k.name == PRESS}
    me = src.data.copy()
    me.name = f'OwnHand{side}'
    rig = flat_rig(side, rig_src)
    ob = new(f'OwnHand{side}', me, rig)
    ob.shape_key_clear()
    pos = H[f'{side}_skin_pos']
    me.vertices.foreach_set('co', pos.ravel())
    for g in src.vertex_groups:
        ob.vertex_groups.new(name=g.name)
    if PRESS in keep:
        i = np.where(np.abs(keep[PRESS]).max(1) > 1e-6)[0]
        extra.update(press_idx=i.astype(np.int32), press_d=keep[PRESS][i])
    ob.shape_key_add(name='Basis', from_mix=False)
    for i, n in enumerate(META[side]['shapes'] + ([PRESS] if PRESS in keep else [])):
        k = ob.shape_key_add(name=f'S{i:02d}' if n != PRESS else 'Press', from_mix=False)
        k.slider_min, k.slider_max = -10.0, 10.0
        k.data.foreach_set('co', (pos + keep[n]).ravel())
        k.value = 0.0
    loc = rig_src.matrix_world.inverted() @ src.matrix_world
    ob.matrix_parent_inverse = Matrix()
    ob.matrix_basis = loc
    ob['loc'] = [x for r in loc for x in r]
    m = ob.modifiers.new('Skeleton', 'ARMATURE')
    m.object, m.use_deform_preserve_volume = rig, True
    ob.data.materials.clear()
    mat = src.material_slots[0].material.copy()
    mat.name = f'OwnSkin{side}'
    for n in mat.node_tree.nodes:                  # an open hand; the bends are set per frame
        if n.type == 'VALUE' and n.name.startswith('Living41 bend'):
            n.outputs[0].default_value = 0.0
    ob.data.materials.append(mat)
    make_hair(side, ob, pos)
    return ob


def frames_of(p, tri):
    """The hair's own frame on three skin points, as its nodes work it out: (origin, x, y, z)."""
    a, b, c = (p[tri[:, i]] for i in range(3))
    unit = lambda v: v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-20)  # noqa: E731
    x = unit(b - a)
    z = unit(np.cross(x, c - a))
    return a, x, np.cross(z, x), z


def make_hair(side, hand, pos):
    """The arm hair stands on the full-detail skin; the light skin has fewer points, so each hair gets
    the nearest light triangle and its place on it is worked out again, in the hand's rest shape."""
    from mathutils.bvhtree import BVHTree
    src, full = O[f'Arm hair 2 | {side}'], O[f'Hand.{side} | full detail']
    light = O[f'Hand.{side} | light']
    keys = full.data.shape_keys.key_blocks
    base = coords(keys[0].data)
    if 'Skin 2 | clean' in keys:
        k = keys['Skin 2 | clean']
        base = base + coords(k.data) - coords(k.relative_key.data)
    # both meshes and the hair share one rest space (the light hand is the full one with fewer points)
    print('CHK same space', side, [round(float(x), 3) for x in np.ptp(base, 0) / np.ptp(pos, 0)],
          [round(float(x), 4) for x in (base.min(0) - pos.min(0)) / np.ptp(pos, 0)])
    cu = src.data.copy()
    cu.name = f'OwnHair{side}'
    v = np.empty((3, len(cu.curves)), np.int32)
    for i in range(3):
        cu.attributes[f'v{i}'].data.foreach_get('value', v[i])
    first = np.array([c.first_point_index for c in cu.curves])
    size = np.array([c.points_length for c in cu.curves])
    owner = np.repeat(np.arange(len(first)), size)
    stand = np.empty(len(cu.points) * 3, 'f')
    cu.attributes['stand'].data.foreach_get('vector', stand)
    stand = stand.reshape(-1, 3)
    a, x, y, z = frames_of(base, v.T)
    p = a[owner] + (x[owner] * stand[:, :1] + y[owner] * stand[:, 1:2] + z[owner] * stand[:, 2:])
    tris = H[f'{side}_skin_corner'].reshape(-1, 3)
    bvh = BVHTree.FromPolygons([tuple(q) for q in pos], [tuple(int(i) for i in t) for t in tris])
    near = [bvh.find_nearest(tuple(q)) for q in a]
    tri = tris[np.array([n[2] for n in near])]
    gap = np.array([n[3] for n in near])
    a2, x2, y2, z2 = frames_of(pos.astype(float), tri)
    d = p - a2[owner]
    local = np.stack([(d * ax[owner]).sum(1) for ax in (x2, y2, z2)], 1)
    print('CHK hair', side, 'hairs', len(first), 'root to skin, share of the hand: median',
          float(np.median(gap) / np.ptp(pos, 0).max()), 'worst', float(gap.max() / np.ptp(pos, 0).max()))
    for i in range(3):
        cu.attributes[f'v{i}'].data.foreach_set('value', tri[:, i].astype(np.int32))
    cu.attributes['stand'].data.foreach_set('vector', local.astype('f').ravel())
    ob = new(f'OwnHair{side}', cu)
    ng = src.modifiers[0].node_group.copy()
    ng.name = f'OwnHair{side}'
    for n in ng.nodes:
        if n.type == 'OBJECT_INFO':
            n.inputs['Object'].default_value = hand
            n.transform_space = 'ORIGINAL'          # both in the hand's own space
    ob.modifiers.new('On the skin', 'NODES').node_group = ng


def smaller(limit, names=None):
    done = set()
    for ob in made:
        for s in ob.material_slots:
            for n in (s.material.node_tree.nodes if s.material and s.material.node_tree else []):
                im = getattr(n, 'image', None)
                if im is None or im.name in done or im.is_float:
                    continue
                done.add(im.name)
                if max(im.size) > limit(im.name):
                    k = limit(im.name) / max(im.size)
                    im.scale(int(im.size[0] * k), int(im.size[1] * k))
                im.file_format = 'JPEG'
                im.pack()
                print('CHK picture', im.name, tuple(im.size), round(im.packed_file.size / 1e6, 1), 'MB')


def main():
    os.makedirs(OUT, exist_ok=True)
    for s in 'RL':
        make_hand(s)
    ring_src = O['Wedding ring | right ring finger']
    ring = new('OwnRing', ring_src.data.copy())
    ring.data.shape_keys and ring.shape_key_clear()
    for name, src in (('OwnStrap', 'Long strap | fast'), ('OwnKeeper', 'Long strap keeper')):
        me = O[src].data.copy()
        ob = new(name, me)
        if me.shape_keys:
            ob.shape_key_clear()
        me.materials.clear()
        if name == 'OwnStrap':
            me.calc_loop_triangles()
            loops = np.array([t.loops[:] for t in me.loop_triangles])
            vert, uv = np.empty(len(me.loops), np.int32), np.empty(len(me.loops) * 2, 'f')
            me.loops.foreach_get('vertex_index', vert)
            me.uv_layers.active.data.foreach_get('uv', uv)
            extra.update(strap_corner=vert[loops.ravel()], strap_uv=uv.reshape(-1, 2)[loops.ravel()])
        print('CHK', name, len(me.vertices))
    np.savez_compressed(os.path.join(OUT, 'extra.npz'), **extra)
    bpy.context.preferences.filepaths.save_version = 0
    smaller(lambda n: 2048 if n.startswith('texture_pbr') else 4096)
    path = os.path.join(OUT, 'own_hands.blend')
    bpy.data.libraries.write(path, set(made), fake_user=True, compress=True)
    print('CHK wrote', path, round(os.path.getsize(path) / 1e6), 'MB')


main()
