import csc,json,shutil,traceback
from pathlib import Path

def run(_):
    from . import cascadeur_scene as bridge
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        audit=json.loads((root/'audit.json').read_text())['scenes'][0]
        manager=csc.app.get_application().get_scene_manager()
        assert manager.current_scene().get_path_name()==audit['file'], 'Artist changed the active tab; do not close it'
        for old in list(manager.scenes()):
            if old.get_path_name()==str(root/'Repaired animation preview.casc'):
                manager.remove_application_scene(old)
        working=root/'before-retry.casc'
        target=bridge._target(working);domain=target.domain_scene()
        loader=bridge._loader(target);settings=csc.fbx.FbxSettings();settings.bake_animation=True;settings.apply_euler_filter=False;loader.set_settings(settings)
        target.save(str(root/'before-final.casc'))
        result=bridge._organize_tracks(domain,audit['metadata'])
        result['repeat']=bridge._organize_tracks(domain,audit['metadata'])
        target.save(str(root/'Repaired animation preview.casc'))
        loader.export_all_objects(str(root/'after.fbx'))
        lv=domain.layers_viewer();mv=domain.model_viewer();bv=domain.behaviour_viewer()
        result['folders']=[{'id':i.to_string(),'name':f.header.name,'parent':f.header.parent.to_string(),'children':len(f.children_ids())} for i,f in lv.folders_map().items()]
        result['layers']=[{'id':i.to_string(),'name':l.header.name,'parent':l.header.parent.to_string(),'objects':[mv.get_object_name(o) for o in l.obj_ids],'keys':list(l.key_frame_indices())} for i,l in lv.layers_map().items()]
        result['centers']=[{'name':mv.get_object_name(bv.get_behaviour_owner(b)),'track':lv.layer_id_by_obj_id(bv.get_behaviour_owner(b)).to_string()} for b in bv.get_behaviours('CenterOfMass')]
        (root/'preview-result.json').write_text(json.dumps(result,indent=2))
        bridge._target(audit['file'])
    except Exception:(root/'preview-error.txt').write_text(traceback.format_exc())
