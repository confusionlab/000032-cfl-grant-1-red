"""Temporary native import check: new scene only, original projects untouched."""
import json
import os
from pathlib import Path
import traceback
import numpy as np
import csc


def name(): return 'GVHMR diagnostics.Verify source FBX import'


def run(_scene):
    request_file = Path(os.environ['LOCALAPPDATA'])/'GVHMR-WSL/native-verification/job.json'
    request = json.loads(request_file.read_text(encoding='utf-8-sig'))
    result_path = Path(request['result']).resolve()
    try:
        if request['expected_pid'] != os.getpid(): raise ValueError('A different native instance answered')
        folder = Path(request['folder']).resolve()
        with np.load(folder/'motion-joints.npz', allow_pickle=False) as source:
            expected, names, fps = source['joints'], source['names'].tolist(), float(source['fps'])
        output = result_path.parent/'GVHMR-Sample.casc'
        if output.exists(): raise ValueError('Preserving existing native check; use a new output directory')
        app = csc.app.get_application()
        manager = app.get_scene_manager()
        previous = manager.current_scene()
        target = manager.create_application_scene()
        manager.set_current_scene(target)
        from scripts.blender_bridge.commons import import_fbx
        import_fbx(app, target, {'import_method': 'import_scene',
                   'import_settings': {'up_axis': 'Y', 'bake_animation': True, 'euler_filter': False}}, str(folder/'motion.fbx'))
        model = target.domain_scene().model_viewer()
        bv, dv = model.behaviour_viewer(), model.data_viewer()
        frames = dv.get_animation_size()
        if frames != len(expected): raise ValueError(f'Native frame count changed: {frames} vs {len(expected)}')
        joints = {}
        for joint in bv.get_behaviours('Joint'):
            obj = bv.get_behaviour_owner(joint)
            joint_name = model.get_object_name(obj).split(':')[-1]
            if joint_name in joints: raise ValueError('Ambiguous native joint identity')
            transform = bv.get_behaviour_by_name(obj, 'Transform')
            joints[joint_name] = bv.get_behaviour_data(transform, 'global_position')
        error = 0.
        for index, joint_name in enumerate(names):
            if joint_name not in joints: raise ValueError(f'Missing native joint: {joint_name}; found {list(joints)}')
            # Cascadeur's domain positions use centimeters; the source is meters.
            measured = np.array([dv.get_data_value(joints[joint_name], frame).copy() for frame in range(frames)])*.01
            error = max(error, float(np.max(np.linalg.norm(measured-expected[:, index], axis=-1))))
        if not np.isfinite(error) or error > .001: raise ValueError(f'Native source import changed joint positions: {error} m')
        target.save(str(output))
        if previous: manager.set_current_scene(previous)
        result = {'status': 'completed', 'frames': frames, 'fps': fps, 'jointsChecked': len(names),
                  'maxPositionErrorMeters': error, 'file': str(output),
                  'scope': 'source skeleton import; no character retargeting or AutoPhysics'}
    except Exception:
        result = {'status': 'error', 'message': traceback.format_exc()}
    result_path.write_text(json.dumps(result, indent=2), encoding='utf-8')
