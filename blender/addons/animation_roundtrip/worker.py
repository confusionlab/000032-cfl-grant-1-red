# SPDX-License-Identifier: GPL-3.0-or-later
"""All FBX, rig preparation and retargeting happen in a disposable .blend copy."""
import importlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import traceback

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).parent))
from common import curves, write_json, group_fingerprint, legacy_group_fingerprint
from audio import export_audio, native_tools, native_template


def exact(client, count):
    value = b''
    while len(value) < count:
        part = client.recv(count - len(value))
        if not part:
            raise ConnectionError('Cascadeur disconnected. Your previous animation is unchanged.')
        value += part
    return value


def request(executable, operation, revision, audio=None, skin=None):
    executable = str(Path(executable).resolve())
    if sys.platform != 'win32':
        raise RuntimeError('This workflow is currently qualified on Windows only.')
    environment = dict(os.environ, ANIMATION_ROUNDTRIP_EXE=executable)
    def gui_ready():
        check = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
            "Get-Process cascadeur -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $env:ANIMATION_ROUNDTRIP_EXE -and $_.MainWindowHandle -ne 0 } | Select-Object -ExpandProperty Id"],
            env=environment, capture_output=True, text=True,
            creationflags=subprocess.CREATE_NO_WINDOW)
        pids = [int(value) for value in check.stdout.split()]
        if len(pids) > 1:
            raise RuntimeError('More than one configured Cascadeur instance is open. Keep one instance open.')
        return pids[0] if pids else None
    # --run-script on a cold app starts an offscreen command process, not the
    # artist's GUI. Start normally first and wait for this exact installation.
    if not gui_ready():
        subprocess.Popen([executable], cwd=str(Path(executable).parent))
        deadline = time.monotonic() + 90
        while not gui_ready():
            if time.monotonic() >= deadline:
                raise TimeoutError('Cascadeur could not open its window. Open it and try again.')
            time.sleep(1)
    time.sleep(4)
    expected_pid = gui_ready()
    if not expected_pid:
        raise RuntimeError('Cascadeur closed before the transfer started.')
    with socket.socket() as server:
        server.bind(('127.0.0.1', 53146))
        server.listen(1)
        server.settimeout(5)
        deadline = time.monotonic() + 120
        # Cascadeur can silently drop its CLI forwarding request while loading
        # or finishing the previous command. Retry only before a connection;
        # no operation has been delivered at this point, so no edits repeat.
        while True:
            subprocess.Popen([executable, '--run-script', 'scripts.animation_roundtrip'], cwd=str(Path(executable).parent))
            try:
                client, _ = server.accept()
                break
            except socket.timeout:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Cascadeur did not answer. Open the configured Cascadeur, then try again.')
        with client:
            client.settimeout(600)
            payload = json.dumps({'operation': operation, 'revision': str(revision),
                                  'expected_pid': expected_pid, 'audio': audio, 'skin': skin,
                                  'audio_tools': native_tools() if audio and audio['status'] == 'ready' else None}).encode()
            client.sendall(str(len(payload)).encode().ljust(64) + payload)
            count = int(exact(client, 64))
            if not 0 < count < 4 * 1024 * 1024:
                raise ValueError('Invalid Cascadeur response')
            answer = json.loads(exact(client, count))
            if answer.get('status') != 'completed':
                raise RuntimeError(answer.get('message', str(answer)))
            return answer


def export(root, meta, scene, rig, rest_only=False):
    addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
    transfer = importlib.import_module('bl_ext.user_default.cascadeur_bridge.operators.file_transfer')
    rigs = [scene.objects[info['name']] for info in meta['characters']] if 'characters' in meta else [rig]
    # Namespace only the disposable copy, including animation paths and skin
    # vertex groups. The original rigs remain unchanged in snapshot.blend.
    paths = []
    for info, target in zip(meta.get('characters', []), rigs):
        target.data = target.data.copy()
        # Blender 5 stores vertex-group names with mesh data. Linked character
        # meshes must be isolated BEFORE any bone/group rename; otherwise the
        # first character renames every shared skin and unbinds the next one.
        for obj in scene.objects:
            if obj.type == 'MESH' and any(m.type == 'ARMATURE' and m.object == target for m in obj.modifiers):
                obj.data = obj.data.copy()
        if target.animation_data and target.animation_data.action:
            slot = target.animation_data.action_slot.identifier
            target.animation_data.action = target.animation_data.action.copy()
            target.animation_data.action_slot = target.animation_data.action.slots[slot]
        paths.append((info, [(curve, curve.data_path) for curve in curves(target)]))
    for info, target in zip(meta.get('characters', []), rigs):
        for original, remote in info['bones'].items():
            target.data.bones[original].name = remote
        for obj in scene.objects:
            if obj.type == 'MESH' and any(m.type == 'ARMATURE' and m.object == target for m in obj.modifiers):
                for group in obj.vertex_groups:
                    if group.name in info['bones']:
                        group.name = info['bones'][group.name]
    # Explicitly map from the pre-rename paths. Blender may also fix paths in
    # other actions using the same bone names; never depend on that side effect.
    for info, action_paths in paths:
        for curve, original_path in action_paths:
            for original, remote in info['bones'].items():
                original_path = original_path.replace('pose.bones[' + json.dumps(original) + ']',
                                                       'pose.bones[' + json.dumps(remote) + ']')
            curve.data_path = original_path
    selected = set(rigs)
    for target in rigs:
        parent = target.parent
        while parent:
            selected.add(parent)
            parent = parent.parent
    selected.update(o for o in scene.objects if o.type == 'MESH' and
                    any(m.type == 'ARMATURE' and m.object in rigs for m in o.modifiers))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in selected:
        obj.hide_viewport = False
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    scene.frame_start, scene.frame_end = meta['start'], meta['end']
    props = scene.cbb_settings.blender_fbx_export
    props.cbb_use_selection = True
    props.cbb_object_types = {'ARMATURE', 'MESH', 'EMPTY'}
    props.cbb_use_all_actions = False
    props.cbb_use_nla_strips = False
    props.cbb_leaf_bones = False
    props.cbb_bake_anim = True
    props.cbb_bake_anim_simplify_factor = 0
    if not rest_only:
        transfer.export_fbx(str(root / 'blocking.fbx'))
    for target in rigs:
        target.data.pose_position = 'REST'
    props.cbb_bake_anim = False
    transfer.export_fbx(str(root / 'rest.fbx'))


def prepare_skin_repair(root, meta, scene, rig):
    """Re-export only bindings from the original snapshot, never artist animation."""
    meshes = []
    for info in meta['characters']:
        target = scene.objects[info['name']]
        for obj in scene.objects:
            if obj.type == 'MESH' and any(m.type == 'ARMATURE' and m.object == target for m in obj.modifiers):
                meshes.append({'name': obj.name, 'bones': list(info['bones'].values())})
    output = root/'Skin Repairs'/str(time.time_ns())
    output.mkdir(parents=True)
    export(output, meta, scene, rig, rest_only=True)
    return {'file': str(output/'rest.fbx'), 'original_file': str(root/'rest.fbx'),
            'meshes': meshes, 'tools': native_tools()}


def import_rig(path, names, start, end, allow_hold=False, native_frames=None, expected_fps=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=0,
                             ignore_leaf_bones=False, automatic_bone_orientation=False)
    matches = [o for o in set(bpy.data.objects) - before if o.type == 'ARMATURE'
               and set(names) == set(o.data.bones.keys())]
    if len(matches) != 1:
        raise ValueError('Returned skeleton does not match the sent character.')
    rig = matches[0]
    bounds = rig.animation_data.action.frame_range
    actual_span, expected_span = bounds[1] - bounds[0], end - start
    actual_count = int(round(actual_span)) + 1
    if expected_fps is not None:
        scene = bpy.context.scene
        imported_fps = scene.render.fps / scene.render.fps_base
        if abs(imported_fps - expected_fps) > .0001:
            raise ValueError(f'Frame rate changed: sent {expected_fps:g} fps, returned {imported_fps:g} fps. Restore the sent frame rate in Cascadeur.')
    if native_frames is not None and actual_count != native_frames:
        raise ValueError(f'Exported frame count differs from native animation: {actual_count} exported, {native_frames} in Cascadeur. Check export timing and frame rate.')
    if actual_span > expected_span + .01 or (not allow_hold and abs(actual_span - expected_span) > .01):
        raise ValueError(f'Clip length differs: sent {end-start+1} frames ({start}-{end}), returned {actual_count}. '
                         'Longer returns cannot be truncated safely; keep the sent duration or send a longer Blender scene first.')
    shift = start - bounds[0]
    for curve in curves(rig):
        # Playback bounds can extend beyond Cascadeur's actual animation data.
        # Preserve authored timing and hold the last sample through that tail.
        if allow_hold:
            curve.extrapolation = 'CONSTANT'
        for p in curve.keyframe_points:
            p.co.x += shift
            p.handle_left.x += shift
            p.handle_right.x += shift
        curve.update()
    return rig


def retarget(root, meta, actual_path, scene, rig, output, native_frames=None):
    start, end = meta['start'], meta['end']
    names = list(rig.data.bones.keys())
    info = next((info for info in meta.get('characters', []) if info['name'] == rig.name), None)
    remote = info['bones'] if info else {name: name for name in names}
    source_rate = scene.render.fps, scene.render.fps_base
    actual = import_rig(actual_path, list(remote.values()), start, end, allow_hold=True,
                        native_frames=native_frames, expected_fps=meta.get('return_fps', meta['fps']))
    returned_count = int(round(actual.animation_data.action.frame_range[1] - actual.animation_data.action.frame_range[0])) + 1
    baseline = import_rig(root / 'baseline.fbx', list(remote.values()), start, end, expected_fps=meta.get('baseline_fps', meta['fps']))
    scene.render.fps, scene.render.fps_base = source_rate
    ordered = sorted(rig.pose.bones, key=lambda b: len(b.parent_recursive))
    samples, previous, held_world = [], {}, {}
    last_authored = start + returned_count - 1
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        desired, values = {}, {}
        inverse = rig.matrix_world.inverted_safe()
        for bone in ordered:
            if frame > last_authored:
                # Hold the calibrated result too: subsequent original blocking
                # or parent motion must not leak back into the padded tail.
                desired[bone.name] = inverse @ held_world[bone.name]
            else:
                a = actual.matrix_world @ actual.pose.bones[remote[bone.name]].matrix
                b = baseline.matrix_world @ baseline.pose.bones[remote[bone.name]].matrix
                source = rig.matrix_world @ bone.matrix
                world = a @ b.inverted_safe() @ source
                desired[bone.name] = inverse @ world
                if frame == last_authored:
                    held_world[bone.name] = world.copy()
            args = {'matrix': desired[bone.name], 'matrix_local': bone.bone.matrix_local, 'invert': True}
            if bone.parent:
                args.update(parent_matrix=desired[bone.parent.name], parent_matrix_local=bone.parent.bone.matrix_local)
            loc, rot, scale = bone.bone.convert_local_to_pose(**args).decompose()
            channel = 'rotation_quaternion'
            if bone.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'}:
                channel = 'rotation_euler'
                rot = rot.to_euler(bone.rotation_mode, previous[bone.name]) if bone.name in previous else rot.to_euler(bone.rotation_mode)
            elif bone.rotation_mode == 'AXIS_ANGLE':
                channel = 'rotation_axis_angle'
                axis, angle = rot.to_axis_angle()
                rot = (angle, *axis)
            elif bone.name in previous and rot.dot(previous[bone.name]) < 0:
                rot.negate()
            previous[bone.name] = rot.copy() if hasattr(rot, 'copy') else rot
            values[bone.name] = {'location': tuple(loc), channel: tuple(rot), 'scale': tuple(scale)}
        samples.append((frame, values))
    # Work on a separate action. Never write into source or previously returned actions.
    rig.animation_data_create()
    old = rig.animation_data.action
    old_slot = rig.animation_data.action_slot
    action = old.copy() if old else bpy.data.actions.new('Cascadeur Return')
    action.name = 'Cascadeur Return ' + str(time.time_ns())
    rig.animation_data.action = action
    if old_slot:
        rig.animation_data.action_slot = action.slots[old_slot.identifier]
    for name, channels in samples[0][1].items():
        for channel, value in channels.items():
            setattr(rig.pose.bones[name], channel, value)
            rig.pose.bones[name].keyframe_insert(channel, frame=start, group=name)
    by_channel = {(c.data_path, c.array_index): c for c in curves(rig)}
    for name, channels in samples[0][1].items():
        bone = rig.pose.bones[name]
        for channel, value in channels.items():
            for component in range(len(value)):
                curve = by_channel[(bone.path_from_id(channel), component)]
                points = curve.keyframe_points
                for point in reversed(list(points)):
                    if start <= point.co.x <= end:
                        points.remove(point, fast=True)
                retained = len(points)
                co = np.empty((retained + len(samples), 2), dtype=np.float32)
                if retained:
                    points.foreach_get('co', co[:retained].reshape(-1))
                co[retained:] = [(frame, values[name][channel][component]) for frame, values in samples]
                points.add(len(samples))
                points.foreach_set('co', co.reshape(-1))
                for point in list(points)[retained:]:
                    point.interpolation = 'LINEAR'
                curve.update()
    bpy.data.libraries.write(str(output), {action}, fake_user=True)
    return {'action': action.name, 'slot': rig.animation_data.action_slot.identifier,
            'frames': end - start + 1, 'returned_frames': returned_count,
            'held_frames': end-start+1-returned_count, 'library': str(output)}


def legacy_pose_references(root, scene, rigs, source_signature, applied_signature):
    """Recover verifiable pose-only signatures from existing private backups."""
    if legacy_group_fingerprint(scene, rigs) != source_signature:
        raise ValueError('The original transfer backup does not match its receipt. Restore the matching snapshot first.')
    references = {'source': group_fingerprint(scene, rigs), 'applied': None}
    if not applied_signature:
        return references
    originals = [(rig, rig.animation_data.action if rig.animation_data else None,
                  rig.animation_data.action_slot if rig.animation_data else None) for rig in rigs]
    # Evaluating a dense returned action overwrites unkeyed pose defaults too.
    # Restoring only the action would contaminate the original calibration pose.
    pose_state = {rig.name: {bone.name: {p: tuple(getattr(bone, p)) for p in
                  ('location', 'rotation_euler', 'rotation_quaternion', 'rotation_axis_angle', 'scale')}
                  for bone in rig.pose.bones} for rig in rigs}
    frame, subframe = scene.frame_current, scene.frame_subframe
    for path in sorted(root.glob('result-*.json'), reverse=True):
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('status') != 'completed' or not data.get('library') or not Path(data['library']).is_file():
            continue
        plans = data.get('actions', [dict(rig=rigs[0].name, action=data.get('action'), slot=data.get('slot'))])
        if {p['rig'] for p in plans} != {r.name for r in rigs} or not all(p.get('action') and p.get('slot') for p in plans):
            continue
        by_rig = {p['rig']: p for p in plans}
        loaded = []
        try:
            with bpy.data.libraries.load(data['library'], link=False) as (source, target):
                names = [by_rig[r.name]['action'] for r in rigs]
                if not set(names).issubset(source.actions):
                    continue
                target.actions = names
            loaded = list(target.actions)
            for rig, action in zip(rigs, loaded):
                rig.animation_data_create()
                rig.animation_data.action = action
                rig.animation_data.action_slot = action.slots[by_rig[rig.name]['slot']]
            scene.frame_set(frame, subframe=subframe)
            if legacy_group_fingerprint(scene, rigs) == applied_signature:
                references['applied'] = group_fingerprint(scene, rigs)
                references['applied_result'] = str(path)
                break
        finally:
            for rig, action, slot in originals:
                rig.animation_data_create()
                rig.animation_data.action = action
                if slot:
                    rig.animation_data.action_slot = slot
                for bone in rig.pose.bones:
                    for prop, value in pose_state[rig.name][bone.name].items():
                        setattr(bone, prop, value)
            for action in loaded:
                if action:
                    bpy.data.actions.remove(action)
            scene.frame_set(frame, subframe=subframe)
    return references


def run(job):
    root = Path(job['revision'])
    meta = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    assert Path(bpy.data.filepath).resolve() == (root / 'snapshot.blend').resolve()
    scene = bpy.data.scenes[meta['scene']]
    bpy.context.window.scene = scene
    rig = scene.objects[meta['rig']]
    references = None
    if job.get('verify_legacy_pose'):
        rigs = [scene.objects[i['name']] for i in meta['characters']] if 'characters' in meta else [rig]
        references = legacy_pose_references(root, scene, rigs, job['legacy_source_signature'],
                                             job.get('legacy_applied_signature'))
        if job['pose_signature'] not in {references['source'], references['applied']}:
            raise ValueError('Blender bone animation changed since Send. Placement is allowed; newer bone edits are protected.')
    audio = export_audio(root, job['audio_plan']) if job.get('audio_plan') is not None else None
    if job['operation'] == 'prepare':
        original_rate = scene.render.fps, scene.render.fps_base
        if audio and audio['status'] == 'ready':
            scene.render.fps = round(audio['native_fps'])
            scene.render.fps_base = scene.render.fps/audio['native_fps']
        try:
            export(root, meta, scene, rig)
            meta['baseline_fps'] = scene.render.fps/scene.render.fps_base
            if 'characters' in meta:
                meta['skin_binding_version'] = 1
            write_json(root/'manifest.json', meta)
        finally:
            scene.render.fps, scene.render.fps_base = original_rate
        if audio and audio['status'] == 'ready':
            audio = native_template(root, audio, job['executable'], request)
    skin = None
    if (job['operation'] == 'open' and 'characters' in meta and not meta.get('skin_binding_version')
            and not (root/'skin-binding.json').exists()):
        skin = prepare_skin_repair(root, meta, scene, rig)
    if skin is not None:
        answer = request(job['executable'], job['operation'], root, audio=audio, skin=skin)
    else:
        answer = request(job['executable'], job['operation'], root, audio=audio) if audio is not None else request(job['executable'], job['operation'], root)
    if references:
        answer['pose_references'] = references
    if job['operation'] == 'return':
        meta['return_fps'] = answer.get('fps', meta['fps'])
        output = Path(job['result']).with_suffix('.blend')
        if 'characters' in meta:
            actions = []
            for info in meta['characters']:
                result = retarget(root, meta, answer['file'], scene, scene.objects[info['name']],
                                  output.with_name(output.stem + '-' + info['prefix'] + '.blend'),
                                  native_frames=answer.get('frames'))
                actions.append(dict(rig=info['name'], action=result['action'], slot=result['slot'],
                                    returned_frames=result['returned_frames'], held_frames=result['held_frames']))
            bpy.data.libraries.write(str(output), {bpy.data.actions[p['action']] for p in actions}, fake_user=True)
            answer.update(actions=actions, library=str(output))
        else:
            answer.update(retarget(root, meta, answer['file'], scene, rig, output, native_frames=answer.get('frames')))
    return answer


if __name__ == '__main__':
    job = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
    try:
        result = run(job)
    except Exception:
        result = {'status': 'error', 'message': traceback.format_exc()}
    write_json(job['result'], result)
    if result['status'] != 'completed':
        print(result['message'], flush=True)
        raise SystemExit(1)
