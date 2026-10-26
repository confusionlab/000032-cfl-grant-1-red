"""Run in background Blender against a saved COPY of current artist edits.

blender --background COPY/snapshot.blend --python THIS -- --output COPY
    --cascadeur EXE --case red|black|both --start 1

Uses only installed upstream 1.2.0 export/import/action helpers. No custom
bridge offsets, rig conversion, or baseline subtraction. Private FBXs and
numeric reports stay beside the private snapshot, never in Git.
"""
import argparse
import importlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import traceback
import uuid

import addon_utils
import bpy


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--cascadeur', required=True)
    parser.add_argument('--case', choices=['red', 'black', 'both'], required=True)
    parser.add_argument('--start', type=int, default=1)
    parser.add_argument('--rigged', action='store_true', help='Build the native Mixamo controls before importing animation')
    parser.add_argument('--return-offset', type=float, default=0)
    parser.add_argument('--resume-scene', help='Resume a previously saved disposable rig after restarting Cascadeur')
    return parser.parse_args(sys.argv[sys.argv.index('--') + 1:])


def receive_exact(client, length):
    value = b''
    while len(value) < length:
        chunk = client.recv(length - len(value))
        if not chunk:
            raise ConnectionError('Cascadeur disconnected')
        value += chunk
    return value


def request(executable, command, payload):
    # The native CLI forwards requests to the running instance. Let previous
    # requests settle before launching the next forwarding process.
    time.sleep(4)
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', 53145))
        server.listen(1)
        server.settimeout(5)
        deadline = time.monotonic() + 30
        while True:
            subprocess.Popen([str(executable), '--run-script', command], cwd=str(executable.parent))
            try:
                client, _ = server.accept()
                break
            except socket.timeout:
                if time.monotonic() >= deadline:
                    raise
        with client:
            client.settimeout(90)
            message = json.dumps(payload).encode()
            client.sendall(str(len(message)).encode().ljust(64) + message)
            length = int(receive_exact(client, 64))
            assert 0 < length < 4 * 1024 * 1024
            response = json.loads(receive_exact(client, length))
            if response.get('status') != 'completed':
                raise RuntimeError(response)
            return response


def pose_samples(scene, rigs, frames):
    samples = {}
    for frame in frames:
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        samples[frame] = {}
        for rig in rigs:
            evaluated = rig.evaluated_get(graph)
            samples[frame][rig.name] = {
                bone.name: [list(row) for row in evaluated.matrix_world @ bone.matrix]
                for bone in evaluated.pose.bones
            }
    return samples


def differences(left, right, names=None):
    from mathutils import Matrix
    worst_position = (0.0, None)
    worst_rotation = (0.0, None)
    for frame in left:
        for rig, bones in left[frame].items():
            if names is not None and rig not in names:
                continue
            for bone, value in bones.items():
                a, b = Matrix(value), Matrix(right[frame][rig][bone])
                distance = (a.translation - b.translation).length
                angle = a.to_quaternion().rotation_difference(b.to_quaternion()).angle
                if angle > 3.14159265:
                    angle = 6.283185307 - angle
                key = [frame, rig, bone]
                if distance > worst_position[0]:
                    worst_position = distance, key
                if angle > worst_rotation[0]:
                    worst_rotation = angle, key
    return {'max_position_m': worst_position[0], 'worst_position': worst_position[1],
            'max_rotation_rad': worst_rotation[0], 'worst_rotation': worst_rotation[1]}


def close_enough(error):
    return error['max_position_m'] < 0.001 and error['max_rotation_rad'] < 0.001


def run(args, report):
    output = Path(args.output).resolve()
    assert Path(bpy.data.filepath).resolve() == output / 'snapshot.blend'
    executable = Path(args.cascadeur).resolve()
    module = 'bl_ext.user_default.cascadeur_bridge'
    addon_utils.enable(module)
    transfer = importlib.import_module(module + '.operators.file_transfer')
    actions = importlib.import_module(module + '.utils.action_handling')
    settings = importlib.import_module(module + '.utils.properties_handling')
    scene = bpy.data.scenes['SH030_Exit']
    bpy.context.window.scene = scene
    scene.frame_start, scene.frame_end = args.start, args.start + 5
    frames = range(scene.frame_start, scene.frame_end + 1)
    all_rigs = sorted([o for o in scene.objects if o.type == 'ARMATURE'], key=lambda o: o.name)
    rigs = [o for o in all_rigs if args.case == 'both' or
            ('.Red.' in o.name if args.case == 'red' else '.Black.' in o.name)]
    assert len(rigs) == (2 if args.case == 'both' else 1)
    report.update(scene=scene.name, source_frames=list(frames), fps=scene.render.fps / scene.render.fps_base,
                  selected_rigs=[o.name for o in rigs], bones={o.name: len(o.data.bones) for o in rigs})
    original = pose_samples(scene, all_rigs, frames)
    report['source_motion'] = differences(
        {frame: original[args.start] for frame in frames}, original, {rig.name for rig in rigs})
    for rig in rigs:
        rig.animation_data.action.use_fake_user = True
    original_objects = set(bpy.data.objects)
    original_rest = {rig.name: {bone.name: [list(row) for row in bone.matrix_local]
                               for bone in rig.data.bones} for rig in rigs}
    # Export selected character hierarchies and their skin; keep real parent
    # transforms. Do not replace the artist rig with a normalized fixture rig.
    selected = set(rigs)
    for rig in rigs:
        parent = rig.parent
        while parent:
            selected.add(parent)
            parent = parent.parent
    for obj in scene.objects:
        if obj.type == 'MESH' and any(m.type == 'ARMATURE' and m.object in rigs for m in obj.modifiers):
            selected.add(obj)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in selected:
        obj.hide_set(False)
        obj.hide_viewport = False
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rigs[0]
    props = scene.cbb_settings.blender_fbx_export
    props.cbb_use_selection = True
    props.cbb_object_types = {'ARMATURE', 'MESH', 'EMPTY'}
    props.cbb_use_all_actions = False
    props.cbb_use_nla_strips = False
    props.cbb_leaf_bones = False
    props.cbb_bake_anim = True
    props.cbb_bake_anim_simplify_factor = 0.0
    # Native FBX preserves absolute source frames. Blender's default offset 1
    # adds another frame; use zero rather than adding the source start twice.
    scene.cbb_settings.blender_fbx_import.cbb_anim_offset = args.return_offset
    report['blender_import_offset'] = args.return_offset
    scene.cbb_settings.blender_fbx_import.cbb_automatic_bone_orientation = False
    tag = args.case + '-start' + str(args.start) + ('-rigged' if args.rigged else '')
    fbx = output / (tag + '-source.fbx')
    transfer.export_fbx(str(fbx))
    rest = output / (tag + '-rest.fbx')
    if args.rigged:
        assert len(rigs) == 1, 'Native Quick Rig fixture handles one character at a time'
        previous_pose = rigs[0].data.pose_position
        try:
            rigs[0].data.pose_position = 'REST'
            props.cbb_bake_anim = False
            transfer.export_fbx(str(rest))
        finally:
            rigs[0].data.pose_position = previous_pose
            props.cbb_bake_anim = True
    scene_file = (Path(args.resume_scene).resolve() if args.resume_scene else
                  output / ('OfficialRoundtrip-' + tag + '-' + uuid.uuid4().hex[:8] + '.casc'))
    assert scene_file.parent == output and scene_file.name.startswith('OfficialRoundtrip-')
    probe = lambda op: request(executable, 'scripts.project_roundtrip_probe',
                              {'operation': op, 'scene_file': str(scene_file)})
    if not args.resume_scene:
        probe('new')
        request(executable, 'scripts.blender_bridge.temp_importer', {
            'file_path': str(rest if args.rigged else fbx), 'file_format': 'fbx', 'import_method': 'import_scene',
            'import_settings': settings.get_csc_fbx_settings('import')})
    if args.rigged:
        report['resumed_native_scene'] = bool(args.resume_scene)
        report['native_rig'] = probe('inspect' if args.resume_scene else 'rig')
        assert report['native_rig']['rig_info_count'] == 1
        request(executable, 'scripts.blender_bridge.temp_importer', {
            'file_path': str(fbx), 'file_format': 'fbx', 'import_method': 'import_animation',
            'import_settings': settings.get_csc_fbx_settings('import')})
    report['native'] = probe('inspect')

    def returned(label):
        probe('inspect')  # Explicitly select the disposable document before export.
        response = request(executable, 'scripts.blender_bridge.temp_exporter', {
            'file_format': 'fbx', 'export_method': 'export_all_objects',
            'export_settings': settings.get_csc_fbx_settings('export')})
        path = output / (tag + '-' + label + '.fbx')
        shutil.copy2(response['files'][0], path)
        return path

    def assign(path, label):
        bpy.ops.object.select_all(action='DESELECT')
        for rig in rigs:
            rig.select_set(True)
        bpy.context.view_layer.objects.active = rigs[0]
        imported = transfer.import_fbx(str(path))
        if label == 'unchanged-1':
            imported_rigs = [obj for obj in imported if obj.type == 'ARMATURE']
            raw = pose_samples(scene, imported_rigs, frames)
            mapped = {frame: {} for frame in frames}
            for rig in rigs:
                matches = [obj for obj in imported_rigs if obj.name.startswith(rig.name)]
                assert len(matches) == 1, [obj.name for obj in imported_rigs]
                for frame in frames:
                    mapped[frame][rig.name] = raw[frame][matches[0].name]
            expected = {frame: {rig.name: original[frame][rig.name] for rig in rigs} for frame in frames}
            report['fresh_scene_import_error'] = differences(expected, mapped)
        action_data = actions.get_imported_actions(imported)
        report.setdefault('imported_armatures', {})[label] = [a.armature_name for a in action_data]
        actions.apply_action(rigs, action_data, tag + '-' + label)
        report.setdefault('assigned_action_ranges', {})[label] = {
            rig.name: list(rig.animation_data.action.frame_range) for rig in rigs}
        try:
            transfer.delete_objects(imported)
        except RuntimeError as exc:
            # Upstream finishes removing imported objects, then requests a UI
            # redraw. Background Blender has no drawable window. Suppress only
            # that final redraw failure, and independently check cleanup below.
            if not (bpy.app.background and 'wm.redraw_timer.poll() failed' in str(exc)):
                raise
            report['headless_redraw_skipped'] = True
        assert set(bpy.data.objects) == original_objects, 'Objects leaked during action import'
        assert original_rest == {rig.name: {bone.name: [list(row) for row in bone.matrix_local]
                                           for bone in rig.data.bones} for rig in rigs}
        return pose_samples(scene, all_rigs, frames)

    unchanged = returned('unchanged')
    first = assign(unchanged, 'unchanged-1')
    second = assign(unchanged, 'unchanged-2')
    report['unchanged_error'] = differences(original, first)
    report['unchanged_pass'] = close_enough(report['unchanged_error'])
    report['repeat_error'] = differences(first, second)
    report['repeat_pass'] = close_enough(report['repeat_error'])
    report['unselected_character_error'] = differences(original, second,
                                                        {o.name for o in all_rigs if o not in rigs})
    if args.case == 'red':
        report['native_edit'] = probe('edit')
        edited = returned('edited')
        edited_first = assign(edited, 'edited-1')
        edited_second = assign(edited, 'edited-2')
        report['edit_effect'] = differences(first, edited_first, {rigs[0].name})
        report['edit_changed'] = (report['edit_effect']['max_position_m'] > 0.01 and
                                  abs(report['edit_effect']['max_rotation_rad'] - 0.25) < 0.001)
        report['edited_repeat_error'] = differences(edited_first, edited_second)
        report['edited_repeat_pass'] = close_enough(report['edited_repeat_error'])
        report['edited_unselected_error'] = differences(original, edited_second,
                                                       {o.name for o in all_rigs if o not in rigs})
    report['no_duplicate_objects'] = set(bpy.data.objects) == original_objects
    report['timing_pass'] = all(
        bounds == [float(args.start), float(args.start + 5)]
        for group in report['assigned_action_ranges'].values() for bounds in group.values())
    report['passed'] = (report['unchanged_pass'] and report['repeat_pass'] and
                        report['timing_pass'] and close_enough(report['unselected_character_error']) and
                        report.get('edit_changed', True) and report.get('edited_repeat_pass', True) and
                        close_enough(report.get('edited_unselected_error', report['unselected_character_error'])))


if __name__ == '__main__':
    args = arguments()
    report = {'case': args.case, 'bridge': '1.2.0', 'passed': False}
    try:
        run(args, report)
    except Exception:
        report['exception'] = traceback.format_exc()
    path = Path(args.output) / (args.case + '-start' + str(args.start) +
                                ('-rigged' if args.rigged else '') + '-report.json')
    path.write_text(json.dumps(report, indent=2))
    print('OFFICIAL_CHARACTER_ROUNDTRIP_RESULT', json.dumps({
        key: value for key, value in report.items() if key not in {'native', 'native_rig', 'native_edit', 'exception'}
    }), 'REPORT', str(path), flush=True)
    if 'exception' in report:
        print(report['exception'], flush=True)
    if not report['passed']:
        raise SystemExit(1)
