import csc,json,traceback
import numpy as np
from pathlib import Path

def capture(target):
    scene=target.domain_scene();bv=scene.behaviour_viewer();dv=scene.data_viewer();mv=scene.model_viewer()
    objects=set()
    for kind in ('Joint','CenterOfMass','Camera'):
        objects.update(bv.get_behaviour_owner(b) for b in bv.get_behaviours(kind))
    objects=sorted(objects,key=lambda obj:obj.to_string())
    ids=[(dv.get_data_id(obj,'Position'),dv.get_data_id(obj,'Rotation')) for obj in objects]
    assert all(not a.is_null() and not b.is_null() for a,b in ids)
    frames=dv.get_animation_size();values=np.empty((frames,len(ids),12),dtype=np.float32)
    for index,(position,rotation) in enumerate(ids):
        for frame in range(frames):
            values[frame,index,:3]=np.asarray(dv.get_data_value(position,frame)).reshape(-1)
            values[frame,index,3:]=dv.get_data_value(rotation,frame).to_rotation_matrix().reshape(-1)
    return objects,values,[mv.get_object_name(obj) for obj in objects]

def run(_):
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        audit=json.loads((root/'audit.json').read_text())['scenes'][0]
        manager=csc.app.get_application().get_scene_manager()
        assert manager.current_scene().get_path_name()==audit['file']
        source=next(t for t in manager.scenes() if t.get_path_name()==audit['file'])
        repaired=next(t for t in manager.scenes() if t.get_path_name()==str(root/'Repaired animation preview.casc'))
        ids,a,names=capture(source);other,b,_=capture(repaired)
        assert ids==other and a.shape==b.shape
        delta=np.abs(a-b)
        report={'frames':len(a),'transforms':len(ids),'max_position_error_cm':float(delta[:,:,:3].max()),'max_rotation_matrix_error':float(delta[:,:,3:].max()),'centers':[]}
        bv=source.domain_scene().behaviour_viewer()
        for com in bv.get_behaviours('CenterOfMass'):
            obj=bv.get_behaviour_owner(com);i=ids.index(obj)
            report['centers'].append({'id':obj.to_string(),'max_position_error_cm':float(delta[:,i,:3].max()),'max_rotation_matrix_error':float(delta[:,i,3:].max())})
        report['passed']=report['max_position_error_cm']<.01 and report['max_rotation_matrix_error']<.0001
        (root/'native-pose-comparison.json').write_text(json.dumps(report,indent=2))
        manager.remove_application_scene(repaired)
    except Exception:(root/'native-pose-error.txt').write_text(traceback.format_exc())
