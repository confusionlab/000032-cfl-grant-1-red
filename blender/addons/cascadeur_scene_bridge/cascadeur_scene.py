# SPDX-License-Identifier: GPL-3.0-or-later
"""Cascadeur command; installed beside the existing bridge, never replaces it."""
import json
import copy
from pathlib import Path
import shutil
import struct
import time
import zipfile

import csc


def command_name():
    return 'External commands.Blender Scene Bridge'


def _metadata(folder):
    path = Path(folder) / 'scene.json'
    return json.loads(path.read_text()) if path.is_file() else None


def _write(folder, data):
    path = Path(folder) / 'scene.json'
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(data, indent=2))
    temporary.replace(path)


def _target(working, create=False):
    manager = csc.app.get_application().get_scene_manager()
    working = Path(working)
    target = next((s for s in manager.scenes() if s.get_path_name() and
                   Path(s.get_path_name()).resolve() == working.resolve()), None)
    if target is None:
        if not working.is_file() and not create:
            raise ValueError('Export this Blender scene once before opening or importing it.')
        if working.is_file():
            app = csc.app.get_application()
            app.get_data_source_manager().load_scene(str(working))
            target = next((s for s in manager.scenes() if s.get_path_name() and
                           Path(s.get_path_name()).resolve() == working.resolve()), None)
            if target is None:
                raise RuntimeError('Cascadeur did not open its saved scene.')
        else:
            target = manager.create_application_scene()
    manager.set_current_scene(target)
    return target


def _loader(target):
    return csc.app.get_application().get_tools_manager().get_tool('FbxSceneLoader').get_fbx_loader(target)


def _save(target, path):
    target.save(str(path))
    if not Path(path).is_file() or not Path(path).stat().st_size:
        raise RuntimeError('Cascadeur did not save its scene file.')


def _export_return(target, path):
    """Native FBX export omits hidden tracks, even for export_all_objects."""
    ds = target.domain_scene()
    hidden = [key for key, layer in ds.layers_viewer().layers_map().items()
              if not layer.is_visible]

    def visibility(model, value):
        for key in hidden:
            model.layers_editor().set_visible_for_layer(value, key)

    try:
        if hidden and not ds.modify('Bridge: include hidden characters',
                                    lambda model, *args: visibility(model, True)):
            raise RuntimeError('Could not include hidden tracks in the return export.')
        loader = _loader(target)
        settings = csc.fbx.FbxSettings()
        settings.bake_animation = True
        settings.apply_euler_filter = False
        loader.set_settings(settings)
        loader.export_all_objects(str(path))
    finally:
        if hidden and not ds.modify('Bridge: restore character visibility',
                                    lambda model, *args: visibility(model, False)):
            raise RuntimeError('Could not restore track visibility after the return export.')


def _seed_settings(source, output, fps):
    """Set FPS in a generated EMPTY project, preserving native ZIP payloads.

    The Python API has no FPS setter. Cascadeur uses ZIP method 93 (Zstandard),
    unsupported by its Python 3.11 zipfile. Copy compressed payloads verbatim;
    replace only the empty project's settings with an ordinary stored entry.
    No artist-owned project is ever rewritten by this helper.
    """
    settings = {
        'Header': {'Type': 'SceneSettings', 'Format': 'TEXT', 'FileVersion': '1.0.0'},
        'Data': {'FPS': fps, 'Gravity': 980.0, 'UnitLength': 'cm', 'FirstFrame': 0,
                 'ShowIntrenalFrames': False, 'Environment': '',
                 'LightDirection': {'x': .7, 'y': -1., 'z': -.8},
                 'LightColor': {'x': .9, 'y': .9, 'z': .9}, 'LightIntensity': 100000.},
    }
    with zipfile.ZipFile(source) as original, open(source, 'rb') as raw, zipfile.ZipFile(output, 'w') as result:
        for entry in original.infolist():
            if entry.filename == 'scene/scene_settings.json':
                result.writestr(entry.filename, json.dumps(settings), compress_type=zipfile.ZIP_STORED)
                continue
            raw.seek(entry.header_offset)
            header = raw.read(30)
            if header[:4] != b'PK\x03\x04':
                raise ValueError('Invalid generated Cascadeur project archive')
            name_size, extra_size = struct.unpack_from('<HH', header, 26)
            raw.seek(name_size + extra_size, 1)
            cloned = copy.copy(entry)
            cloned.flag_bits &= ~8  # sizes and CRC are already known
            cloned.header_offset = result.fp.tell()
            result.fp.write(cloned.FileHeader(False))
            remaining = entry.compress_size
            while remaining:
                chunk = raw.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError('Truncated generated Cascadeur project archive')
                result.fp.write(chunk)
                remaining -= len(chunk)
            result.filelist.append(cloned)
            result.NameToInfo[cloned.filename] = cloned
            result.start_dir = result.fp.tell()
            result._didModify = True


def _new_target(request):
    manager = csc.app.get_application().get_scene_manager()
    temporary = manager.create_application_scene()
    manager.set_current_scene(temporary)
    transfer = Path(request['transfer'])
    seed = transfer / 'empty.casc'
    prepared = transfer / 'scene-settings.casc'
    _save(temporary, seed)
    _seed_settings(seed, prepared, request['fps'])
    manager.remove_application_scene(temporary)
    target = _target(prepared)
    if abs(target.gravity_per_frame() - 980.0 / request['fps'] ** 2) > 1e-3:
        raise RuntimeError('Cascadeur did not apply the Blender shot frame rate.')
    return target


def _focus(target):
    import numpy as np
    scene = target.domain_scene()
    bv = scene.behaviour_viewer()
    dv = scene.data_viewer()
    points = []
    for joint in bv.get_behaviours('Joint'):
        obj = bv.get_behaviour_owner(joint)
        transform = bv.get_behaviour_by_name(obj, 'Transform')
        points.append(dv.get_data_value(bv.get_behaviour_data(transform, 'global_position'), scene.get_current_frame()))
    csc.app.get_application().get_action_manager().call_action('VisualizerStateController.AllModes.AutoPosing mode')
    viewport = target.active_viewport().domain_viewport()
    viewport.set_mode_visualizers(csc.view.ViewportMode.AutoPosing)
    if points:
        center = (np.min(points, axis=0) + np.max(points, axis=0)) * .5
        viewport.camera().set_target(np.asarray(center, dtype=np.float32))
        viewport.camera().zoom_to_points(points)
        viewport.set_camera_struct(viewport.camera_struct())


def _template(info):
    root = Path(__file__).resolve().parents[4] / 'autorig_templates'
    filename = 'Mixamo_Namespace_Template_New.qrigcasc' if 'mixamorig:Hips' in info['bones'] else 'Mixamo_No_Namespace_Template_New.qrigcasc'
    data = json.loads((root / filename).read_text())
    required = set()
    for document in data['Document']:
        for section in document.get('Sections', []):
            for entry in section.get('Names', []):
                name = entry.get('Joint name')
                if name:
                    if 'weapon' not in entry.get('Bone name', '').lower():
                        required.add(name)
                    entry['Joint name'] = info['prefix'] + name.replace(':', '_')
                if 'Joint path' in entry:
                    entry['Joint path'] = [info['prefix'] + n.replace(':', '_') for n in entry['Joint path']]
    missing = required - set(info['bones'])
    if missing:
        raise ValueError(info['name'] + ': automatic rigging needs a Mixamo skeleton. Missing ' + ', '.join(sorted(missing)[:6]))
    return json.dumps(data)


def _counts(scene):
    viewer = scene.behaviour_viewer()
    return {name: len(viewer.get_behaviours(name)) for name in ('Point', 'AutoPosingLink', 'RigInfo')}


def _character_label(info):
    import re
    name = info.get('display_name') or info['name']
    match = re.search(r'(?:^|[. _])(Red|Black)(?:$|[. _])', name, re.IGNORECASE)
    if match:
        return match.group(1).capitalize()
    return name.rsplit('.Control.', 1)[-1].removesuffix('.Rig')


def _organize_tracks(scene, request, dry_run=False):
    """Arrange rig tracks before importing the Blender animation.

    CoM generation considers all scene joints when choosing its track. Use
    RigInfo membership instead. Prepare destination timing before moving objects.
    Do not call this on artist animation: native moves can solve poses again.
    """
    mv, bv, lv = scene.model_viewer(), scene.behaviour_viewer(), scene.layers_viewer()
    root = lv.root_id()
    layers = lv.layers_map()
    folders = lv.folders_map()
    characters = []
    ownership = {}
    labels = set()
    for info in request['characters']:
        label = _character_label(info)
        if label in labels:
            label = info['name']
        labels.add(label)
        matches = []
        for rig in bv.get_behaviours('RigInfo'):
            joints = set(bv.get_behaviour_objects_range(rig, 'related_joints'))
            if any(mv.get_object_name(obj).startswith(info['prefix']) for obj in joints):
                matches.append((rig, joints))
        if len(matches) != 1:
            raise ValueError('Cannot identify a unique rig for ' + info['name'])
        rig, joints = matches[0]
        owned = set(bv.get_behaviour_objects_range(rig, 'rig_objects')) | joints
        owned.add(bv.get_behaviour_owner(rig))
        for obj in owned:
            if obj in ownership:
                raise ValueError('The character rigs share an object; refusing to guess its owner.')
            ownership[obj] = len(characters)
        hips = [obj for obj in joints if mv.get_object_name(obj).endswith(('mixamorig_Hips', 'mixamorigHips', '__Hips'))]
        if len(hips) != 1:
            raise ValueError('Cannot identify the pelvis track for ' + info['name'])
        item = lv.layer_id_by_obj_id(hips[0])
        parent = lv.header(item).parent
        while parent != root:
            item, parent = parent, lv.header(parent).parent
        if item not in folders:
            raise ValueError('The character has no separate rig folder: ' + info['name'])
        characters.append({'info': info, 'label': label, 'folder': item, 'rig': rig})
    for obj in mv.get_objects():
        if obj in ownership:
            continue
        candidates = [i for i, char in enumerate(characters) if char['info']['prefix'] in mv.get_object_name(obj)]
        if len(candidates) == 1:
            ownership[obj] = candidates[0]
    centers = {bv.get_behaviour_owner(b) for b in bv.get_behaviours('CenterOfMass')}
    def inside_folder(layer_id, folder_id):
        parent = layers[layer_id].header.parent
        while parent != root:
            if parent == folder_id:
                return True
            parent = folders[parent].header.parent
        return False
    relocations = {}
    names = []
    for obj, index in ownership.items():
        char = characters[index]
        old_id = lv.layer_id_by_obj_id(obj)
        is_center = obj in centers
        inside = inside_folder(old_id, char['folder'])
        if is_center:
            names.append((obj, char['label'] + ' · Center of Mass'))
            correct = inside and layers[old_id].header.name == 'Center of Mass' and layers[old_id].obj_ids == {obj}
            if correct:
                continue
        elif inside:
            continue
        kind = 'Center of Mass' if is_center else 'Rig Helpers'
        relocations.setdefault((index, kind, old_id), set()).add(obj)
    cameras = []
    for camera in request.get('cameras', []):
        objects = mv.get_objects(camera['export_name'])
        if len(objects) != 1:
            raise ValueError('Cannot identify camera ' + camera['name'])
        camera_layer = lv.layer_id_by_obj_id(objects[0])
        if layers[camera_layer].obj_ids != {objects[0]}:
            raise ValueError('The camera shares an animation track; refusing to change its keys.')
        cameras.append((camera_layer, camera['name']))
    camera_folder = next((fid for fid, folder in folders.items()
                          if folder.header.parent == root and folder.header.name == 'Cameras'), None)
    changed = bool(relocations or any(mv.get_object_name(obj) != name for obj, name in names)
                   or any(folders[c['folder']].header.name != c['label'] for c in characters)
                   or any(layers[lid].header.name != name or layers[lid].header.parent != camera_folder for lid, name in cameras)
                   or any(not layer.obj_ids for layer in layers.values())
                   or any(fid != root and not folder.children_ids() for fid, folder in folders.items()))
    if not changed:
        return {'changed': False, 'characters': [c['label'] for c in characters]}
    if dry_run:
        guid = lambda value: value.to_string()
        return {'root': guid(root),
                'characters': [{'label': c['label'], 'folder': guid(c['folder']),
                                'rig_owner': guid(bv.get_behaviour_owner(c['rig']))} for c in characters],
                'names': [{'object': guid(obj), 'name': name} for obj, name in names],
                'relocations': [{'character': index, 'name': kind, 'source': guid(old_id),
                                 'objects': [guid(obj) for obj in objects]}
                                for (index, kind, old_id), objects in relocations.items()],
                'camera_folder': guid(camera_folder) if camera_folder else None,
                'cameras': [{'layer': guid(layer), 'name': name} for layer, name in cameras]}
    def apply(model, update, updater):
        editor = model.layers_editor()
        for char in characters:
            editor.set_name(char['label'], char['folder'])
            model.set_object_name(bv.get_behaviour_owner(char['rig']), char['label'] + ' · Rig')
        for obj, name in names:
            model.set_object_name(obj, name)
        for (index, kind, old_id), objects in relocations.items():
            new_id = editor.create_layer(kind, characters[index]['folder'])
            sections = {}
            for frame, source in layers[old_id].sections.items():
                section = csc.layers.layer.Section()
                section.key.common = source.key.common
                section.key.label = source.key.label
                section.key.tangents = source.key.tangents
                section.interval.common = source.interval.common
                section.interval.interpolation = source.interval.interpolation
                sections[frame] = section
            editor.set_sections(sections, new_id)
            # The high-level move transfers each object's animated settings and
            # source sections. Copying a whole Section would also copy settings
            # belonging to objects that remain on the old track.
            model.move_objects_to_layer(list(objects), new_id)
        if cameras:
            camera_root = camera_folder or editor.create_folder('Cameras', root, False)
            for layer_id, name in cameras:
                editor.set_name(name, layer_id)
                if layers[layer_id].header.parent != camera_root:
                    editor.move_item(layer_id, camera_root)
        editor.delete_empty_layers()
        editor.delete_empty_folders()
    if not scene.modify_update('Organize scene characters and cameras', apply):
        raise RuntimeError('Cascadeur could not organize the scene tracks.')
    return {'changed': True, 'characters': [c['label'] for c in characters],
            'tracks_split': len(relocations), 'cameras': len(cameras)}


def _create_rigs(scene, target, infos, templates, progress):
    import rig_mode.on as rig_on
    import rig_mode.off as rig_off
    from rig_gen.add_support_info import create_rig_info
    mv = scene.model_viewer()
    bv = scene.behaviour_viewer()
    joints = [bv.get_behaviour_owner(b) for b in bv.get_behaviours('Joint')]
    # Establish disjoint ownership before entering rig mode. Otherwise Cascadeur
    # treats both humanoids as one character and the second quick-rig replaces the first.
    def create(model, update, updater):
        for info in infos:
            owned = [joint for joint in joints if mv.get_object_name(joint).startswith(info['prefix'])]
            expected = {info['prefix'] + name.replace(':', '_') for name in info['bones']}
            if not expected.issubset({mv.get_object_name(joint) for joint in owned}):
                raise ValueError('FBX joint names did not survive import for ' + info['name'])
            owner = update.root().create_object(info['prefix'] + 'Rig info').object_id()
            rig_info = create_rig_info(model, owner, '', '')
            model.behaviour_editor().set_behaviour_model_objects_to_range(rig_info, 'related_joints', owned)
    scene.modify('Separate Blender character rigs', create)
    for info, template in zip(infos, templates):
        progress('Creating AutoPosing for ' + info['name'] + '…')
        bv = scene.behaviour_viewer()
        owner = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('RigInfo')
                     if any(mv.get_object_name(j).startswith(info['prefix'])
                            for j in bv.get_behaviour_objects_range(b, 'related_joints')))
        def select(model, update, updater, session):
            session.take_selector().select({owner}, owner)
        scene.modify_with_session('Select Blender character', select)
        rig_on.run_raw(scene, [0.0, .5, 0.0])
        editor = csc.app.get_application().get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
        editor.set_is_create_autoposing(True)
        editor.create_from_qrt_by_content(template)
        rig_off.run(scene, True, change_view_mode=True)


def _compact_keys(scene, request):
    """Keep sampled poses as Fixed interpolation, not thousands of authoring keys."""
    characters = request['characters']
    if not all('bone_keys' in info for info in characters):
        return None  # Requests prepared by older versions need a fresh Blender Export.
    mv, bv = scene.model_viewer(), scene.behaviour_viewer()
    definitions = characters + request.get('cameras', [])
    ownership = {}
    for index, info in enumerate(characters):
        for rig_info in bv.get_behaviours('RigInfo'):
            joints = list(bv.get_behaviour_objects_range(rig_info, 'related_joints'))
            if any(mv.get_object_name(j).startswith(info['prefix']) for j in joints):
                objects = list(bv.get_behaviour_objects_range(rig_info, 'rig_objects')) + joints
                objects.append(bv.get_behaviour_owner(rig_info))
                ownership.update({obj: index for obj in objects})
    for index, info in enumerate(request.get('cameras', []), len(characters)):
        ownership.update({obj: index for obj in mv.get_objects(info['export_name'])})
    count = request['frame_end']-request['frame_start']+1
    plans = []
    empty = []
    for layer_id, layer in scene.layers_viewer().layers_map().items():
        if not layer.obj_ids:
            empty.append(layer_id)
            continue
        names = {mv.get_object_name(obj) for obj in layer.obj_ids}
        owners = {ownership[obj] for obj in layer.obj_ids if obj in ownership}
        for index, info in enumerate(characters):
            if any(info['prefix'] in name for name in names):
                owners.add(index)
        if not owners:
            continue
        # Fixed interpolation needs two boundary keys to retain its samples.
        anchors = {0, count-1}
        motion_end = 0
        for index in owners:
            info = definitions[index]
            anchors.update(info.get('object_keys', []))
            if index >= len(characters):
                motion_end = max(motion_end, info.get('motion_end', count-1))
                continue
            bones = [name for name in info['bones'] if info['prefix'] + name.replace(':', '_') in names]
            for name in bones:
                anchors.update(info['bone_keys'].get(name, []))
            motion_end = max(motion_end, max((info.get('bone_motion_end', {}).get(name, count-1)
                                              for name in (bones or info['bones'])), default=0))
        anchors.add(motion_end)
        sections = {frame for frame in anchors if 0 <= frame < count}
        old = set(layer.key_frame_indices())
        if old != sections:
            plans.append((layer_id, len(old), sections))
    def apply(model, update, domain):
        editor = model.layers_editor()
        for layer_id in empty:
            editor.delete_layer(layer_id)
        editor.delete_empty_folders()
        for layer_id, _, anchors in plans:
            layer = scene.layers_viewer().layer(layer_id)
            sections = {}
            for frame in sorted(anchors):
                section = csc.layers.layer.Section()
                section.key = layer.actual_key(frame)
                section.interval = layer.actual_section(frame).interval
                section.interval.interpolation = csc.layers.layer.FIXED
                sections[frame] = section
            editor.set_sections(sections, layer_id)
    if not scene.modify('Keep source keys and sampled inbetweens', apply):
        raise RuntimeError('Cascadeur could not restore the source keyframe layout.')
    return {'keys_before': sum(old for _, old, _ in plans),
            'keys_after': sum(len(sections) for _, _, sections in plans),
            'empty_tracks_removed': len(empty)}


def export_scene(request, progress):
    # Preflight every template before opening/modifying a Cascadeur scene.
    templates = [_template(info) for info in request['characters']]
    folder = Path(request['folder'])
    working = Path(request['working_file'])
    metadata = _metadata(folder)
    existing = working.is_file()
    if metadata and abs(metadata['fps'] - request['fps']) > 1e-5:
        raise ValueError('The shot FPS changed. Archive its generated scene folder and export a fresh setup.')
    if metadata and metadata['characters'] != request['characters']:
        # Action labels can change without changing the skeleton.
        identity = lambda items: [(c['name'], c['prefix'], c['bones']) for c in items]
        if identity(metadata['characters']) != identity(request['characters']):
            raise ValueError('The shot character roster or skeleton changed. Archive its scene folder before exporting a new setup.')
    target = _target(working) if existing else _new_target(request)
    scene = target.domain_scene()
    loader = _loader(target)
    if existing:
        # Save in-app edits before overriding animation; retain the exact previous project.
        _save(target, working)
        backup = folder / 'Backups'
        backup.mkdir(exist_ok=True)
        stamp = str(time.time_ns())
        shutil.copy2(working, backup / (working.stem + '-' + stamp + '.casc'))
        if metadata:
            (backup / (stamp + '-scene.json')).write_text(json.dumps(metadata, indent=2))
    pending = dict(request, pending=True)
    _write(folder, pending)
    if not existing:
        progress('Importing ' + request['scene_name'] + ' characters…')
        loader.import_model(str(Path(request['transfer']) / 'rest.fbx'))
        _create_rigs(scene, target, request['characters'], templates, progress)
    counts = _counts(scene)
    if not all(counts.values()) or counts['RigInfo'] < len(request['characters']):
        raise RuntimeError('Cascadeur did not create a complete control rig for every character: ' + str(counts))
    mv = scene.model_viewer()
    bv = scene.behaviour_viewer()
    joint_names = {mv.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('Joint')}
    expected_joints = {info['prefix'] + name.replace(':', '_')
                       for info in request['characters'] for name in info['bones']}
    if not expected_joints.issubset(joint_names):
        raise ValueError('The saved Cascadeur skeleton changed. Restore its backup or export a fresh setup.')
    # Upgrade projects created by earlier bridge versions without rebuilding rigs.
    for camera in request.get('cameras', []):
        if not mv.get_objects(camera['export_name']):
            progress('Importing camera ' + camera['name'] + '…')
            loader.add_model(camera['model_file'])
        if len(mv.get_objects(camera['export_name'])) != 1:
            raise RuntimeError('Cascadeur did not import a unique camera: ' + camera['name'])
        obj = mv.get_objects(camera['export_name'])[0]
        if bv.get_behaviour_by_name(obj, 'Camera').is_null():
            raise RuntimeError('Cascadeur imported an object without camera settings: ' + camera['name'])
    requested_camera_names = {camera['export_name'] for camera in request.get('cameras', [])}
    stale_cameras = {obj for camera in (metadata or {}).get('cameras', [])
                     if camera['export_name'] not in requested_camera_names
                     for obj in mv.get_objects(camera['export_name'])
                     if not bv.get_behaviour_by_name(obj, 'Camera').is_null()}
    if stale_cameras:
        scene.modify('Remove obsolete Blender cameras', lambda model, update, updater: model.delete_objects(stale_cameras))
    # Arrange the rest/setup state first: moving animated controls through the
    # native editor can solve poses again. Import animation into the final layout.
    organization = _organize_tracks(scene, request)
    progress('Updating ' + request['scene_name'] + ' animation…')
    loader.import_animation(str(Path(request['transfer']) / 'animation.fbx'))
    if _counts(scene) != counts:
        raise RuntimeError('Animation import changed the shot control rigs.')
    expected_frames = request['frame_end'] - request['frame_start'] + 1
    if scene.data_viewer().get_animation_size() < expected_frames:
        raise RuntimeError('Cascadeur imported fewer animation frames than this Blender shot.')
    key_layout = _compact_keys(scene, request)
    scene.set_current_frame(0)
    _focus(target)
    _save(target, working)
    baseline = Path(request['transfer']) / 'baseline.fbx'
    settings = csc.fbx.FbxSettings()
    settings.bake_animation = True
    settings.apply_euler_filter = False
    loader.set_settings(settings)
    loader.export_all_objects(str(baseline))
    if not baseline.is_file() or not baseline.stat().st_size:
        raise RuntimeError('Cascadeur did not export its return baseline.')
    request = dict(request, baseline_file=str(baseline), controls=counts, key_layout=key_layout,
                   organization=organization, organization_version=1, pending=False)
    _write(folder, request)
    return {'status': 'success', 'working_file': str(working), 'controls': counts,
            'key_layout': key_layout, 'organization': organization}


def dispatch(request, progress):
    operation = request['operation']
    if operation == 'export':
        results = [export_scene(item, progress) for item in request['scenes']]
        return {'status': 'success', 'scenes': results}
    metadata = _metadata(request['folder'])
    if not metadata or metadata.get('pending'):
        raise ValueError('Export this Blender scene successfully before opening or importing it.')
    target = _target(metadata['working_file'])
    if operation == 'open':
        return {'status': 'success'}
    if operation != 'import':
        raise ValueError('Unknown scene bridge operation')
    _save(target, metadata['working_file'])
    path = Path(metadata['transfer']) / 'return.fbx'
    _export_return(target, path)
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError('Cascadeur did not produce the return animation.')
    return {'status': 'success', 'file': str(path), 'metadata': metadata}


def run(scene):
    from .client_socket import ClientSocket
    client = None
    try:
        client = ClientSocket()
        request = client.receive_message()
        result = dispatch(request, lambda message: client.send_message({'status': 'progress', 'message': message}))
        client.send_message(result)
    except Exception as exc:
        scene.error('Blender Scene Bridge: ' + str(exc))
        if client:
            client.send_message({'status': 'error', 'message': str(exc)})
    finally:
        if client:
            client.close()
