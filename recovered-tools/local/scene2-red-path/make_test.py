import json
from pathlib import Path
p=Path(__file__).resolve().parent;b=json.loads((p/'backup.json').read_text())['structuredContent']['result']
code=(p/'convert.py').read_text()+"\nresult=setup_path()\nbpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-red-path/verified.blend',check_existing=False,compress=True)\n"
(p/'test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':b['liveBackup'],'code':code}}))
