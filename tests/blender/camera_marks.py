"""Isolated real-Blender integration check; never opens or saves artist files."""
import bpy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from camera_marks import action_curves, discover_scene_marks

scene = bpy.data.scenes.new('CameraMarkFixture')
bpy.context.window.scene = scene
scene.frame_start, scene.frame_end = 1, 120

def camera(name):
    obj = bpy.data.objects.new(name, bpy.data.cameras.new(name + '.Lens'))
    scene.collection.objects.link(obj)
    return obj

def curves(owner):
    return [curve for _, curve in action_curves(owner.animation_data.action, owner.animation_data.action_slot)]

def constant(owner, path=None):
    for curve in curves(owner):
        if path is None or curve.data_path == path:
            for key in curve.keyframe_points:
                key.interpolation = 'CONSTANT'

main = camera('Main')
other = camera('Inactive')
parent = bpy.data.objects.new('CameraParent', None)
scene.collection.objects.link(parent)
main.parent = parent
scene.camera = main
for frame, x in [(1, 0), (20, 5)]:
    parent.location.x = x
    parent.keyframe_insert('location', frame=frame)
constant(parent)
for frame, lens in [(1, 35), (30, 70)]:
    main.data.lens = lens
    main.data.keyframe_insert('lens', frame=frame)
constant(main.data)
for frame, x in [(1, 0), (90, 1)]:
    main.location.x = x
    main.keyframe_insert('location', frame=frame)
main.rotation_mode = 'QUATERNION'
for frame, w in [(1, 1), (40, -1)]:
    main.rotation_quaternion = (w, 0, 0, 0)
    main.keyframe_insert('rotation_quaternion', frame=frame)
constant(main, 'rotation_quaternion')
for frame, x in [(1, 0), (15, 5)]:
    other.location.x = x
    other.keyframe_insert('location', frame=frame)
constant(other)
marker = scene.timeline_markers.new('Switch', frame=70)
marker.camera = other
scene.timeline_markers.new('Start', frame=1).camera = main
scene.camera = main
dg = bpy.context.evaluated_depsgraph_get()
before = discover_scene_marks(scene, dg)
assert [mark['frame'] for mark in before] == [1, 20, 30, 70], before
parent_mark = before[1]
for curve in curves(parent):
    curve.keyframe_points[1].co.x = 25
    curve.update()
after = discover_scene_marks(scene, dg)
assert [mark['frame'] for mark in after] == [1, 25, 30, 70], after
assert parent_mark['markId'] == after[1]['markId'], 'Retime must preserve the parameter mark identity'
assert after[0]['frameRange'] == [1, 24]
assert after[1]['frameRange'] == [25, 29]

# A scaled NLA strip maps source key timing into scene timing.
scene.timeline_markers.remove(marker)
scene.camera = main
action = parent.animation_data.action
parent.animation_data.action = None
track = parent.animation_data.nla_tracks.new()
strip = track.strips.new('Parent retime', 40, action)
strip.scale = 2
nla = discover_scene_marks(scene, dg)
assert [mark['frame'] for mark in nla] == [1, 30, 88], nla
print('CAMERA_MARKS_INTEGRATION_OK: parent, lens, layered action slots, inactive camera, no-op quaternion, retime, scaled NLA', flush=True)
