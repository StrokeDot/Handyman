"""The owner's own hands in the Blender render (own_hands.py says where everything is at each frame).

Runs inside Blender. The hands come from own_hands.blend in the private folder: a skeleton of 24 separate
bones per hand, so a saved .blend holds plain bone keyframes.
"""
import os

import bpy
import numpy as np
from mathutils import Matrix

import own_hands


class OwnHands:
    def __init__(self, job, sc, root, strap):
        o = job['own_hands']
        self.player = own_hands.Player(sc, strap=strap, where=o['folder'])
        want = [n for s, on in (('R', o['right']), ('L', o['left'])) if on
                for n in (f'OwnRig{s}', f'OwnHand{s}', f'OwnHair{s}')]
        want += ['OwnRing'] if o['right'] and o['ring'] else []
        want += ['OwnStrap'] if strap else []
        with bpy.data.libraries.load(os.path.join(o['folder'], 'own_hands.blend')) as (_src, dst):
            dst.objects = list(want)
        self.ob = {ob.name.split('.')[0]: ob for ob in dst.objects}
        self.sides = {}
        for name, ob in self.ob.items():
            bpy.context.scene.collection.objects.link(ob)
            ob.use_fake_user = False
            if name.startswith('OwnHair'):
                ob.parent = self.ob['OwnHand' + name[-1]]         # its nodes give points in the hand's own space
            elif not name.startswith('OwnHand'):
                ob.parent = root
            ob.matrix_parent_inverse = Matrix()
        for s in 'RL':
            rig, hand = self.ob.get(f'OwnRig{s}'), self.ob.get(f'OwnHand{s}')
            if rig is None:
                continue
            for b in rig.pose.bones:
                b.rotation_mode = 'QUATERNION'
            rig.rotation_mode = 'QUATERNION'
            loc = np.array(hand['loc'], float).reshape(4, 4)
            rest = np.array([np.array(b.bone.matrix_local) for b in rig.pose.bones])
            self.sides[s] = (rig, hand.data.shape_keys.key_blocks, loc, np.linalg.inv(loc), rest, np.linalg.inv(rest))

        if bpy.context.scene.render.engine != 'CYCLES':
            self._thin_hair(job)

    def _thin_hair(self, job):
        """The quick render draws every hair at least one pixel wide, far wider than it is, so the arm
        looked like fur: let as much of the skin through as a hair that fine would."""
        for name, ob in self.ob.items():
            if not name.startswith('OwnHair') or not ob.data.materials:
                continue
            mat = ob.data.materials[0]
            if mat.get('thin'):
                continue
            mat['thin'] = True
            nt = mat.node_tree
            out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
            hair = out.inputs['Surface'].links[0].from_socket
            clear, mix = nt.nodes.new('ShaderNodeBsdfTransparent'), nt.nodes.new('ShaderNodeMixShader')
            mix.inputs[0].default_value = min(0.10 * float(job['width']) / 960.0, 0.5)
            nt.links.new(clear.outputs[0], mix.inputs[1])
            nt.links.new(hair, mix.inputs[2])
            nt.links.new(mix.outputs[0], out.inputs['Surface'])
            mat.surface_render_method = 'DITHERED'
            mat.use_transparent_shadow = True

    def show(self, on):
        for ob in self.ob.values():
            if ob.name.split('.')[0] != 'OwnStrap':
                ob.hide_render = not on

    def apply(self, p):
        """Puts hands, ring and strap where player.at() says."""
        self.show(p['away'] < 1.0)
        for s, (rig, keys, loc, unloc, rest, unrest) in self.sides.items():
            m = np.tile(np.eye(4), (len(rest), 1, 1))
            m[:, :3] = p[s + '_skin_mats']
            x = m[0] @ unloc                                     # the first bone at rest; the others beside it
            rig.matrix_basis = Matrix(x.tolist())
            basis = unrest @ (np.linalg.inv(x) @ m @ unloc) @ rest
            for b, mat in zip(rig.pose.bones, basis):
                b.matrix_basis = Matrix(mat.tolist())
            for i, v in enumerate(p[s + '_shapes']):
                keys[f'S{i:02d}'].value = float(v)
            if 'Press' in keys:
                keys['Press'].value = float(p['press'])
        if 'OwnRing' in self.ob:
            self.ob['OwnRing'].matrix_basis = Matrix(np.vstack([p['ring'], [0, 0, 0, 1]]).tolist())
        if 'OwnStrap' in self.ob and p['strap'] is not None:
            me = self.ob['OwnStrap'].data
            me.vertices.foreach_set('co', np.asarray(p['strap'], np.float32).ravel())
            me.update()
