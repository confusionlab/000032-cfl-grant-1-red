"""Export the real Red mesh/rest rig in an isolated background Blender process.

Never save the artist file. Output files must live outside the source folder.
"""
import argparse
import bpy
import hashlib
import json
from pathlib import Path
import sys
from mathutils import Matrix

p = argparse.ArgumentParser()
p.add_argument('--source', required=True)
p.add_argument('--output', required=True)
args = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
source, output = Path(args.source).resolve(), Path(args.output).resolve()
if output == source.parent or source.is_relative_to(output):
    raise ValueError('Export to a separate library folder, never the source directory.')
output.mkdir(parents=True, exist_ok=True)
before = hashlib.sha256(source.read_bytes()).hexdigest()
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
rig = bpy.data.objects.get('Red.Rig')
if not rig or rig.type != 'ARMATURE':
    raise ValueError('The source has no unique Red.Rig asset.')
meshes = [o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers)]
if not meshes:
    raise ValueError('Red has no skinned meshes.')
inverse = rig.matrix_world.inverted_safe()
transforms = {o: inverse @ o.matrix_world for o in meshes}
rig.parent = None
rig.matrix_world = Matrix.Identity(4)
rig.animation_data_clear()
rig.data.pose_position = 'POSE'
for bone in rig.pose.bones:
    bone.matrix_basis = Matrix.Identity(4)
for mesh in meshes:
    mesh.parent = None
    mesh.matrix_world = transforms[mesh]
    mesh.animation_data_clear()
    # Paint geometry belongs to the render workflow; the motion viewer uses the
    # actual underlying character mesh with its original material and skin.
    for modifier in list(mesh.modifiers):
        if modifier.type != 'ARMATURE':
            mesh.modifiers.remove(modifier)
scene = bpy.data.scenes.new('Red Motion Library')
bpy.context.window.scene = scene
for obj in [rig, *meshes]:
    scene.collection.objects.link(obj)
    obj.hide_viewport = False
    obj.hide_render = False
    obj.hide_set(False)
    obj.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=str(output / 'red.glb'), export_format='GLB', use_selection=True,
                          use_active_scene=True, export_animations=False, export_yup=True, export_extras=False)
bpy.data.libraries.write(str(output / 'red-model.blend'), {rig, *meshes}, fake_user=True)
if hashlib.sha256(source.read_bytes()).hexdigest() != before:
    raise RuntimeError('Source changed while exporting. Inspect it before using this snapshot.')
(output / 'red-source.json').write_text(json.dumps({'source': str(source), 'sha256': before,
    'rig': rig.name, 'meshes': [m.name for m in meshes], 'bones': len(rig.data.bones),
    'sourcePreserved': True}, indent=2), encoding='utf-8')
print('RED_MOCAP_ASSET_READY', output, flush=True)
