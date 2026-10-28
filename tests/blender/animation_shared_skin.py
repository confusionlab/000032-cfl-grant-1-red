"""Linked mesh/armature export regression. Run in an empty background Blender."""
import json
from pathlib import Path
import sys
import tempfile

import bpy

repo = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(repo/'blender/addons/animation_roundtrip'))
from worker import export
from common import character_info

assert not bpy.data.filepath, 'Use an empty disposable Blender process'
scene = bpy.context.scene
scene.render.fps = 30
scene.render.fps_base = 1
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.object.armature_add()
first = bpy.context.object
first.name = 'Black'
first.data.bones[0].name = 'mixamorig:Hips'
mesh = bpy.data.meshes.new('Shared skin')
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
rigs, skins = [], []
for index, name in enumerate(('Black', 'Red', 'Unsent')):
    rig = first if index == 0 else bpy.data.objects.new(name, first.data)
    if index:
        scene.collection.objects.link(rig)
    bpy.context.view_layer.update()
    rig.location.x = index * 4
    skin = bpy.data.objects.new(name+' skin', mesh)
    scene.collection.objects.link(skin)
    skin.parent = rig
    modifier = skin.modifiers.new('Armature', 'ARMATURE')
    modifier.object = rig
    if not skin.vertex_groups:
        skin.vertex_groups.new(name='mixamorig:Hips').add([0, 1, 2], 1, 'REPLACE')
    for frame, value in ((1, 0), (5, (index+1)*.4)):
        rig.pose.bones[0].location.z = value
        rig.pose.bones[0].keyframe_insert('location', frame=frame)
    rigs.append(rig)
    skins.append(skin)

def vertices(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.matrix_world @ vertex.co for vertex in evaluated.data.vertices]

expected = {}
for frame in (1, 5):
    scene.frame_set(frame)
    expected[frame] = {skin.name: vertices(skin) for skin in skins[:2]}
output = Path(tempfile.mkdtemp(prefix='roundtrip-shared-skin-'))
meta = dict(start=1, end=5, characters=[character_info(r) for r in rigs[:2]])
export(output, meta, scene, rigs[0])
assert skins[0].data != skins[1].data != mesh
assert skins[2].data == mesh and skins[2].vertex_groups[0].name == 'mixamorig:Hips'
assert rigs[2].data.bones[0].name == 'mixamorig:Hips'
for skin, rig in zip(skins[:2], rigs[:2]):
    assert skin.vertex_groups[0].name in rig.data.bones, 'Skin lost its matching bone'

# Verify actual FBX skinning, independently of baseline-subtraction pose tests.
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.import_scene.fbx(filepath=str(output/'blocking.fbx'), use_anim=True, anim_offset=0)
maximum = 0
for frame in (1, 5):
    scene.frame_set(frame)
    for name, points in expected[frame].items():
        skin = bpy.data.objects[name]
        assert any(m.type == 'ARMATURE' and m.object for m in skin.modifiers), 'FBX has no skin'
        actual = vertices(skin)
        assert len(actual) == len(points)
        maximum = max(maximum, max((a-b).length for a, b in zip(actual, points)))
assert maximum < 1e-5, maximum
print('SHARED_SKIN_VERIFIED', json.dumps(dict(max_vertex_error_m=maximum, output=str(output))), flush=True)
