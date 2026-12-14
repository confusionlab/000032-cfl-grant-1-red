import csc,json
from pathlib import Path
def run(scene):
    app=csc.app.get_application();manager=app.get_scene_manager()
    path=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/Original Cascadeur recovery.casc')
    target=next((s for s in manager.scenes() if s.get_path_name() and Path(s.get_path_name()).resolve()==path),None)
    if target is None:
        app.get_data_source_manager().load_scene(str(path))
    else:
        manager.set_current_scene(target)
    Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/focus-original.json').write_text(json.dumps({'current':manager.current_scene().get_path_name()}))
