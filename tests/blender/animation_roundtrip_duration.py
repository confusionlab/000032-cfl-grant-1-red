"""FBX timing regression: shorter data with longer playback padding, not retiming."""
from pathlib import Path
import json
import sys
import tempfile

import bpy

repo = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(repo / 'blender/addons/animation_roundtrip'))
from worker import import_rig, retarget

assert not bpy.data.filepath, 'Run this fixture in an empty background Blender process'
output = Path(tempfile.mkdtemp(prefix='animation-duration-regression-'))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
bpy.ops.object.armature_add()
source = bpy.context.object
scene = bpy.context.scene
bone = source.pose.bones[0]
for frame in range(7):
    bone.location.x = frame * .1
    bone.keyframe_insert('location', frame=frame)


def export(name, count, fps=30):
    bpy.ops.object.select_all(action='DESELECT')
    source.select_set(True)
    bpy.context.view_layer.objects.active = source
    scene.render.fps = fps
    scene.frame_start, scene.frame_end = 0, count - 1
    path = output / name
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'ARMATURE'},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0)
    return path


short = export('short.fbx', 3)
long = export('long.fbx', 7)
wrong_fps = export('wrong-fps.fbx', 3, 24)
scene.render.fps = 30
rig = import_rig(short, ['Bone'], 30, 35, allow_hold=True, native_frames=3, expected_fps=30)
assert list(rig.animation_data.action.frame_range) == [30, 32]
poses = {}
for frame in range(30, 36):
    scene.frame_set(frame)
    poses[frame] = (rig.matrix_world @ rig.pose.bones['Bone'].matrix).translation.copy()
assert (poses[30] - poses[32]).length > .1, 'Authored clip was lost'
assert all((poses[frame] - poses[32]).length < 1e-6 for frame in (33, 34, 35)), 'Tail was stretched instead of held'
for label, path, kwargs, expected in [
    ('baseline', short, {}, 'Clip length differs'),
    ('longer', long, {'allow_hold': True}, 'cannot be truncated safely'),
    ('fps', wrong_fps, {'allow_hold': True, 'expected_fps': 30}, 'Frame rate changed'),
    ('native_count', short, {'allow_hold': True, 'native_frames': 4}, 'differs from native')
]:
    scene.render.fps = 30
    try:
        import_rig(path, ['Bone'], 30, 35, **kwargs)
        raise AssertionError(label + ' should have failed')
    except ValueError as exc:
        assert expected in str(exc), (label, str(exc))
# A different native rest length plus moving source joints makes calibration
# frame-dependent. Holding raw FBX alone must not replay later source blocking.
bpy.ops.object.armature_add()
target = bpy.context.object
bpy.ops.object.mode_set(mode='EDIT')
parent = target.data.edit_bones[0]
parent.head, parent.tail = (0, 0, 0), (0, 1, 0)
child = target.data.edit_bones.new('Child')
child.head, child.tail, child.parent = (0, 1, 0), (0, 2, 0), parent
bpy.ops.object.mode_set(mode='OBJECT')
for frame in range(30, 36):
    for name, factor in [('Bone', .15), ('Child', -.25)]:
        pose = target.pose.bones[name]
        pose.rotation_mode = 'XYZ'
        pose.rotation_euler.z = factor * (frame - 30)
        pose.keyframe_insert('rotation_euler', frame=frame)
native = target.copy()
native.data = target.data.copy()
scene.collection.objects.link(native)
slot = native.animation_data.action_slot.identifier
native.animation_data.action = native.animation_data.action.copy()
native.animation_data.action_slot = native.animation_data.action.slots[slot]
bpy.context.view_layer.objects.active = native
bpy.ops.object.mode_set(mode='EDIT')
native.data.edit_bones['Child'].head.y = 1.1
native.data.edit_bones['Child'].tail.y = 2.1
bpy.ops.object.mode_set(mode='OBJECT')
calibration = output / 'calibration'
calibration.mkdir()
for name, last in [('baseline.fbx', 35), ('short.fbx', 32)]:
    bpy.ops.object.select_all(action='DESELECT')
    native.select_set(True)
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 30, last
    bpy.ops.export_scene.fbx(filepath=str(calibration / name), use_selection=True, object_types={'ARMATURE'},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0)
scene.frame_end = 35
result = retarget(calibration, {'start': 30, 'end': 35, 'fps': 30}, calibration / 'short.fbx',
                  scene, target, calibration / 'returned.blend', native_frames=3)
held = {}
for frame in range(32, 36):
    scene.frame_set(frame)
    matrices = {b.name: target.matrix_world @ b.matrix for b in target.pose.bones}
    if frame == 32:
        held = {name: matrix.copy() for name, matrix in matrices.items()}
    assert all((matrix.translation - held[name].translation).length < 1e-5 for name, matrix in matrices.items())
assert result['returned_frames'] == 3 and result['held_frames'] == 3
print('DURATION_REGRESSION', json.dumps({'passed': True, 'calibrated_tail_held': True, 'output': str(output)}), flush=True)
