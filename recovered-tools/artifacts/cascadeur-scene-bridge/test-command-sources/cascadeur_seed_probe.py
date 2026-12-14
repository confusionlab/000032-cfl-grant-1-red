import csc,json
from pathlib import Path
def run(scene):
    from .cascadeur_scene import _new_target,_save
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge')
    info=json.loads((root/'fixture-single-info.json').read_text())
    target=_new_target(info)
    _save(target,root/'fps-seed-probe.casc')
    (root/'fps-seed-probe.json').write_text(json.dumps({'path':target.get_path_name(),'gravity':target.gravity_per_frame()}))
    csc.app.get_application().get_scene_manager().remove_application_scene(target)
