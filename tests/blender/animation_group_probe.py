"""Temporary native diagnostic. Only marked private group fixtures are accepted."""
import json
import os
from pathlib import Path
import traceback
import csc


def name():
    return 'Project diagnostics.Group animation roundtrip'


def run(_scene):
    from scripts.blender_bridge.client_socket import ClientSocket
    client = ClientSocket()
    try:
        request = client.receive_message()
        root = Path(request['revision']).resolve()
        assert (root / 'roundtrip-test.json').is_file()
        assert (root / 'snapshot.blend').is_file()
        meta = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        assert meta['schema'] == 'animation-roundtrip-2'
        assert request['expected_pid'] == os.getpid()
        app = csc.app.get_application()
        matches = [s for s in app.get_scene_manager().scenes() if s.get_path_name()
                   and Path(s.get_path_name()).resolve() == root / 'Animation.casc']
        assert len(matches) == 1, [s.get_path_name() for s in app.get_scene_manager().scenes()]
        target = matches[0]
        domain = target.domain_scene()
        model = domain.model_viewer()
        bv, dv = model.behaviour_viewer(), model.data_viewer()
        ownership = []
        for bh in bv.get_behaviours('RigInfo'):
            ownership.append(sorted(model.get_object_name(j) for j in bv.get_behaviour_objects_range(bh, 'related_joints')))
        # Native motion evidence, independent of the baseline-subtraction return.
        joint_motion = {}
        for info in meta['characters']:
            samples = []
            for original in ('mixamorig:Hips', 'mixamorig:LeftHand', 'mixamorig:RightFoot'):
                remote = info['bones'][original]
                joint = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Joint')
                             if model.get_object_name(bv.get_behaviour_owner(b)) == remote)
                data = bv.get_behaviour_data(bv.get_behaviour_by_name(joint, 'Transform'), 'global_position')
                samples.append([dv.get_data_value(data, f).tolist() for f in range(dv.get_animation_size())])
            joint_motion[info['name']] = samples
        moved = None
        meshes = {bv.get_behaviour_owner(b): b for b in bv.get_behaviours('MeshObject')}
        skins = {model.get_object_name(obj): [model.get_object_name(j) for j in bv.get_behaviour_objects_range(b, 'linked_objects')]
                 for obj, b in meshes.items()}
        mesh_moved = {}
        if request['operation'] == 'edit':
            import numpy as np
            before_meshes = {obj: np.asarray(csc.domain.calc_skinned_mesh(domain, obj, 0).positions) for obj in meshes}
            info = next(i for i in meta['characters'] if i['name'] == request['character'])
            remote = info['bones']['mixamorig:LeftHand']
            point = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Point')
                         if model.get_object_name(bv.get_behaviour_owner(b)) == remote + '_MainPoint')
            data = bv.get_behaviour_data(bv.get_behaviour_by_name(point, 'Transform'), 'global_position')
            values = [dv.get_data_value(data, f).copy() for f in range(dv.get_animation_size())]
            joint = next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Joint')
                         if model.get_object_name(bv.get_behaviour_owner(b)) == remote)
            check = bv.get_behaviour_data(bv.get_behaviour_by_name(joint, 'Transform'), 'global_position')
            before = dv.get_data_value(check, 0).copy()
            def edit(editor, _update, updater):
                for key, layer in domain.layers_viewer().layers_map().items():
                    if point in layer.obj_ids:
                        for frame in range(len(values)):
                            editor.layers_editor().set_fixed_interpolation_or_key_if_need(key, frame, True)
                editor.layers_editor().normalize_sections(domain)
                for frame, value in enumerate(values):
                    editor.data_editor().set_data_value(data, frame, value + np.asarray(request['delta_cm'], dtype=np.float32))
                    updater.run_update({data}, frame)
            domain.modify_update('Isolated group test hand control edit', edit)
            moved = (dv.get_data_value(check, 0) - before).tolist()
            assert float(np.linalg.norm(moved)) > 1
            mesh_moved = {model.get_object_name(obj): float(np.max(np.linalg.norm(
                np.asarray(csc.domain.calc_skinned_mesh(domain, obj, 0).positions)-values, axis=1)))
                for obj, values in before_meshes.items()}
            target.save(str(root / 'Animation.casc'))
        client.send_message({'status': 'completed', 'ownership': ownership, 'moved_cm': moved,
                             'frames': dv.get_animation_size(), 'pid': os.getpid(), 'joint_motion_cm': joint_motion,
                             'skin_joints': skins, 'mesh_moved_cm': mesh_moved})
    except Exception:
        client.send_message({'status': 'error', 'message': traceback.format_exc()})
    finally:
        client.close()
