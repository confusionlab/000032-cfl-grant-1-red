"""Disposable-scene diagnostic, not a replacement bridge.

Copy to Cascadeur's scripts directory as project_roundtrip_probe.py only for
the validation session. Requests use the installed upstream bridge socket.
"""
from pathlib import Path
import traceback

import csc


def name():
    return 'Project diagnostics.Official bridge round trip'


def run(_scene):
    from scripts.blender_bridge.client_socket import ClientSocket
    client = ClientSocket()
    try:
        request = client.receive_message()
        path = Path(request['scene_file']).resolve()
        assert (path.name.startswith('OfficialRoundtrip-') or
                (path.name == 'Animation.casc' and (path.parent / 'roundtrip-test.json').is_file())) and path.suffix == '.casc'
        assert (path.parent / 'snapshot.blend').is_file()
        manager = csc.app.get_application().get_scene_manager()
        if request['operation'] == 'new':
            target = manager.create_application_scene()
            manager.set_current_scene(target)
            target.save(str(path))
        else:
            matches = [s for s in manager.scenes() if s.get_path_name() and
                       Path(s.get_path_name()).resolve() == path]
            assert len(matches) == 1, {'expected': str(path), 'matches': len(matches),
                                       'open': [s.get_path_name() for s in manager.scenes()]}
            target = matches[0]
            manager.set_current_scene(target)
        domain = target.domain_scene()
        if request['operation'] == 'settings':
            handler = target.get_setting_handler()
            client.send_message({'status': 'completed', 'methods': [n for n in dir(handler) if not n.startswith('_')]})
            return
        if request['operation'] == 'rig':
            import rig_mode.on as rig_on
            import rig_mode.off as rig_off
            template = Path(__file__).resolve().parents[3] / 'autorig_templates/Mixamo_Namespace_Template_New.qrigcasc'
            assert template.is_file()
            rig_on.run_raw(domain, [0.0, 0.5, 0.0])
            editor = csc.app.get_application().get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
            editor.set_is_create_autoposing(True)
            editor.create_from_qrt_by_fileName(str(template))
            rig_off.run(domain, True, change_view_mode=False)
        model = domain.model_viewer()
        bv, dv = model.behaviour_viewer(), model.data_viewer()
        joints = [(bv.get_behaviour_owner(b), b) for b in bv.get_behaviours('Joint')]
        names = [model.get_object_name(obj) for obj, _ in joints]
        if request['operation'] == 'controls':
            result = {kind: [model.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours(kind)]
                      for kind in ('Point', 'BoxView', 'AutoPosingLink', 'RigInfo')}
            client.send_message({'status': 'completed', 'controls': result})
            return
        if request['operation'] == 'control_data':
            point = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Point')
                         if model.get_object_name(bv.get_behaviour_owner(b)) == 'mixamorig:LeftHand_MainPoint')
            result = {}
            for kind in ('Point', 'Transform', 'AutoPosingLink'):
                bh = bv.get_behaviour_by_name(point, kind)
                result[kind] = {}
                for key in ('position', 'local_position', 'global_position', 'point_position', 'value'):
                    try:
                        result[kind][key] = str(bv.get_behaviour_data(bh, key))
                    except RuntimeError:
                        pass
            result['methods'] = [n for n in dir(bv) if 'data' in n]
            client.send_message({'status': 'completed', 'data': result})
            return
        edited = None
        if request['operation'] == 'edit_control':
            import numpy as np
            point = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Point')
                         if model.get_object_name(bv.get_behaviour_owner(b)) == 'mixamorig:LeftHand_MainPoint')
            joint = next(obj for obj, _ in joints if model.get_object_name(obj) == 'mixamorig:LeftHand')
            data = bv.get_behaviour_data(bv.get_behaviour_by_name(point, 'Transform'), 'global_position')
            check = bv.get_behaviour_data(bv.get_behaviour_by_name(joint, 'Transform'), 'global_position')
            before = dv.get_data_value(check, 0).copy()
            values = [dv.get_data_value(data, frame).copy() for frame in range(dv.get_animation_size())]
            def move_control(editor, _update, updater):
                layers = [key for key, layer in domain.layers_viewer().layers_map().items() if point in layer.obj_ids]
                for layer in layers:
                    for frame in range(len(values)):
                        editor.layers_editor().set_fixed_interpolation_or_key_if_need(layer, frame, True)
                editor.layers_editor().normalize_sections(domain)
                for frame, value in enumerate(values):
                    editor.data_editor().set_data_value(data, frame, value + np.asarray([10., 0., 0.], dtype=np.float32))
                    updater.run_update({data}, frame)
            domain.modify_update('Disposable test: move hand control 10 cm', move_control)
            movement = float(np.linalg.norm(dv.get_data_value(check, 0) - before))
            assert movement > 1, ('Control failed to move the actual hand joint', movement)
            edited = {'control': model.get_object_name(point), 'joint_movement_cm': movement}
        if request['operation'] == 'edit':
            candidates = [obj for obj, _ in joints if model.get_object_name(obj).endswith('LeftHand')]
            assert len(candidates) == 1, names
            obj = candidates[0]
            transform = bv.get_behaviour_by_name(obj, 'Transform')
            data = bv.get_behaviour_data(transform, 'local_rotation')
            global_data = bv.get_behaviour_data(transform, 'global_rotation')
            before_global = dv.get_data_value(global_data, 0).to_rotation_matrix().copy()
            values = [dv.get_data_value(data, frame) for frame in range(dv.get_animation_size())]
            delta = csc.math.Rotation.from_euler(0.25, 0.0, 0.0).to_quaternion()

            def modify(editor, _update, updater):
                layers = [key for key, layer in domain.layers_viewer().layers_map().items()
                          if obj in layer.obj_ids]
                assert layers, 'Edited joint must own a timeline track'
                for layer in layers:
                    for frame in range(len(values)):
                        editor.layers_editor().set_fixed_interpolation_or_key_if_need(layer, frame, True)
                editor.layers_editor().normalize_sections(domain)
                for frame, value in enumerate(values):
                    rotation = csc.math.Rotation.from_quaternion(delta * value.to_quaternion())
                    editor.data_editor().set_data_value(data, frame, rotation)
                    updater.run_update({data}, frame)

            domain.modify_update('Disposable test: rotate left hand 0.25 radians', modify)
            edited = model.get_object_name(obj)
            after_global = dv.get_data_value(global_data, 0).to_rotation_matrix()
            assert float(((after_global - before_global) ** 2).sum()) > 0.01, 'Native edit did not change pose'
        target.save(str(path))  # Persist only this guarded disposable fixture.
        client.send_message({'status': 'completed', 'joints': names,
                             'frames': dv.get_animation_size(), 'edited_joint': edited,
                             'rig_info_count': len(bv.get_behaviours('RigInfo'))})
    except Exception:
        client.send_message({'status': 'error', 'message': traceback.format_exc()})
    finally:
        client.close()
