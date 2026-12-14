import csc,json,time
from pathlib import Path
def run(scene):
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge');recovery=root/'Cascadeur test recovery';recovery.mkdir(exist_ok=True)
    app=csc.app.get_application();manager=app.get_scene_manager();preserved=[]
    # Only run from the original recovery tab, so its callback context survives.
    if manager.current_scene().get_path_name()!=str(root/'Original Cascadeur recovery.casc'):
        raise RuntimeError('Focus original recovery before clearing test tabs.')
    for i,target in enumerate(list(manager.scenes())):
        domain=target.domain_scene();bv=domain.behaviour_viewer();mv=domain.model_viewer()
        names=[mv.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('Joint')]
        if names and all(any(name.startswith(tag) for tag in {'CBec8d1f50__', 'CB9ec8a6a9__', 'CB91a4f6ff__'}) for name in names):
            path=recovery/('final-'+str(time.time_ns())+'-'+str(i)+'.casc')
            target.save(str(path));preserved.append(str(path))
            manager.remove_application_scene(target)
    (root/'final-cascadeur-state.json').write_text(json.dumps({'preserved':preserved,'current':manager.current_scene().get_path_name(),'remaining':[s.get_path_name() for s in manager.scenes()]},indent=2))
