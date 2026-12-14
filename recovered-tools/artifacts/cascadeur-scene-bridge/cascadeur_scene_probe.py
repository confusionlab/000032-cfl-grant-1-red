import csc,json
from pathlib import Path
def run(scene):
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge')
    recovery=root/'Cascadeur test recovery';recovery.mkdir(exist_ok=True)
    app=csc.app.get_application();manager=app.get_scene_manager()
    result={'preserved':[]}
    for i,target in enumerate(list(manager.scenes())):
        domain=target.domain_scene();bv=domain.behaviour_viewer();mv=domain.model_viewer()
        names=[mv.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('Joint')]
        if names and all(name.startswith('CB') for name in names):
            path=recovery/('test-'+str(i)+'.casc')
            target.save(str(path));result['preserved'].append(str(path))
            manager.remove_application_scene(target)
    target=manager.create_application_scene();manager.set_current_scene(target)
    info=json.loads((root/'fixture-single-info.json').read_text())
    loader=app.get_tools_manager().get_tool('FbxSceneLoader').get_fbx_loader(target)
    loader.import_scene(str(Path(info['transfer'])/'rest.fbx'))
    result['settings_methods']=dir(target.get_setting_handler())
    target.save(str(root/'fps-probe.casc'))
    manager.remove_application_scene(target)
    result['remaining_scenes']=[{'name':s.name(),'path':s.get_path_name()} for s in manager.scenes()]
    (root/'probe.json').write_text(json.dumps(result,indent=2))
