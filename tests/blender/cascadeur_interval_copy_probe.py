"""Native interval-copy check on explicitly marked disposable .casc copies only."""
import ctypes
import json
import os
from pathlib import Path
import traceback

import csc
import numpy as np


def probe_steps(config_path):
    config_path = Path(config_path).resolve()
    root = config_path.parent
    config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    assert config['schema'] == 'disposable-interval-probe-1'
    executable = ctypes.create_unicode_buffer(32768)
    ctypes.windll.kernel32.GetModuleFileNameW(None, executable, len(executable))
    assert Path(executable.value).resolve() == Path(config['executable']).resolve(), 'Wrong Cascadeur instance; no scene changed'
    app = csc.app.get_application()
    manager = app.get_scene_manager()
    output = root / 'PasteValidation.casc'
    assert not output.exists(), 'Preserve previous validation results'
    try:
        def load(filename):
            path = root / filename
            assert path.is_file() and path.resolve().parent == root
            assert app.get_data_source_manager().load_scene(str(path)), filename
            return manager.current_scene()

        source = load('Source-matched.casc')
        target = load('Target-copy.casc')
        mapping = config['mapping']
        frames = min(61, source.domain_scene().model_viewer().data_viewer().get_animation_size(),
                     target.domain_scene().model_viewer().data_viewer().get_animation_size())
        assert frames > 1

        def objects(scene):
            viewer = scene.domain_scene().model_viewer()
            by_name = {viewer.get_object_name(o): o for o in viewer.get_objects()}
            by_id = {str(o): o for o in viewer.get_objects()}
            for item in config['mapping']:
                key = 'targetId' if scene == target else 'sourceId'
                assert item[key] in by_id, ('Missing expected controller identity', item[key])
                by_name[item['targetName']] = by_id[item[key]]
            return viewer, by_name

        def positions(scene, names):
            viewer, by_name = objects(scene)
            bv, dv = viewer.behaviour_viewer(), viewer.data_viewer()
            return {name: np.asarray([dv.get_data_value(
                bv.get_behaviour_data(bv.get_behaviour_by_name(by_name[name], 'Transform'), 'global_position'), f).copy()
                for f in range(frames)]) for name in names}

        source_names = [item['targetName'] for item in mapping]
        viewer, by_name = objects(target)
        bv = viewer.behaviour_viewer()
        other_names = [viewer.get_object_name(bv.get_behaviour_owner(joint)) for joint in bv.get_behaviours('Joint')]
        other_names = [name for name in other_names if name.startswith(config['otherPrefix'])]

        def select(scene):
            manager.set_current_scene(scene)
            viewer, by_name = objects(scene)
            selected = {by_name[name] for name in source_names}
            domain = scene.domain_scene()
            def apply(_editor, _update, _updater, session):
                session.take_selector().select(selected, next(iter(selected)))
                session.set_current_frame(0)
            assert domain.modify_with_session('Disposable interval-copy selection', apply) is not False
            layer_ids = [key for key, layer in domain.layers_viewer().layers_map().items()
                         if selected.intersection(layer.obj_ids)]
            assert layer_ids
            domain.get_layers_selector().set_full_selection_by_parts(layer_ids, 0, frames - 1)
            indices = domain.get_layers_selector().selection().all_frame_indices()
            assert indices.first() == 0 and indices.last() == frames - 1, 'Unexpected native interval selection'

        select(source)
        expected = positions(source, source_names)
        app.get_action_manager().call_action('Copier.Copy interval')
        # Yield to the native UI between copy and paste, matching manual use.
        yield {'stage': 'copied', 'frames': frames, 'controllers': len(mapping)}
        select(target)
        before_other = positions(target, other_names)
        before = positions(target, source_names)
        app.get_action_manager().call_action('Copier.Paste interval')
        yield {'stage': 'pasted'}
        after = positions(target, source_names)
        after_other = positions(target, other_names)

        def errors(a, b):
            return {name: float(np.max(np.linalg.norm(a[name] - b[name], axis=-1))) for name in a}

        per_box = errors(expected, after)
        hip = next(name for name in source_names if name.endswith('mixamorig_Hips_Box'))
        offset = after[hip][0] - expected[hip][0]
        report = {
            'status': 'completed', 'pid': os.getpid(), 'frames': frames, 'boxes': len(mapping),
            'maxBoxPositionErrorCm': max(per_box.values()),
            'perBoxPositionErrorCm': per_box,
            'changedControllers': sum(error > .001 for error in errors(before, after).values()),
            'otherCharacterMaxPositionChangeCm': max(errors(before_other, after_other).values(), default=0.),
            'initialPlacementOffsetCm': offset.tolist(),
            'rootTrajectoryErrorAfterPlacementCm': float(np.max(np.linalg.norm(after[hip] - expected[hip] - offset, axis=-1))),
            'maxBoxErrorAfterPlacementCm': max(float(np.max(np.linalg.norm(after[name] - expected[name] - offset, axis=-1))) for name in expected),
            'hips': {'source': expected[hip][[0, frames//2, -1]].tolist(), 'target': after[hip][[0, frames//2, -1]].tolist()},
        }
        report['passed'] = report['maxBoxPositionErrorCm'] < .1 and report['otherCharacterMaxPositionChangeCm'] < .001
        target.save(str(output))
        (root / 'probe-result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        yield report
    except Exception:
        (root / 'probe-result.json').write_text(json.dumps({'status': 'error', 'message': traceback.format_exc()}, indent=2), encoding='utf-8')
        raise


def run_probe(config_path):
    result = None
    for result in probe_steps(config_path):
        pass
    return result
