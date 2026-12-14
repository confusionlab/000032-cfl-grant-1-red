import csc,json,traceback
import numpy as np
from pathlib import Path
def run(scene):
    from . import cascadeur_scene as bridge
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/keyframe-audit')
    request=json.loads((root/'request.json').read_text())
    original=bridge._compact_keys
    def tested(domain,request):
        loader=bridge._loader(csc.app.get_application().current_scene())
        settings=csc.fbx.FbxSettings();settings.bake_animation=True;settings.apply_euler_filter=False;loader.set_settings(settings)
        loader.export_all_objects(str(root/'before.fbx'))
        (root/'modes.json').write_text(json.dumps([{'name':l.header.name,'modes':[(f,str(l.actual_key(f).common.ik_fk),str(l.actual_section(f).interval.common.ik_fk),str(l.actual_key(f).common.fixation),str(l.actual_section(f).interval.common.fixation)) for f in l.key_frame_indices()]} for l in domain.layers_viewer().layers_map().values()],indent=2))
        def fingerprint():
            dv=domain.data_viewer();mv=domain.model_viewer();values={}
            for obj in mv.get_objects():
                for data_id in dv.get_all_data_id(obj):
                    data=dv.get_data(data_id)
                    if data.mode != csc.model.DataMode.Animation: continue
                    for frame in range(dv.get_animation_size()):
                        value=dv.get_data_value(data_id,frame)
                        if isinstance(value,csc.math.Rotation): value=value.to_rotation_matrix()
                        try: value=np.asarray(value,dtype=float).copy()
                        except (TypeError,ValueError): continue
                        values[(data_id,frame)]=(mv.get_object_name(obj),data.name,value)
            return values
        a=fingerprint()
        result=original(domain,request)
        b=fingerprint()
        errors=sorted([(float(np.max(np.abs(a[k][2]-b[k][2]))),a[k][0],a[k][1],k[1]) for k in a],reverse=True)
        (root/'native-data-diff.json').write_text(json.dumps(errors[:20],indent=2))
        loader.export_all_objects(str(root/'after.fbx'))
        return result
    bridge._compact_keys=tested
    try:
        result=bridge.export_scene(request,lambda message:None)
        domain=csc.app.get_application().current_scene().domain_scene();mv=domain.model_viewer()
        result['layers']=[{'name':l.header.name,'keys':list(l.key_frame_indices()),'objects':[mv.get_object_name(o) for o in l.obj_ids][:4]} for l in domain.layers_viewer().layers_map().values()]
        (root/'cascadeur-test.json').write_text(json.dumps(result,indent=2))
    except Exception:
        (root/'cascadeur-test-error.txt').write_text(traceback.format_exc())
    finally:
        bridge._compact_keys=original
