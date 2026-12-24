"""Paints the hands' skin into plain pictures for the live view (colour, relief, roughness).

    blender -b --factory-startup -P own_hands_bake.py -- <folder with own_hands.blend> <R or L>
"""
import os
import sys

import bpy

FOLDER, SIDE = sys.argv[sys.argv.index('--') + 1:][:2]
with bpy.data.libraries.load(os.path.join(FOLDER, 'own_hands.blend')) as (src, dst):
    dst.objects = [f'OwnHand{SIDE}', f'OwnRig{SIDE}']
for ob in dst.objects:
    bpy.context.scene.collection.objects.link(ob)
hand = bpy.data.objects[f'OwnHand{SIDE}']
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
for kind in ('OPTIX', 'CUDA'):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        sc.cycles.device = 'GPU'
        break
    except TypeError:
        pass
sc.cycles.samples = 4
nt = hand.data.materials[0].node_tree
node = nt.nodes.new('ShaderNodeTexImage')
hand.data.uv_layers.active = hand.data.uv_layers['UVMap']
for o in bpy.context.scene.objects:
    o.select_set(o is hand)
bpy.context.view_layer.objects.active = hand
for kind, name, size in (('DIFFUSE', 'colour', 4096), ('NORMAL', 'relief', 4096), ('ROUGHNESS', 'rough', 2048)):
    im = bpy.data.images.new(name, size, size)
    if kind != 'DIFFUSE':
        im.colorspace_settings.name = 'Non-Color'
    node.image = im
    nt.nodes.active = node
    kw = dict(pass_filter={'COLOR'}) if kind == 'DIFFUSE' else {}
    bpy.ops.object.bake(type=kind, margin=12, use_clear=True, **kw)
    im.filepath_raw = os.path.join(FOLDER, f'{name}_{SIDE}.jpg')
    im.file_format = 'JPEG'
    im.save(quality=92)
    print('CHK', im.filepath_raw, flush=True)
