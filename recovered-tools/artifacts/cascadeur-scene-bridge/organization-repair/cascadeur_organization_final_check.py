import csc,json,traceback,copy
from pathlib import Path

def run(_):
    from . import cascadeur_scene as bridge
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    app=csc.app.get_application();manager=app.get_scene_manager();original=manager.current_scene()
    try:
        request=json.loads((root.parent/'keyframe-audit/request.json').read_text())
        destination=root/'automatic-layout-fixture';destination.mkdir(exist_ok=True)
        request.update(folder=str(destination),working_file=str(destination/'Automatic layout.casc'))
        result=bridge.export_scene(request,lambda message:None)
        target=manager.current_scene();domain=target.domain_scene();lv=domain.layers_viewer();bv=domain.behaviour_viewer();mv=domain.model_viewer()
        folders=lv.folders_map();layers=lv.layers_map()
        top=[f.header.name for f in folders.values() if f.header.parent==lv.root_id()]
        centers=[]
        for behavior in bv.get_behaviours('CenterOfMass'):
            obj=bv.get_behaviour_owner(behavior);layer=layers[lv.layer_id_by_obj_id(obj)]
            centers.append({'name':mv.get_object_name(obj),'track':layer.header.name,'character':folders[layer.header.parent].header.name})
        assert set(top)=={'Red','Black','Cameras'},top
        assert all(c['name']==c['character']+' · Center of Mass' and c['track']=='Center of Mass' for c in centers)
        assert len(centers)==2
        assert all(layer.obj_ids for layer in layers.values())
        assert bridge._organize_tracks(domain,request)['changed']==False
        report={'result':result,'top_folders':top,'centers':centers,'frames':domain.data_viewer().get_animation_size(),'idempotent':True}
        (root/'automatic-layout-verification.json').write_text(json.dumps(report,indent=2))
        manager.set_current_scene(original);app.get_data_source_manager().close_scene(target)
        scenes=[]
        for index,view in enumerate(manager.scenes()):
            path=view.get_path_name();frame=view.domain_scene().get_current_frame()
            if view==original:
                view.save(path)
                backup=root/'Ready to animate - before restart.casc';view.save(str(backup));view.save(path)
                reopen=path
            else:
                backup=root/('Other open scene '+str(index)+'.casc');view.save(str(backup));reopen=str(backup)
            scenes.append({'original':path,'reopen':reopen,'backup':str(backup),'frame':frame})
        manager.set_current_scene(original)
        (root/'restart-manifest.json').write_text(json.dumps(scenes,indent=2))
    except Exception:
        manager.set_current_scene(original)
        (root/'final-check-error.txt').write_text(traceback.format_exc())
