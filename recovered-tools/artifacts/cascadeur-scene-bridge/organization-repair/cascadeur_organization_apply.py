import csc,json,shutil,traceback,zipfile,time
from pathlib import Path

def run(_):
    from . import cascadeur_scene as bridge
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        plan=json.loads((root/'layout-plan.json').read_text())
        verified=json.loads((root/'saved-file-load-verification.json').read_text());assert verified['passed']
        app=csc.app.get_application();target=app.get_scene_manager().current_scene()
        assert target.get_path_name()==plan['original']
        original=Path(plan['original']);domain=target.domain_scene();frame=domain.get_current_frame()
        guard=root/'Immediately before final repair.casc'
        target.save(str(guard));target.save(str(original))
        with zipfile.ZipFile(guard) as a,zipfile.ZipFile(plan['source']) as b:
            if a.getinfo('scene/scene.json').CRC!=b.getinfo('scene/scene.json').CRC:
                (root/'apply-stale.json').write_text(json.dumps({'latest':str(guard),'reason':'Current artist data changed; regenerate from this snapshot'}));return
        csc.app.ProjectLoader.load_from(str(root/'Organized artist animation.casc'),domain)
        domain.set_current_frame(frame)
        assert domain.data_viewer().get_animation_size()==verified['frames']
        target.save(str(original))
        metadata=dict(plan['metadata'],organization_version=1,organization={'characters':['Black','Red'],'saved_animation_preserved':True})
        bridge._write(original.parent,metadata)
        lv=domain.layers_viewer();bv=domain.behaviour_viewer();mv=domain.model_viewer()
        result={'file':str(original),'frames':domain.data_viewer().get_animation_size(),'frame':domain.get_current_frame(),'counts':bridge._counts(domain),'folders':[{'name':f.header.name,'id':i.to_string(),'parent':f.header.parent.to_string(),'children':len(f.children_ids())} for i,f in lv.folders_map().items()],'centers':[{'name':mv.get_object_name(bv.get_behaviour_owner(c)),'track':lv.layer_id_by_obj_id(bv.get_behaviour_owner(c)).to_string()} for c in bv.get_behaviours('CenterOfMass')],'layers':[{'id':i.to_string(),'name':l.header.name,'parent':l.header.parent.to_string(),'objects':[mv.get_object_name(o) for o in l.obj_ids],'keys':list(l.key_frame_indices())} for i,l in lv.layers_map().items()],'backup':plan['backup']}
        (root/'applied.json').write_text(json.dumps(result,indent=2))
    except Exception:(root/'apply-error.txt').write_text(traceback.format_exc())
