"""Isolated real-Blender integration check; never opens or saves artist files."""
import bpy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from camera_marks import action_curves, discover_scene_marks, equivalent_configuration, camera_configuration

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
assert equivalent_configuration(parent_mark['configuration'], after[1]['configuration']), 'Smooth camera movement must not change identity on retiming'
assert parent_mark['cameraId'] == after[1]['cameraId']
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

# Recreated source events, repeated poses, conversion noise and camera names.
fixture=bpy.data.scenes.new('ConfigurationFixture')
bpy.context.window.scene=fixture
scene=fixture
fixture.frame_start,fixture.frame_end=1,100
cam=camera('DurableCamera')
fixture.camera=cam
for frame,x in [(1,0),(20,5),(40,0)]:
    cam.location.x=x
    cam.keyframe_insert('location',index=0,frame=frame)
constant(cam)
for frame,y in [(1,0),(100,10)]:
    cam.location.y=y
    cam.keyframe_insert('location',index=1,frame=frame)
for curve in curves(cam):
    if curve.array_index==1:
        curve.modifiers.new('NOISE')
dg=bpy.context.evaluated_depsgraph_get()
marks=discover_scene_marks(fixture,dg)
assert [m['frame'] for m in marks]==[1,20,40],marks
assert marks[0]['cameraId']==marks[2]['cameraId'], 'Repeated held pose must share one durable camera'
assert marks[0]['cameraId']!=marks[1]['cameraId']
old=marks[1]
cam.animation_data.action.name='Recreated camera action'
for curve in curves(cam):
    if curve.array_index==0:
        curve.keyframe_points[1].co.x=25
        curve.keyframe_points[1].co.y+=0.00003
        curve.update()
updated=discover_scene_marks(fixture,dg)
assert old['markId']!=updated[1]['markId'], 'Fixture must actually replace the event identity'
assert equivalent_configuration(old['configuration'],updated[1]['configuration'])
cam.data.lens+=1
changed=discover_scene_marks(fixture,dg)
assert not equivalent_configuration(updated[1]['configuration'],changed[1]['configuration'])
cam.name='Another camera name'
assert not equivalent_configuration(changed[1]['configuration'],camera_configuration(fixture,cam,25))
target=bpy.data.objects.new('Static constraint target',None)
fixture.collection.objects.link(target)
child=cam.constraints.new('CHILD_OF');child.target=target
original=camera_configuration(fixture,cam,25)
child.inverse_matrix.translation.x+=1
assert not equivalent_configuration(original,camera_configuration(fixture,cam,25)), 'Static constraint placement is part of camera configuration'
print('CAMERA_CONFIGURATION_OK: repeat, smooth+noise ignored, recreated action, retime, numeric tolerance, distinct lens/name',flush=True)
