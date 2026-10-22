"""Camera upgrade test; run only against artifacts/cascadeur-scene-bridge/fixture.blend."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/cascadeur-scene-bridge'
sys.path.insert(0, str(ROOT / 'blender/addons'))
from cascadeur_scene_bridge.transfer import prepare_scene

mode = sys.argv[sys.argv.index('--') + 1]
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene

if mode.startswith('prepare'):
    assert Path(bpy.data.filepath).resolve().is_relative_to(OUT)
    scene.frame_start, scene.frame_end = 7, 12
    camera = scene.camera
    if mode == 'prepare_update':
        obsolete = next(o for o in scene.objects if o.type == 'CAMERA' and o != camera)
        bpy.data.objects.remove(obsolete, do_unlink=True)
        added = camera.copy()
        added.data = camera.data.copy()
        added.name = 'Bridge Camera Added'
        scene.collection.objects.link(added)
    camera.animation_data_clear()
    camera.data = camera.data.copy()
    camera.data.animation_data_clear()
    camera.constraints.clear()
    camera.parent = None
    camera.rotation_mode = 'XYZ'
    camera.rotation_euler = (.9, .1, .3)
    parent = bpy.data.objects.new('Camera Test Parent', None)
    scene.collection.objects.link(parent)
    camera.parent = parent
    for frame in range(7, 13):
        scene.frame_set(frame)
        parent.location = (.3 * (frame-7), -.2 * (frame-7), .1 * (frame-7))
        parent.keyframe_insert('location', frame=frame)
        camera.location = (3 + .1*(frame-7), -5, 2)
        camera.keyframe_insert('location', frame=frame)
        camera.data.lens = 35 + 7*(frame-7)
        camera.data.keyframe_insert('lens', frame=frame)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'camera-fixture.blend'))
    before = {key: len(getattr(bpy.data, key)) for key in ('objects', 'actions', 'cameras', 'meshes', 'armatures')}
    result = prepare_scene(scene)
    assert all(len(getattr(bpy.data, key)) == count for key, count in before.items())
    # Upgrade the existing, isolated character-only project instead of rebuilding rigs.
    previous = json.loads((OUT/'fixture-info.json').read_text())
    result.update(folder=previous['folder'], working_file=previous['working_file'])
    (OUT/'camera-request.json').write_text(json.dumps({'operation':'export', 'scenes':[result]}, indent=2))
    expected = {info['export_name']: {} for info in result['cameras']}
    for frame in range(7,13):
        scene.frame_set(frame)
        for info in result['cameras']:
            source = scene.objects[info['name']]
            expected[info['export_name']][str(frame)] = {'world': [list(row) for row in source.matrix_world], 'lens':source.data.lens}
    (OUT/'camera-expected.json').write_text(json.dumps(expected, indent=2))
    print('CAMERA_EXPORT_SOURCE_PRESERVED_OK')
elif mode == 'verify':
    response = json.loads((OUT/'camera-return-response.json').read_text())
    expected = json.loads((OUT/'camera-expected.json').read_text())
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=response['file'], anim_offset=7, use_anim=True)
    cameras = [o for o in set(bpy.data.objects)-before if o.type=='CAMERA']
    assert len(cameras)==len(expected), [(o.name,o.type) for o in set(bpy.data.objects)-before]
    assert {camera.name for camera in cameras} == set(expected)
    world_error = lens_error = 0
    for camera in cameras:
        for frame, sample in expected[camera.name].items():
            scene.frame_set(int(frame))
            target = Matrix(sample['world'])
            world_error = max(world_error, max(abs(camera.matrix_world[i][j]-target[i][j]) for i in range(4) for j in range(4)))
            lens_error = max(lens_error, abs(camera.data.lens-sample['lens']))
    print('CAMERA_RETURN_ERRORS', world_error, lens_error)
    assert world_error < .002
    assert lens_error < .02
    print('CAMERA_NATIVE_IMPORT_ANIMATION_AND_LENS_OK')
else:
    raise ValueError(mode)
