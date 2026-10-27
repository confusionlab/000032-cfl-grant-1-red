# SPDX-License-Identifier: GPL-3.0-or-later
"""Orchestration only. Installed alongside, never over, upstream bridge scripts."""
from pathlib import Path
import json
import os
import shutil
import time
import traceback
import csc


def name():
    return 'Animation Roundtrip.Managed transfer'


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
            client.send_message({'status': 'completed', 'version': [0, 3, 0],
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
                if not app.get_data_source_manager().load_scene(str(path)):
                    raise RuntimeError('Could not open the saved Cascadeur project.')
                target = manager.current_scene()
                assert Path(target.get_path_name()).resolve() == path
            else:
                target = manager.create_application_scene()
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
            export_fbx(app, target, {'export_method': 'export_all_objects', 'export_settings': settings}, str(root / 'baseline.fbx'))
            target.save(str(path))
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
        client.send_message({'status': 'completed', 'frames': domain.model_viewer().data_viewer().get_animation_size(),
                             'file': str(returned) if operation == 'return' else str(path)})
    except Exception:
        client.send_message({'status': 'error', 'message': traceback.format_exc()})
    finally:
        client.close()
