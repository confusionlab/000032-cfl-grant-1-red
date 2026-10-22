"""Isolated sparse-key export and exact per-frame motion regression."""
import json
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/cascadeur-scene-bridge/keyframe-audit'
sys.path.insert(0, str(ROOT / 'blender/addons'))
from cascadeur_scene_bridge.transfer import prepare_scene

mode = sys.argv[sys.argv.index('--')+1]
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
if mode == 'prepare':
    assert Path(bpy.data.filepath).resolve().is_relative_to(ROOT/'artifacts')
    scene.frame_start, scene.frame_end = 7, 16
    rig = next(o for o in scene.objects if o.type == 'ARMATURE' and 'Black' in o.name)
    bone = rig.pose.bones['mixamorig:LeftForeArm']
    bone.rotation_mode = 'XYZ'
    for frame, angle in [(7, 0), (12, .8)]:
        bone.rotation_euler = (0, 0, angle)
        bone.keyframe_insert('rotation_euler', frame=frame)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'fixture.blend'))
    before = {key: len(getattr(bpy.data, key)) for key in ('objects', 'cameras', 'actions', 'scenes')}
    result = prepare_scene(scene)
    assert all(len(getattr(bpy.data, key)) == count for key, count in before.items())
    black = next(c for c in result['characters'] if c['name'] == rig.name)
    assert black['bone_keys'][bone.name] == [0, 5]
    assert black['bone_motion_end'][bone.name] == 5
    previous = OUT/'request.json'
    prior = json.loads((previous if previous.exists() else ROOT/'artifacts/cascadeur-scene-bridge/fixture-info.json').read_text())
    result.update(folder=prior['folder'], working_file=prior['working_file'])
    (OUT/'request.json').write_text(json.dumps(result, indent=2))
    print('SPARSE_SOURCE_KEY_LAYOUT_OK')
elif mode == 'verify':
    request = json.loads((OUT/'request.json').read_text())
    report = json.loads((OUT/'cascadeur-test.json').read_text())
    assert report['working_file'] == request['working_file'], 'Native test has not finished'
    assert min((OUT/name).stat().st_mtime for name in ('before.fbx', 'after.fbx')) >= (OUT/'request.json').stat().st_mtime
    assert (OUT/'cascadeur-test.json').stat().st_mtime >= (OUT/'after.fbx').stat().st_mtime
    def imported(path):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=7)
        return list(set(bpy.data.objects)-before)
    a, b = imported(OUT/'before.fbx'), imported(OUT/'after.fbx')
    def fingerprint(objects):
        values = {}
        for obj in objects:
            # Object names may acquire a suffix; bone names remain per-armature.
            if obj.type == 'ARMATURE':
                for bone in obj.pose.bones:
                    values[bone.name] = obj.matrix_world @ bone.matrix
            elif obj.type == 'CAMERA':
                key = obj.name.split('.00')[0]
                values[key] = obj.matrix_world.copy()
                values[key+'/lens'] = obj.data.lens
        return values
    maximum = 0
    errors = []
    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        left, right = fingerprint(a), fingerprint(b)
        assert left.keys() == right.keys()
        for key in left:
            if key.endswith('/lens'):
                error = abs(left[key]-right[key])
            else:
                error = max(abs(left[key][i][j]-right[key][i][j]) for i in range(4) for j in range(4))
            maximum = max(maximum, error)
            errors.append((error, frame, key))
    print('MOTION_COMPARISON', sorted(errors, reverse=True)[:5])
    assert maximum < 1e-4, maximum
    assert report['key_layout']['keys_after'] < report['key_layout']['keys_before']
    assert all(layer['objects'] for layer in report['layers'])
    assert any(layer['keys'] == [0, scene.frame_end-scene.frame_start]
               for layer in report['layers'] if layer['objects'])
    print('SPARSE_KEYS_EXACT_MOTION_OK', maximum, report['key_layout'])
else:
    raise ValueError(mode)
