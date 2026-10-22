"""Blender-master character setup. State is saved locally, not tied to this Python reload."""
from pathlib import Path
import json
import os
import platform
import re
import shutil
import time

import csc


def storage_directory():
    if platform.system() == 'Darwin':
        root = Path.home() / 'Library' / 'Application Support'
    elif platform.system() == 'Windows':
        root = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
    else:
        root = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local' / 'share')))
    result = root / 'Cascadeur Bridge' / 'Characters'
    result.mkdir(parents=True, exist_ok=True)
    return result


def template_for(scene):
    mv = scene.model_viewer(); bv = scene.behaviour_viewer()
    names = {mv.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('Joint')}
    root = Path(__file__).resolve().parents[4] / 'autorig_templates'
    filename = 'Mixamo_Namespace_Template_New.qrigcasc' if 'mixamorig:Hips' in names else 'Mixamo_No_Namespace_Template_New.qrigcasc'
    template = root / filename
    data = json.loads(template.read_text())
    body = next(d for d in data['Document'] if d['Title'] == 'Body')
    required = {entry['Joint name'] for section in body['Sections'] for entry in section.get('Names', [])
                if entry.get('Joint name') and 'weapon' not in entry.get('Bone name', '').lower()}
    missing = sorted(required - names)
    if missing:
        raise ValueError('Automatic AutoPosing currently supports Mixamo humanoids. Missing joints: '
                         + ', '.join(missing[:8]) + '. Use a manual import mode for another skeleton.')
    return template


def controls(scene):
    bv = scene.behaviour_viewer()
    return {name: len(bv.get_behaviours(name)) for name in ('Point', 'AutoPosingLink', 'RigInfo')}


def activate_autoposing(view_scene):
    # Use the application action to keep the toolbar and viewport mode in sync.
    app = csc.app.get_application()
    actions = app.get_action_manager()
    actions.call_action('VisualizerStateController.AllModes.AutoPosing mode')
    actions.call_action('Viewport.ViewMode.AutoPosing mode')
    viewport = view_scene.active_viewport().domain_viewport()
    if viewport.mode_visualizers() != csc.view.ViewportMode.AutoPosing:
        raise RuntimeError('Cascadeur could not activate AutoPosing mode.')


def _frame_character(view_scene):
    scene = view_scene.domain_scene(); bv = scene.behaviour_viewer(); dv = scene.data_viewer()
    points = []
    for bh in bv.get_behaviours('Joint'):
        obj = bv.get_behaviour_owner(bh)
        transform = bv.get_behaviour_by_name(obj, 'Transform')
        points.append(dv.get_data_value(bv.get_behaviour_data(transform, 'global_position'), scene.get_current_frame()))
    viewport = view_scene.active_viewport().domain_viewport()
    activate_autoposing(view_scene)
    if points:
        import numpy as np
        center = (np.min(points, axis=0) + np.max(points, axis=0)) * .5
        viewport.camera().set_target(np.asarray(center, dtype=np.float32))
        viewport.camera().zoom_to_points(points)
        viewport.set_camera_struct(viewport.camera_struct())


def prepare_character(request, progress):
    app = csc.app.get_application(); manager = app.get_scene_manager()
    key = request.get('source_key', '')
    if not re.fullmatch(r'[a-f0-9]{24}', key):
        raise ValueError('Invalid Blender character identity')
    animation_path = Path(request['file_path'])
    rest_path = Path(request['rest_path'])
    if not animation_path.is_file() or not rest_path.is_file():
        raise FileNotFoundError('Blender transfer files are missing. Send the character again.')
    root = storage_directory()
    name = re.sub(r'[^\w .-]', '_', request.get('character_name', 'Character'))[:70]
    working = root / (name + '-' + key + '.casc')
    metadata_path = root / (key + '.json')
    metadata = json.loads(metadata_path.read_text()) if metadata_path.is_file() else None
    # The metadata owns the persistent path, even if the Blender character is renamed later.
    if metadata:
        working = Path(metadata['working_file'])
        if sorted(metadata['bone_names']) != sorted(request['bone_names']):
            raise ValueError('This character skeleton changed. Use a new character name for a new rig setup.')
    target = next((s for s in manager.scenes() if s.get_path_name() and
                   Path(s.get_path_name()).resolve() == working.resolve()), None)
    new_setup = target is None and not (metadata and working.is_file())
    if target is None:
        target = manager.create_application_scene()
        manager.set_current_scene(target)
        if not new_setup:
            progress('Opening the saved character rig…')
            csc.app.ProjectLoader.load_from(str(working), target.domain_scene())
    manager.set_current_scene(target)
    scene = target.domain_scene()
    loader = app.get_tools_manager().get_tool('FbxSceneLoader').get_fbx_loader(target)
    if new_setup:
        progress('Importing the character rest pose…')
        loader.import_model(str(rest_path))
        template = template_for(scene)
        progress('Creating Mixamo controls and AutoPosing…')
        import rig_mode.on as rig_on
        import rig_mode.off as rig_off
        rig_on.run_raw(scene, [0.0, .5, 0.0])
        editor = app.get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
        editor.set_is_create_autoposing(True)
        editor.create_from_qrt_by_fileName(str(template))
        rig_off.run(scene, True, change_view_mode=True)
    counts = controls(scene)
    if not all(counts.values()):
        raise RuntimeError('Cascadeur could not generate a complete AutoPosing rig. See its Event log.')
    if working.is_file():
        target.save(str(working))
        backup_dir = root / 'Backups'; backup_dir.mkdir(exist_ok=True)
        backup_stem = working.stem + '-' + str(time.time_ns())
        shutil.copyfile(working, backup_dir / (backup_stem + '.casc'))
        if metadata:
            if metadata.get('baseline_file') and Path(metadata['baseline_file']).is_file():
                shutil.copyfile(metadata['baseline_file'], backup_dir / (backup_stem + '-baseline.fbx'))
            (backup_dir / (backup_stem + '.json')).write_text(json.dumps(metadata, indent=2))
    if metadata:
        metadata['pending'] = True
        metadata_path.write_text(json.dumps(metadata, indent=2))
    progress('Applying Blender animation to the existing controls…')
    loader.import_animation(str(animation_path))
    after = controls(scene)
    if after != counts:
        raise RuntimeError('The character controls changed during animation import.')
    if scene.data_viewer().get_animation_size() < 1:
        raise RuntimeError('No animation was imported.')
    scene.set_current_frame(0)
    _frame_character(target)
    target.save(str(working))
    baseline = root / (key + '-baseline.fbx')
    export_settings = csc.fbx.FbxSettings()
    export_settings.bake_animation = True
    export_settings.apply_euler_filter = False
    loader.set_settings(export_settings)
    temporary_baseline = root / (key + '-baseline-' + str(time.time_ns()) + '.fbx')
    loader.export_all_objects(str(temporary_baseline))
    if not temporary_baseline.is_file() or temporary_baseline.stat().st_size == 0:
        raise RuntimeError('Could not save the animation baseline for a safe return to Blender.')
    temporary_baseline.replace(baseline)
    metadata = {
        'source_key': key, 'working_file': str(working), 'character_name': request['character_name'],
        'bone_names': request['bone_names'], 'fps': request['fps'], 'frame_start': request['frame_start'],
        'frame_end': request['frame_end'], 'controls': after, 'baseline_file': str(baseline),
    }
    temporary = metadata_path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(metadata, indent=2)); temporary.replace(metadata_path)
    activate_autoposing(target)
    return {'status': 'success', 'message': 'AutoPosing ready · character created' if new_setup else 'Animation updated · AutoPosing retained',
            'working_file': str(working), 'controls': after, 'created': new_setup}
