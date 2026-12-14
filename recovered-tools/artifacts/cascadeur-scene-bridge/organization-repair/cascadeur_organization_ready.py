import csc,json,traceback
from pathlib import Path

def run(_):
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        plan=json.loads((root/'layout-plan.json').read_text());manifest=json.loads((root/'restart-manifest.json').read_text())
        app=csc.app.get_application();manager=app.get_scene_manager()
        views=list(manager.scenes())
        target=next(view for view in views if view.get_path_name()==plan['original'])
        for entry in manifest:
            view=next(view for view in views if view.get_path_name()==entry['reopen'])
            view.domain_scene().set_current_frame(entry['frame'])
        manager.set_current_scene(target)
        scene=target.domain_scene();lv=scene.layers_viewer();bv=scene.behaviour_viewer();mv=scene.model_viewer()
        folders=lv.folders_map();layers=lv.layers_map()
        assert scene.data_viewer().get_animation_size()==2180
        assert set(f.header.name for f in folders.values() if f.header.parent==lv.root_id())=={'Red','Black','Cameras'}
        assert all(layer.obj_ids for layer in layers.values())
        centers=[]
        for behavior in bv.get_behaviours('CenterOfMass'):
            obj=bv.get_behaviour_owner(behavior);layer=layers[lv.layer_id_by_obj_id(obj)]
            label=folders[layer.header.parent].header.name
            assert mv.get_object_name(obj)==label+' · Center of Mass'
            assert layer.header.name=='Center of Mass'
            centers.append({'name':mv.get_object_name(obj),'character':label,'keys':len(list(layer.key_frame_indices()))})
        (root/'ready-after-restart.json').write_text(json.dumps({'file':target.get_path_name(),'frame':scene.get_current_frame(),'frames':scene.data_viewer().get_animation_size(),'centers':centers,'documents':[view.get_path_name() for view in views],'passed':True},indent=2))
    except Exception:(root/'ready-error.txt').write_text(traceback.format_exc())
