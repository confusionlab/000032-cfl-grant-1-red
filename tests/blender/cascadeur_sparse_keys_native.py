"""Native half of the isolated sparse-key regression.

Copy into Cascadeur's commands/externals with an adjacent JSON file containing
{"output": "/absolute/repo/artifacts/cascadeur-scene-bridge/keyframe-audit"}.
Run commands.externals.cascadeur_sparse_keys_native after Blender's prepare;
wait for cascadeur-test.json before running Blender's verify.
"""
import json
from pathlib import Path
import traceback

import csc


def run(_scene):
    from commands.externals import cascadeur_scene as bridge
    config = json.loads(Path(__file__).with_suffix('.json').read_text())
    output = Path(config['output']).resolve()
    request = json.loads((output/'request.json').read_text())
    assert 'artifacts' in output.parts
    assert Path(request['working_file']).resolve().is_relative_to(output.parent)
    original = bridge._compact_keys

    def compared(domain, request):
        loader = bridge._loader(csc.app.get_application().current_scene())
        settings = csc.fbx.FbxSettings()
        settings.bake_animation = True
        settings.apply_euler_filter = False
        loader.set_settings(settings)
        loader.export_all_objects(str(output/'before.fbx'))
        result = original(domain, request)
        loader.export_all_objects(str(output/'after.fbx'))
        return result

    bridge._compact_keys = compared
    try:
        result = bridge.export_scene(request, lambda _: None)
        domain = csc.app.get_application().current_scene().domain_scene()
        model = domain.model_viewer()
        result['layers'] = [{'name': layer.header.name,
                             'keys': list(layer.key_frame_indices()),
                             'objects': [model.get_object_name(obj) for obj in layer.obj_ids][:4]}
                            for layer in domain.layers_viewer().layers_map().values()]
        (output/'cascadeur-test-error.txt').unlink(missing_ok=True)
        (output/'cascadeur-test.json').write_text(json.dumps(result, indent=2))
    except Exception:
        (output/'cascadeur-test-error.txt').write_text(traceback.format_exc())
        raise
    finally:
        bridge._compact_keys = original
