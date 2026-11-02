"""Run on a private copy of Simple Blender.blend, never on the live scene.

blender --background COPY.blend --python tests/blender/red_path_speed.py -- REPO
"""
import importlib.util
import hashlib
from array import array
import json
from pathlib import Path
import sys

import bpy


root = Path(sys.argv[sys.argv.index('--') + 1])
spec = importlib.util.spec_from_file_location('red_path_speed', root / 'tools/red_path_speed.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print('Loaded private path-speed fixture', flush=True)
path = bpy.data.objects[module.PATH]
follower = bpy.data.objects[module.FOLLOWER]
rig = bpy.data.objects['SH020_Movement.Red.Control.Red.Rig']
constraint = follower.constraints[module.CONSTRAINT]
# Evaluate the original controls and skeleton in a minimal temporary scene, so
# paint/crowd geometry cannot obscure the placement and pose regression.
scene = bpy.data.scenes.new('Path speed verification')
scene.frame_end = 1000
for obj in [path, follower, rig]:
    while obj is not None:
        if obj.name not in scene.objects:
            scene.collection.objects.link(obj)
        obj = obj.parent
bpy.context.window.scene = scene
for other in list(bpy.data.scenes):
    if other != scene:
        bpy.data.scenes.remove(other)
# Asset provenance properties point to source collections/objects. Remove the
# unrelated objects in this unsaved fixture too, preventing indirect geometry
# dependencies while retaining the real path, rig, parent chain and actions.
kept = set(scene.objects)
for obj in list(bpy.data.objects):
    if obj not in kept:
        bpy.data.objects.remove(obj, do_unlink=True)
print('Evaluating controls and skeleton only', flush=True)


def animation_signature():
    digest = hashlib.sha256()
    for action in bpy.data.actions:
        digest.update(action.name.encode())
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        digest.update(repr((bag.slot_handle, fc.data_path,
                                           fc.array_index, fc.extrapolation)).encode())
                        count = len(fc.keyframe_points)
                        for name in ['co', 'handle_left', 'handle_right']:
                            values = array('f', [0]) * (count * 2)
                            fc.keyframe_points.foreach_get(name, values)
                            digest.update(values)
                        for name in ['interpolation', 'handle_left_type', 'handle_right_type']:
                            values = array('i', [0]) * count
                            fc.keyframe_points.foreach_get(name, values)
                            digest.update(values)
    return digest.hexdigest()


def sample(frame):
    scene.frame_set(int(frame), subframe=frame - int(frame))
    bpy.context.view_layer.update()
    return (constraint.offset_factor,
            tuple(v for row in follower.matrix_world for v in row),
            tuple(v for bone in rig.pose.bones for row in bone.matrix_basis for v in row))


signature = animation_signature()
max_pose_error = 0.0
frames = [1, 101, 201, 375.5, 500, 750, 1000]
baseline = {frame: sample(frame) for frame in frames}
route_points = {frame: sample(frame)[1] for frame in [201, 401, 750]}
for speed in [0.0, 0.5, 1.0, 2.0]:
    print('Checking path speed', speed, flush=True)
    module.install(speed)
    for frame in frames:
        progress, position, pose = sample(frame)
        expected = min(1.0, max(0.0, baseline[frame][0] * speed))
        assert abs(progress - expected) < 1e-6, (speed, frame, progress, expected)
        pose_error = max(abs(a-b) for a, b in zip(pose, baseline[frame][2]))
        max_pose_error = max(max_pose_error, pose_error)
        assert pose_error < 1e-5, ('Body pose changed', speed, frame, pose_error)
        if speed == 1:
            assert max(abs(a-b) for a, b in zip(position, baseline[frame][1])) < 1e-5
    assert animation_signature() == signature, 'Animation keys or handles changed'

# Actual follower transform reaches the original frame-401 position at 201,
# and the original endpoint at 375.5, then holds there.
for current, original in [(101, 201), (201, 401), (375.5, 750), (500, 750)]:
    actual = sample(current)[1]
    assert max(abs(a-b) for a, b in zip(actual, route_points[original])) < 1e-4
assert len([v for v in follower.animation_data.drivers[0].driver.variables
            if v.name == 'speed']) == 1
assert follower.animation_data.drivers[0].driver.is_valid
print('RED_PATH_SPEED_PASS ' + json.dumps({'speeds': [0, 0.5, 1, 2],
      'frames': frames, 'all_actions_unchanged': True,
      'max_body_pose_error': max_pose_error}))
