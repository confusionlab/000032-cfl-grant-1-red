import csc,json,shutil,traceback
import numpy as np
from pathlib import Path

def run(_):
    from . import cascadeur_scene as bridge
    from .cascadeur_organization_verify import capture
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        audit=json.loads((root/'audit.json').read_text())['scenes'][0]
        manager=csc.app.get_application().get_scene_manager()
        assert manager.current_scene().get_path_name()==audit['file']
        working=root/'In-memory layout verification.casc'
        shutil.copy2(audit['local_snapshot'],working)
        target=bridge._target(working);domain=target.domain_scene()
        ids,a,names=capture(target)
        target.save(str(root/'in-memory-before.casc'))
        result=bridge._organize_tracks(domain,audit['metadata'])
        other,b,_=capture(target)
        assert ids==other
        delta=np.abs(a-b)
        report={'frames':len(a),'transforms':len(ids),'max_position_error_cm':float(delta[:,:,:3].max()),'max_rotation_matrix_error':float(delta[:,:,3:].max()),'layout':result}
        report['passed']=report['max_position_error_cm']<.01 and report['max_rotation_matrix_error']<.0001
        report['worst']=names[int(np.unravel_index(np.argmax(delta),delta.shape)[1])]
        target.save(str(root/'in-memory-after.casc'))
        (root/'in-memory-verification.json').write_text(json.dumps(report,indent=2))
        bridge._target(audit['file'])
    except Exception:(root/'in-memory-error.txt').write_text(traceback.format_exc())
