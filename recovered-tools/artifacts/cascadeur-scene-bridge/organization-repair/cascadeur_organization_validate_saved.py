import csc,json,traceback
import numpy as np
from pathlib import Path

def run(_):
    from .cascadeur_organization_verify import capture
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        plan=json.loads((root/'layout-plan.json').read_text())
        app=csc.app.get_application();manager=app.get_scene_manager();original=manager.current_scene()
        assert original.get_path_name()==plan['original']
        target=manager.create_application_scene();manager.set_current_scene(target)
        csc.app.ProjectLoader.load_from(plan['source'],target.domain_scene())
        ids,a,names=capture(target)
        csc.app.ProjectLoader.load_from(str(root/'Organized artist animation.casc'),target.domain_scene())
        other,b,_=capture(target);assert ids==other and a.shape==b.shape
        delta=np.abs(a-b)
        lv=target.domain_scene().layers_viewer();bv=target.domain_scene().behaviour_viewer();mv=target.domain_scene().model_viewer()
        report={'frames':len(a),'transforms':len(ids),'max_position_error_cm':float(delta[:,:,:3].max()),'max_rotation_matrix_error':float(delta[:,:,3:].max()),'folders':[f.header.name for f in lv.folders_map().values()],'centers':[mv.get_object_name(bv.get_behaviour_owner(c)) for c in bv.get_behaviours('CenterOfMass')]}
        report['passed']=report['max_position_error_cm']<.0001 and report['max_rotation_matrix_error']<.0001
        report['settings_api']=[name for name in dir(app.get_setting_manager()) if any(word in name.lower() for word in ('memory','value','set_'))]
        (root/'saved-file-load-verification.json').write_text(json.dumps(report,indent=2))
        target.save(str(root/'Validated organized model.casc'))
        manager.set_current_scene(original)
        app.get_data_source_manager().close_scene(target)
    except Exception:(root/'saved-file-load-error.txt').write_text(traceback.format_exc())
