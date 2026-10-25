"""Run in background Blender against a recovery COPY, never the artist's file.

  blender --background COPY.blend --python tests/blender/cascadeur_scene_bridge.py -- prepare
  blender --background artifacts/.../fixture.blend --python ... -- verify
"""
import json
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'blender' / 'addons'))
from cascadeur_scene_bridge.transfer import prepare_scene
from cascadeur_scene_bridge.return_animation import apply_return, _curves, _import
from cascadeur_scene_bridge.storage import bone_name, excluded

OUT = ROOT / 'artifacts' / 'cascadeur-scene-bridge'
MODE = sys.argv[sys.argv.index('--') + 1]

assert excluded('01_ASSETS') and excluded('00_EDIT') and excluded('ASSET')
assert not excluded('SH020_Running')

suffix = '-single' if MODE.endswith('_single') else ''
if MODE.startswith('prepare'):
    scene = bpy.data.scenes['SH010_Opening' if suffix else 'SH030_Exit']
    scene.frame_start, scene.frame_end = (0, 5) if suffix else (7, 12)
    if suffix:
        scene.render.fps = 12
        for obj in scene.objects:
            if obj.type == 'ARMATURE' and 'Black' in obj.name:
                obj.hide_render = True
    bpy.context.window.scene = scene
    original_name = bpy.data.filepath
    # This fixture gets its OWN output folder, never the production paths.
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / ('fixture' + suffix + '.blend')))
    counts = {key: len(getattr(bpy.data, key)) for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'scenes')}
    original_actions = {o.name: o.animation_data.action for o in scene.objects if o.type == 'ARMATURE'}
    original_bones = {o.name: list(o.data.bones.keys()) for o in scene.objects if o.type == 'ARMATURE'}
    original_groups = {o.name: list(o.vertex_groups.keys()) for o in scene.objects if o.type == 'MESH'}
    scene.frame_set(3 if suffix else 9)
    result = prepare_scene(scene)
    assert all(len(getattr(bpy.data, key)) == count for key, count in counts.items())
    assert scene.frame_current == (3 if suffix else 9)
    assert all(scene.objects[name].animation_data.action == action for name, action in original_actions.items())
    assert all(list(scene.objects[name].data.bones.keys()) == names for name, names in original_bones.items())
    assert all(list(scene.objects[name].vertex_groups.keys()) == names for name, names in original_groups.items())
    assert len(result['characters']) == (1 if suffix else 2)
    (OUT / ('export' + suffix + '-request.json')).write_text(json.dumps({'operation': 'export', 'scenes': [result]}, indent=2))
    (OUT / ('fixture' + suffix + '-info.json')).write_text(json.dumps(result, indent=2))
    print('SCENE_BRIDGE_PREPARE_OK', original_name)
elif MODE.startswith('verify'):
    response = json.loads((OUT / ('import' + suffix + '-response.json')).read_text())
    metadata = response['metadata']
    scene = bpy.data.scenes[metadata['scene_name']]
    bpy.context.window.scene = scene
    rigs = [scene.objects[info['name']] for info in metadata['characters']]
    actions = [rig.animation_data.action for rig in rigs]
    counts = {key: len(getattr(bpy.data, key)) for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'scenes')}
    poses = {}
    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        poses[frame] = {rig.name: {p.name: p.matrix.copy() for p in rig.pose.bones} for rig in rigs}
    results = []
    def outside_keys():
        keys = {(rig.name, curve.data_path, curve.array_index):
                [(tuple(point.co), point.interpolation) for point in curve.keyframe_points
                 if not scene.frame_start <= point.co.x <= scene.frame_end]
                for rig in rigs for curve in _curves(rig.animation_data.action, rig)}
        return {key: points for key, points in keys.items() if points}
    preserved_keys = outside_keys()
    assert any(preserved_keys.values()), 'Fixture must exercise keys outside the return interval'
    for _ in range(2):
        results.append(apply_return(scene, metadata, response['file']))
        assert [rig.animation_data.action for rig in rigs] == actions
        assert all(len(getattr(bpy.data, key)) == count for key, count in counts.items())
        assert outside_keys() == preserved_keys
        errors = []
        for frame in range(scene.frame_start, scene.frame_end+1):
            scene.frame_set(frame)
            for rig in rigs:
                for p in rig.pose.bones:
                    a, b = p.matrix, poses[frame][rig.name][p.name]
                    errors.append(max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4)))
        print('UNCHANGED_RETURN_MAX_ERROR', max(errors))
        assert max(errors) < .002, max(errors)
    print('SCENE_BRIDGE_ROUNDTRIP_OK', json.dumps(results))
    # A real motion change must affect the correct character, then remain
    # identical on a second Import rather than accumulating the same delta.
    before = {key: set(getattr(bpy.data, key)) for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'materials', 'images')}
    imported = _import(response['file'], scene.frame_start)
    info = metadata['characters'][0]
    remote = next(r for r in imported if bone_name(info['prefix'], info['bones'][0]) in r.pose.bones)
    bone = remote.pose.bones[bone_name(info['prefix'], 'mixamorig:LeftArm')]
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for rig in imported:
        rig.select_set(True)
    bpy.context.view_layer.objects.active = remote
    def export(path):
        bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'ARMATURE'},
                                 add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                                 bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0)
    normalized_baseline = OUT / 'normalized-baseline.fbx'
    edited = OUT / 'edited-return.fbx'
    export(normalized_baseline)
    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        bone.rotation_mode = 'XYZ'
        bone.rotation_euler.x += .2
        bone.keyframe_insert('rotation_euler', frame=frame)
    export(edited)
    for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'materials', 'images'):
        collection = getattr(bpy.data, key)
        for item in set(collection) - before[key]:
            collection.remove(item, do_unlink=True)
    metadata = dict(metadata, baseline_file=str(normalized_baseline))
    apply_return(scene, metadata, edited)
    first_return = {}
    changed_error = 0
    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        first_return[frame] = {rig.name: {p.name: p.matrix.copy() for p in rig.pose.bones} for rig in rigs}
        changed = rigs[0].pose.bones['mixamorig:LeftArm'].matrix
        old = poses[frame][rigs[0].name]['mixamorig:LeftArm']
        changed_error = max(changed_error, max(abs(changed[i][j]-old[i][j]) for i in range(4) for j in range(4)))
    assert changed_error > .01, changed_error
    apply_return(scene, metadata, edited)
    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        for rig in rigs:
            for p in rig.pose.bones:
                reference = first_return[frame][rig.name][p.name]
                assert max(abs(p.matrix[i][j]-reference[i][j]) for i in range(4) for j in range(4)) < .002
    assert [rig.animation_data.action for rig in rigs] == actions
    assert all(len(getattr(bpy.data, key)) == count for key, count in counts.items())
    print('SCENE_BRIDGE_EDITED_RETURN_IDEMPOTENT_OK', changed_error)
else:
    raise ValueError(MODE)
