import csc,json,time,shutil,traceback
from pathlib import Path

def run(_):
    from . import cascadeur_scene as bridge
    root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/organization-repair')
    try:
        audit=json.loads((root/'audit.json').read_text())['scenes'][0]
        manager=csc.app.get_application().get_scene_manager()
        assert manager.current_scene().get_path_name()==audit['file']
        for old in list(manager.scenes()):
            if old.get_path_name()==str(root/'in-memory-after.casc'):
                manager.remove_application_scene(old)
        target=manager.current_scene();original=Path(audit['file']);stamp=str(time.time_ns())
        snapshot=original.parent/'Backups'/('Before clean layout - current animation - '+stamp+'.casc')
        target.save(str(snapshot));target.save(str(original))
        local=root/('Artist animation preserved - '+stamp+'.casc');shutil.copy2(snapshot,local)
        metadata=json.loads((original.parent/'scene.json').read_text())
        result=bridge._organize_tracks(target.domain_scene(),metadata,dry_run=True)
        result.update(source=str(local),original=str(original),backup=str(snapshot),metadata=metadata)
        (root/'layout-plan.json').write_text(json.dumps(result,indent=2))
    except Exception:(root/'plan-error.txt').write_text(traceback.format_exc())
