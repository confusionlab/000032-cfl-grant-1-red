import csc,json,time,shutil,traceback
from pathlib import Path

def run(_):
    out=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        app=csc.app.get_application();manager=app.get_scene_manager()
        report={'current':manager.current_scene().get_path_name(),'scenes':[]}
        for target in manager.scenes():
            path=target.get_path_name()
            if not path or 'Simple Blender - Cascadeur' not in path:continue
            original=Path(path);stamp=str(time.time_ns())
            backups=original.parent/'Backups';backups.mkdir(exist_ok=True)
            disk=backups/('Before organization - disk - '+stamp+'.casc')
            snapshot=backups/('Before organization - current edits - '+stamp+'.casc')
            if original.exists():shutil.copy2(original,disk)
            target.save(str(snapshot));target.save(str(original))
            local=out/('Preserved artist animation - '+stamp+'.casc');shutil.copy2(snapshot,local)
            domain=target.domain_scene();bv=domain.behaviour_viewer();mv=domain.model_viewer();dv=domain.data_viewer();lv=domain.layers_viewer()
            guid=lambda x:x.to_string()
            obj=lambda o:{'id':guid(o),'name':mv.get_object_name(o),'layer':guid(lv.layer_id_by_obj_id(o))}
            rigs=[]
            for b in bv.get_behaviours('RigInfo'):
                rigs.append({'owner':obj(bv.get_behaviour_owner(b)), 'joints':[obj(o) for o in bv.get_behaviour_objects_range(b,'related_joints')], 'objects':[obj(o) for o in bv.get_behaviour_objects_range(b,'rig_objects')]})
            layers=[{'id':guid(i),'name':l.header.name,'parent':guid(l.header.parent),'objects':[obj(o) for o in l.obj_ids],'keys':list(l.key_frame_indices())} for i,l in lv.layers_map().items()]
            folders=[{'id':guid(i),'name':lv.folder(i).header.name,'parent':guid(lv.folder(i).header.parent),'children':[guid(c) for c in lv.folder(i).children_ids()]} for i in lv.folders_map()]
            centers=[obj(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('CenterOfMass')]
            metadata=json.loads((original.parent/'scene.json').read_text())
            report['scenes'].append({'file':path,'snapshot':str(snapshot),'local_snapshot':str(local),'frames':dv.get_animation_size(),'frame':domain.get_current_frame(),'metadata':metadata,'rigs':rigs,'centers':centers,'layers':layers,'folders':folders,'root':guid(lv.root_id())})
        (out/'audit.json').write_text(json.dumps(report,indent=2))
    except Exception:(out/'audit-error.txt').write_text(traceback.format_exc())
