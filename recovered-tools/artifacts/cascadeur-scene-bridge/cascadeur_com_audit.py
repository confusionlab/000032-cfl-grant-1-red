import csc,json,traceback
from pathlib import Path
def run(_):
    out=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/com-audit.json')
    try:
        app=csc.app.get_application();manager=app.get_scene_manager();current=manager.current_scene()
        report={'current':current.get_path_name(),'scenes':[]}
        for target in manager.scenes():
            domain=target.domain_scene();bv=domain.behaviour_viewer();mv=domain.model_viewer()
            names=[mv.get_object_name(bv.get_behaviour_owner(b)) for b in bv.get_behaviours('CenterOfMass')]
            report['scenes'].append({'file':target.get_path_name(),'com':names,'rigs':len(bv.get_behaviours('RigInfo'))})
        out.write_text(json.dumps(report,indent=2))
    except Exception:out.write_text(json.dumps({'error':traceback.format_exc()}))
