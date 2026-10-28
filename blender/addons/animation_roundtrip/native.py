# SPDX-License-Identifier: GPL-3.0-or-later
"""Orchestration only. Installed alongside, never over, upstream bridge scripts."""
from pathlib import Path
import json
import os
import shutil
import time
import traceback
import csc
import subprocess


def align_saved_audio_fps(path, audio, tools):
    """An unopened project has no unsaved native edits; configure it before loading."""
    if not audio or audio['status'] != 'ready':
        return False
    command = [tools['node'], tools['settings_helper']]
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    saved = json.loads(subprocess.check_output(command+[str(path)], text=True, encoding='utf-8', creationflags=flags))
    if abs(saved['Data']['FPS']-audio['native_fps']) < 1e-6:
        return False
    backups = path.parent/'Backups'
    backups.mkdir(exist_ok=True)
    stamp = str(time.time_ns())
    shutil.copy2(path, backups/('before-audio-fps-' + stamp + '.casc'))
    temporary = path.parent/('audio-fps-' + stamp + '.casc')
    subprocess.run(command+[str(path), str(temporary), str(audio['native_fps'])], check=True,
                   capture_output=True, creationflags=flags)
    os.replace(temporary, path)
    return True


def align_audio_fps(app, target, root, audio, tools):
    """Native API exposes settings readers only. Rewrite that ZIP member, never animation."""
    if not audio or audio['status'] != 'ready':
        return target, False
    path = root/'Animation.casc'
    if not path.exists():
        target.save(str(path))
    command = [tools['node'], tools['settings_helper']]
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    saved = json.loads(subprocess.check_output(command+[str(path)], text=True, encoding='utf-8', creationflags=flags))
    if abs(saved['Data']['FPS']-audio['native_fps']) < 1e-6:
        return target, False
    backups = root/'Backups'
    backups.mkdir(exist_ok=True)
    stamp = str(time.time_ns())
    shutil.copy2(path, backups/('before-audio-fps-' + stamp + '.casc'))
    target.save(str(path))
    retained = backups/('audio-current-edits-' + stamp + '.casc')
    shutil.copy2(path, retained)
    temporary = root/('audio-fps-' + stamp + '.casc')
    subprocess.run(command+[str(path), str(temporary), str(audio['native_fps'])], check=True,
                   capture_output=True, creationflags=flags)
    manager = app.get_scene_manager()
    manager.remove_application_scene(target)
    try:
        os.replace(temporary, path)
        if not app.get_data_source_manager().load_scene(str(path)):
            raise RuntimeError('Could not reopen the music-aligned native project')
    except Exception:
        shutil.copy2(retained, path)
        app.get_data_source_manager().load_scene(str(path))
        raise
    return manager.current_scene(), True


def sync_audio(target, root, audio):
    """Only our revision's Audio directory owns tracks; manual tracks stay intact."""
    if audio is None:
        return {'changed': False, 'status': 'legacy'}
    if audio.get('schema') != 'animation-roundtrip-audio-1':
        raise ValueError('Invalid music transfer receipt')
    domain = target.domain_scene()
    model = domain.model_viewer()
    bv, dv = model.behaviour_viewer(), model.data_viewer()
    owned = []
    for behaviour in bv.get_behaviours('Audio'):
        file_data = bv.get_behaviour_data(behaviour, 'file_path')
        filename = dv.get_data_value(file_data)
        if Path(str(filename)).resolve().parent == (root/'Audio').resolve():
            owned.append(behaviour)
    if len(owned) > 1:
        raise ValueError('More than one managed music track exists; preserving them')
    ready = audio['status'] == 'ready'
    if ready:
        import hashlib
        filename = Path(audio['file']).resolve()
        if filename.parent != (root/'Audio').resolve() or not filename.is_file():
            raise ValueError('The trimmed music must be in this revision\'s Audio folder')
        if hashlib.sha256(filename.read_bytes()).hexdigest() != audio['sha256']:
            raise ValueError('The trimmed music changed before native import')
        if not owned:
            from add_function.topology_add import add_audio
            before = set(bv.get_behaviours('Audio'))
            selected = set(domain.selector().selected().ids)
            add_audio(domain, str(filename), -1)
            if selected:
                def restore(_editor, _update, _updater, session):
                    session.take_selector().select(selected, next(iter(selected)))
                domain.modify_with_session('Restore character selection after music import', restore)
            model = domain.model_viewer()
            bv, dv = model.behaviour_viewer(), model.data_viewer()
            owned = list(set(bv.get_behaviours('Audio'))-before)
            if len(owned) != 1:
                raise RuntimeError('Cascadeur did not create exactly one music track')
            created = True
        else:
            created = False
        expected = {'file_path': str(filename), 'start_frame': audio['native_start_frame'],
                    'start_offset': 0, 'duration': -1, 'mute': False}
    else:
        created = False
        expected = {'mute': True}
    changes = {}
    if owned:
        for key, value in expected.items():
            data = bv.get_behaviour_data(owned[0], key)
            if dv.get_data_value(data) != value:
                changes[data] = value
    if changes:
        def edit(editor, _update, updater):
            for data, value in changes.items():
                editor.data_editor().set_data_value(data, value)
            updater.run_update(set(changes), 0)
        domain.modify_update('Align 00_EDIT music', edit)
    actual = {}
    if owned:
        viewer = domain.model_viewer()
        for key in expected:
            data = viewer.behaviour_viewer().get_behaviour_data(owned[0], key)
            value = viewer.data_viewer().get_data_value(data)
            actual[key] = str(value) if key == 'file_path' else value
            if actual[key] != expected[key]:
                raise RuntimeError('Cascadeur music alignment did not persist: ' + key)
    return {'status': audio['status'], 'changed': created or bool(changes),
            'file': audio.get('file'), 'start_frame': actual.get('start_frame'),
            'native_values': actual, 'signature': audio.get('signature')}


def name():
    return 'Animation Roundtrip.Managed transfer'


def repair_linked_skins(app, target, root, plan):
    """Replace missing skin dependencies only; keep native rig, keys and materials."""
    if not plan:
        return {'changed': False}
    import hashlib
    import numpy as np
    from scripts.blender_bridge.commons import import_fbx
    filename = Path(plan['file']).resolve()
    if not filename.is_relative_to(root/'Skin Repairs') or not filename.is_file():
        raise ValueError('Skin repair must come from this revision snapshot')
    original = Path(plan['original_file']).resolve()
    if original != root/'rest.fbx' or not original.is_file():
        raise ValueError('The original mesh export is required for a safe skin repair')
    manager = app.get_scene_manager()
    donor = manager.create_application_scene()
    baseline = manager.create_application_scene()
    try:
        import_fbx(app, donor, {'import_method': 'import_model',
                              'import_settings': {'up_axis': 'Y'}}, str(filename))
        import_fbx(app, baseline, {'import_method': 'import_model',
                                 'import_settings': {'up_axis': 'Y'}}, str(original))
        domain, source = target.domain_scene(), donor.domain_scene()
        model, incoming = domain.model_viewer(), source.model_viewer()
        bv, dv = model.behaviour_viewer(), model.data_viewer()
        sbv, sdv = incoming.behaviour_viewer(), incoming.data_viewer()
        reference = baseline.domain_scene()
        rbv = reference.model_viewer().behaviour_viewer()
        joints = {model.get_object_name(bv.get_behaviour_owner(b)): bv.get_behaviour_owner(b)
                  for b in bv.get_behaviours('Joint')}
        def mesh_by_name(viewer, behaviours, name):
            matches = [b for b in behaviours.get_behaviours('MeshObject')
                       if viewer.get_object_name(behaviours.get_behaviour_owner(b)) == name]
            if len(matches) != 1:
                raise ValueError('Skin repair needs one matching mesh: '+name)
            return matches[0]
        changes = []
        for item in plan['meshes']:
            mesh = mesh_by_name(model, bv, item['name'])
            other = mesh_by_name(incoming, sbv, item['name'])
            old_links = list(bv.get_behaviour_objects_range(mesh, 'linked_objects'))
            new_links = list(sbv.get_behaviour_objects_range(other, 'linked_objects'))
            names = [incoming.get_object_name(obj) for obj in new_links]
            if not names or not set(names).issubset(item['bones']) or not set(names).issubset(joints):
                raise ValueError('The corrected mesh has invalid joint ownership: '+item['name'])
            mapped = [joints[name] for name in names]
            if set(old_links) == set(mapped):
                continue
            owner = bv.get_behaviour_owner(mesh)
            if old_links and old_links != [owner]:
                raise ValueError('Preserving a manually changed skin: '+item['name'])
            old_mesh = domain.assets_manager().at(bv.get_behaviour_asset(mesh, 'mesh'))
            new_mesh = source.assets_manager().at(sbv.get_behaviour_asset(other, 'mesh'))
            original_mesh = mesh_by_name(reference.model_viewer(), rbv, item['name'])
            original_asset = reference.assets_manager().at(rbv.get_behaviour_asset(original_mesh, 'mesh'))
            a, b = np.asarray(old_mesh.positions()), np.asarray(original_asset.positions())
            # Native import may reorder the position table. Match the point
            # multiset, not its storage order, against the original export.
            if a.shape == b.shape:
                a, b = a[np.lexsort(a.T)], b[np.lexsort(b.T)]
            if (a.shape != b.shape or a.shape != np.asarray(new_mesh.positions()).shape
                    or not np.allclose(a, b, atol=1e-5, rtol=0)
                    or old_mesh.vertices_count() != original_asset.vertices_count()
                    or old_mesh.vertices_in_polygon() != original_asset.vertices_in_polygon()):
                raise ValueError('Mesh geometry changed; preserving it: '+item['name'])
            a = dv.get_data_value(bv.get_behaviour_data(mesh, 'bindShapeMatrix'), 0)
            b = sdv.get_data_value(sbv.get_behaviour_data(other, 'bindShapeMatrix'), 0)
            if not np.allclose(a, b, atol=1e-4, rtol=0):
                raise ValueError('Mesh placement changed; preserving it: '+item['name'])
            dependency = source.assets_manager().at(sbv.get_behaviour_asset(other, 'mesh_dependency'))
            # FBX optimizes vertex order differently for an unskinned mesh.
            # Move geometry and its matching weights together, retaining material.
            changes.append((mesh, dependency, mapped, item['name'], new_mesh))
        # Include every joint and frame, independently of FBX calibration.
        def poses():
            digest = hashlib.sha256()
            values = {}
            for name, joint in sorted(joints.items()):
                transform = bv.get_behaviour_by_name(joint, 'Transform')
                for key in ('global_position', 'global_rotation', 'local_position', 'local_rotation', 'local_scale'):
                    data = bv.get_behaviour_data(transform, key)
                    def numeric(frame):
                        value = dv.get_data_value(data, frame)
                        if key.endswith('rotation'):
                            value = value.to_rotation_matrix()
                        return np.asarray(value).copy()
                    samples = np.asarray([numeric(frame) for frame in range(dv.get_animation_size())])
                    values[name, key] = samples
                    digest.update(samples.tobytes())
            return digest.hexdigest(), values
        if changes:
            backups = root/'Backups'
            backups.mkdir(exist_ok=True)
            stamp = str(time.time_ns())
            path = root/'Animation.casc'
            shutil.copy2(path, backups/('before-skin-disk-'+stamp+'.casc'))
            target.save(str(path))
            shutil.copy2(path, backups/('before-skin-current-edits-'+stamp+'.casc'))
        # Native Save normalizes evaluated caches. Compare the repair against
        # that saved state, including the artist's current unsaved edits.
        before, samples = poses()
        if changes:
            def edit(editor, _update, _updater):
                be = editor.behaviour_editor()
                for mesh, dependency, mapped, _name, geometry in changes:
                    assert be.set_behaviour_asset(mesh, 'mesh', domain.assets_manager().add(geometry))
                    assert be.set_behaviour_asset(mesh, 'mesh_dependency', domain.assets_manager().add(dependency))
                    assert be.set_behaviour_model_objects_to_range(mesh, 'linked_objects', mapped)
            try:
                if not domain.modify('Repair linked character skin bindings', edit):
                    raise RuntimeError('Cascadeur did not apply the skin repair')
                for mesh, _dependency, mapped, _name, _geometry in changes:
                    if list(bv.get_behaviour_objects_range(mesh, 'linked_objects')) != mapped:
                        raise RuntimeError('The repaired skin did not retain its joint bindings')
            except Exception:
                manager.remove_application_scene(target)
                shutil.copy2(backups/('before-skin-current-edits-'+stamp+'.casc'), path)
                app.get_data_source_manager().load_scene(str(path))
                target = manager.current_scene()
                raise
        after, actual = poses()
        errors = {key: max(float(np.max(np.abs(actual[n, key]-s))) for (n, k), s in samples.items() if k == key)
                  for key in ('global_position', 'global_rotation', 'local_position', 'local_rotation', 'local_scale')}
        # Topology edits rebuild native float caches, even with untouched keys.
        # Reject changes beyond sub-millimetre evaluation noise.
        limits = {'global_position': .01, 'global_rotation': 1e-4,
                  'local_position': .0001, 'local_rotation': 1e-4, 'local_scale': 1e-6}
        if any(not np.isfinite(errors[k]) or errors[k] > limits[k] for k in limits):
            if changes:
                manager.remove_application_scene(target)
                shutil.copy2(backups/('before-skin-current-edits-'+stamp+'.casc'), path)
                app.get_data_source_manager().load_scene(str(path))
                target = manager.current_scene()
            raise RuntimeError('Skin repair was rolled back because joint motion changed: '+str(errors))
        verified = None
        if changes:
            try:
                target.save(str(path))
                tools = plan['tools']
                helper = Path(tools['settings_helper']).with_name('native_skin.mjs')
                verified = json.loads(subprocess.check_output(
                    [tools['node'], str(helper), str(backups/('before-skin-current-edits-'+stamp+'.casc')),
                     str(path), json.dumps([c[3] for c in changes])], text=True, encoding='utf-8',
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
            except Exception:
                manager.remove_application_scene(target)
                shutil.copy2(backups/('before-skin-current-edits-'+stamp+'.casc'), path)
                app.get_data_source_manager().load_scene(str(path))
                target = manager.current_scene()
                raise
        report = {'changed': bool(changes), 'repaired_meshes': [c[3] for c in changes],
                  'joint_animation_sha256_before': before, 'joint_animation_sha256_after': after,
                  'max_evaluation_difference': errors, 'structural_verification': verified,
                  'frames': dv.get_animation_size(), 'version': 1}
        return report
    finally:
        manager.remove_application_scene(donor)
        manager.remove_application_scene(baseline)
        manager.set_current_scene(target)


def create_group_rigs(domain, target, infos):
    """Give each skeleton disjoint RigInfo ownership before Quick Rig runs."""
    import rig_mode.on as rig_on
    import rig_mode.off as rig_off
    from rig_gen.add_support_info import create_rig_info
    model = domain.model_viewer()
    bv = model.behaviour_viewer()
    joints = [bv.get_behaviour_owner(b) for b in bv.get_behaviours('Joint')]
    def separate(editor, update, _updater):
        for info in infos:
            expected = set(info['bones'].values())
            owned = [joint for joint in joints if model.get_object_name(joint) in expected]
            if len(owned) != len(expected):
                raise ValueError('Imported joints do not match ' + info['name'])
            owner = update.root().create_object(info['prefix'] + 'Rig info').object_id()
            rig_info = create_rig_info(editor, owner, '', '')
            editor.behaviour_editor().set_behaviour_model_objects_to_range(rig_info, 'related_joints', owned)
    domain.modify('Separate transferred character rigs', separate)
    template_path = Path(__file__).resolve().parents[3] / 'autorig_templates/Mixamo_Namespace_Template_New.qrigcasc'
    for info in infos:
        template = json.loads(template_path.read_text(encoding='utf-8'))
        required = set()
        for document in template['Document']:
            for section in document.get('Sections', []):
                for entry in section.get('Names', []):
                    original = entry.get('Joint name')
                    if original:
                        if 'weapon' not in entry.get('Bone name', '').lower():
                            required.add(original)
                        entry['Joint name'] = info['bones'].get(original, info['prefix'] + original.replace(':', '_'))
                    if 'Joint path' in entry:
                        entry['Joint path'] = [info['bones'].get(n, info['prefix'] + n.replace(':', '_')) for n in entry['Joint path']]
        if not required.issubset(info['bones']):
            raise ValueError('Quick Rig template does not match ' + info['name'])
        bv = domain.model_viewer().behaviour_viewer()
        owner = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('RigInfo')
                     if any(model.get_object_name(j) in set(info['bones'].values())
                            for j in bv.get_behaviour_objects_range(b, 'related_joints')))
        def select(_editor, _update, _updater, session):
            session.take_selector().select({owner}, owner)
        domain.modify_with_session('Select transferred character', select)
        rig_on.run_raw(domain, [0.0, 0.5, 0.0])
        editor = csc.app.get_application().get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
        editor.set_is_create_autoposing(True)
        editor.create_from_qrt_by_content(json.dumps(template))
        rig_off.run(domain, True, change_view_mode=False)
    assert len(domain.model_viewer().behaviour_viewer().get_behaviours('RigInfo')) == len(infos)


def import_authored_keys(domain, plan):
    """New scenes only: retain source key times, then use native interpolation."""
    if plan is None:
        return None  # Previously staged jobs retain their original behaviour.
    if plan.get('policy') != 'blender-keys-v1':
        raise ValueError('Unknown source keyframe policy')
    viewer = domain.model_viewer()
    import numpy as np
    bv, dv = viewer.behaviour_viewer(), viewer.data_viewer()
    joint_checks = []
    for behaviour in bv.get_behaviours('Joint'):
        joint = bv.get_behaviour_owner(behaviour)
        owner = next((c for c in plan['characters'] if c['prefix'] is None
                      or viewer.get_object_name(joint).startswith(c['prefix'])), None)
        if owner:
            transform = bv.get_behaviour_by_name(joint, 'Transform')
            data = bv.get_behaviour_data(transform, 'global_position')
            rotation = bv.get_behaviour_data(transform, 'global_rotation')
            joint_checks.append((data, rotation, owner['frames'], np.asarray(
                [dv.get_data_value(data, f).copy() for f in owner['frames']]), np.asarray(
                [dv.get_data_value(rotation, f).to_rotation_matrix() for f in owner['frames']])))
    layers = domain.layers_viewer().layers_map()
    changes = []
    for layer_id, layer in layers.items():
        # The shared helper/audio track is static, not character animation.
        if len(list(layer.key_frame_indices())) <= 1:
            continue
        names = [viewer.get_object_name(obj) for obj in layer.obj_ids]
        owners = [c for c in plan['characters'] if c['prefix'] is None
                  or any(c['prefix'] in name for name in names)]
        if not owners:
            raise ValueError('Cannot assign source keys to an imported animation track')
        frames = sorted({f for c in owners for f in c['frames']})
        modes = {f: {c['interpolation'].get(str(f), 'STEP') for c in owners} for f in frames[:-1]}
        changes.append((layer_id, layer, frames, modes))

    def edit(editor, _update, _updater):
        le = editor.layers_editor()
        for layer_id, layer, frames, modes in changes:
            kept = set(frames)
            for frame in list(layer.key_frame_indices()):
                if frame not in kept:
                    le.unset_section(frame, layer_id)
            for frame in frames:
                le.set_fixed_interpolation_or_key_if_need(layer_id, frame, True)
                if frame in modes:
                    kinds = modes[frame]
                    kind = next(iter(kinds)) if len(kinds) == 1 else 'BEZIER'
                    def update(section, kind=kind):
                        section.interval.interpolation = getattr(csc.layers.layer.Interpolation, kind)
                    le.change_section(frame, layer_id, update)
    if changes and not domain.modify('Import authored Blender keyframes', edit):
        raise RuntimeError('Cascadeur could not apply the source keyframe timing')
    error = max((float(np.max(np.abs(np.asarray([dv.get_data_value(data, f) for f in frames])-before)))
                 for data, _r, frames, before, _rot in joint_checks), default=0)
    rotation_error = max((float(np.max(np.abs(np.asarray(
        [dv.get_data_value(rotation, f).to_rotation_matrix() for f in frames])-before)))
        for _p, rotation, frames, _pos, before in joint_checks), default=0)
    if not np.isfinite(error+rotation_error) or error > .01 or rotation_error > 1e-4:
        raise RuntimeError('Authored key poses changed during native interpolation setup')
    report = []
    for layer_id, _layer, frames, _modes in changes:
        actual = sorted(domain.layers_viewer().layer(layer_id).key_frame_indices())
        if actual != frames:
            raise RuntimeError('Imported keyframe times do not match Blender')
        report.append({'layer': str(layer_id), 'frames': actual})
    return {'policy': plan['policy'], 'layers': report, 'max_key_pose_position_error_cm': error,
            'max_key_pose_rotation_matrix_error': rotation_error}


def run(_scene):
    from scripts.blender_bridge.client_socket import ClientSocket
    from scripts.blender_bridge.commons import import_fbx, export_fbx
    class WorkflowSocket(ClientSocket):
        _port = 53146
    client = WorkflowSocket()
    try:
        request = client.receive_message()
        if request.get('expected_pid') and request['expected_pid'] != os.getpid():
            raise RuntimeError('Request reached a different Cascadeur instance; no project was modified.')
        if request.get('operation') == 'capabilities':
            client.send_message({'status': 'completed', 'version': [0, 4, 2],
                                 'schemas': ['animation-roundtrip-1', 'animation-roundtrip-2'], 'pid': os.getpid()})
            return  # Read-only deployment check; no project is selected, saved or closed.
        if request.get('operation') == 'timing':
            root = Path(request['revision']).resolve()
            manager = csc.app.get_application().get_scene_manager()
            matches = [s for s in manager.scenes() if s.get_path_name() and
                       Path(s.get_path_name()).resolve() == root / 'Animation.casc']
            if len(matches) != 1:
                raise ValueError('Open the linked Cascadeur project to inspect its timing.')
            target = matches[0]
            boundary = target.animation_boundary()
            client.send_message({'status': 'completed', 'frames': target.domain_scene().model_viewer().data_viewer().get_animation_size(),
                                 'boundary': {key: getattr(boundary, key) for key in
                                              ('first_frame', 'last_frame', 'first_visible_frame', 'last_visible_frame')}})
            return
        root = Path(request['revision']).resolve()
        meta = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        assert meta['schema'] in {'animation-roundtrip-1', 'animation-roundtrip-2'}
        assert (root / 'snapshot.blend').is_file()
        path = root / 'Animation.casc'
        app = csc.app.get_application()
        manager = app.get_scene_manager()
        if request['operation'] == 'audio-template':
            source = root/'audio-template-source.casc'
            if source.exists():
                raise ValueError('Preserving the existing audio template source')
            empty = manager.create_application_scene()
            manager.set_current_scene(empty)
            empty.save(str(source))
            client.send_message({'status':'completed','file':str(source)})
            return
        # Keep only one of OUR managed documents resident. Save and back up
        # its current edits first; never close or save an unmanaged artist tab.
        for previous in list(manager.scenes()):
            previous_path = Path(previous.get_path_name()).resolve() if previous.get_path_name() else None
            if not previous_path or previous_path == path or previous_path.name != 'Animation.casc':
                continue
            manifest = previous_path.parent / 'manifest.json'
            if not manifest.is_file():
                continue
            owned = json.loads(manifest.read_text(encoding='utf-8'))
            if owned.get('schema') not in {'animation-roundtrip-1', 'animation-roundtrip-2'}:
                continue
            backups = previous_path.parent / 'Backups'
            backups.mkdir(exist_ok=True)
            shutil.copy2(previous_path, backups / (str(time.time_ns()) + '.casc'))
            previous.save(str(previous_path))
            manager.remove_application_scene(previous)
        matches = [s for s in manager.scenes() if s.get_path_name() and
                   Path(s.get_path_name()).resolve() == path]
        assert len(matches) <= 1, 'More than one copy of this transfer is open'
        target = matches[0] if matches else None
        operation = request['operation']
        if operation == 'prepare' and path.exists():
            raise ValueError('This revision already has animation; it will not be overwritten.')
        if operation != 'prepare' and not path.exists():
            raise ValueError('Send this character first.')
        if target is None:
            if operation != 'prepare':
                align_saved_audio_fps(path, request.get('audio'), request.get('audio_tools'))
                if not app.get_data_source_manager().load_scene(str(path)):
                    raise RuntimeError('Could not open the saved Cascadeur project.')
                target = manager.current_scene()
                assert Path(target.get_path_name()).resolve() == path
            else:
                template = request.get('audio', {}).get('template') if request.get('audio') else None
                if template:
                    if Path(template).resolve().parent != root or not app.get_data_source_manager().load_scene(template):
                        raise ValueError('Could not load the private audio scene template')
                    target = manager.current_scene()
                else:
                    target = manager.create_application_scene()
        manager.set_current_scene(target)
        audio = request.get('audio')
        skin = repair_linked_skins(app, target, root, request.get('skin'))
        target, fps_changed = align_audio_fps(app, target, root, audio, request.get('audio_tools')) if operation != 'prepare' else (target, False)
        manager.set_current_scene(target)
        domain = target.domain_scene()
        settings = {'up_axis': 'Y', 'bake_animation': True, 'euler_filter': False}
        if operation == 'prepare':
            import_fbx(app, target, {'import_method': 'import_scene', 'import_settings': settings}, str(root / 'rest.fbx'))
            if 'characters' in meta:
                create_group_rigs(domain, target, meta['characters'])
            else:
                import rig_mode.on as rig_on
                import rig_mode.off as rig_off
                template = Path(__file__).resolve().parents[3] / 'autorig_templates/Mixamo_Namespace_Template_New.qrigcasc'
                rig_on.run_raw(domain, [0.0, 0.5, 0.0])
                editor = app.get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
                editor.set_is_create_autoposing(True)
                editor.create_from_qrt_by_fileName(str(template))
                rig_off.run(domain, True, change_view_mode=False)
                assert len(domain.model_viewer().behaviour_viewer().get_behaviours('RigInfo')) == 1
            import_fbx(app, target, {'import_method': 'import_animation', 'import_settings': settings}, str(root / 'blocking.fbx'))
            keyframes = import_authored_keys(domain, meta.get('keyframes'))
            export_fbx(app, target, {'export_method': 'export_all_objects', 'export_settings': settings}, str(root / 'baseline.fbx'))
            music = sync_audio(target, root, audio)
            target.save(str(path))
            if not path.is_file() or Path(target.get_path_name()).resolve() != path:
                raise RuntimeError('Cascadeur did not save the new transfer. Source files remain unchanged.')
        elif operation == 'return':
            backups = root / 'Backups'
            backups.mkdir(exist_ok=True)
            stamp = str(time.time_ns())
            shutil.copy2(path, backups / (stamp + '.casc'))
            target.save(str(path))
            returned = root / ('return-' + stamp + '.fbx')
            export_fbx(app, target, {'export_method': 'export_all_objects', 'export_settings': settings}, str(returned))
        elif operation != 'open':
            raise ValueError('Unknown operation')
        else:
            music = sync_audio(target, root, audio)
            if music['changed'] or fps_changed or skin['changed']:
                backups = root/'Backups'
                backups.mkdir(exist_ok=True)
                shutil.copy2(path, backups/('before-audio-' + str(time.time_ns()) + '.casc'))
                target.save(str(path))
            if request.get('skin'):
                (root/'skin-binding.json').write_text(json.dumps(skin, indent=2), encoding='utf-8')
        if audio is not None and operation in {'prepare', 'open'}:
            (root/'audio-current.json').write_text(json.dumps(audio, indent=2), encoding='utf-8')
            if audio['status'] == 'ready':
                (root/'native-rate.json').write_text(json.dumps({'fps':audio['native_fps']}),encoding='utf-8')
        # Focus the transferred character without changing any animation.
        if operation in {'prepare', 'open'}:
            actions = app.get_action_manager()
            actions.call_action('VisualizerStateController.AllModes.AutoPosing mode')
            target.active_viewport().domain_viewport().set_mode_visualizers(csc.view.ViewportMode.AutoPosing)
            model = domain.model_viewer()
            bv, dv = model.behaviour_viewer(), model.data_viewer()
            points = [dv.get_data_value(bv.get_behaviour_data(bv.get_behaviour_by_name(
                bv.get_behaviour_owner(b), 'Transform'), 'global_position'), 0) for b in bv.get_behaviours('Joint')]
            if points:
                import numpy as np
                viewport = target.active_viewport().domain_viewport()
                viewport.camera().set_target(np.asarray((np.min(points, axis=0) + np.max(points, axis=0)) * .5, dtype=np.float32))
                viewport.camera().zoom_to_points(points)
                viewport.set_camera_struct(viewport.camera_struct())
        current_audio = json.loads((root/'audio-current.json').read_text(encoding='utf-8')) if (root/'audio-current.json').exists() else None
        native_fps = json.loads((root/'native-rate.json').read_text(encoding='utf-8'))['fps'] if (root/'native-rate.json').exists() else meta.get('baseline_fps', meta['fps'])
        client.send_message({'status': 'completed', 'frames': domain.model_viewer().data_viewer().get_animation_size(),
                             'file': str(returned) if operation == 'return' else str(path), 'fps': native_fps,
                             'audio': music if operation in {'prepare', 'open'} else current_audio, 'skin': skin,
                             'keyframes': keyframes if operation == 'prepare' else meta.get('keyframes')})
    except Exception:
        client.send_message({'status': 'error', 'message': traceback.format_exc()})
    finally:
        client.close()
