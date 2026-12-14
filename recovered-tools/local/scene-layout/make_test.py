from pathlib import Path
import json,textwrap
p=Path(__file__).resolve().parent;b=json.loads((p/'backup.json').read_text())['structuredContent']['result']
head='\n'.join((p/f).read_text() for f in ['camera_crowd.py','layout.py','verify.py'])
body="before=capture_before()\nlayout=setup_layout()\nchecks=verify_layout(before)\nresult={'layout':layout,'verification':checks}\nbpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-layout/verified.blend',check_existing=False,compress=True)\n"
code=head+"\nimport traceback\ntry:\n"+textwrap.indent(body,' ')+"except Exception:\n result={'error':traceback.format_exc()}\n"
(p/'test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':b['liveBackup'],'code':code}}))
