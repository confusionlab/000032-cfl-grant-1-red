import json
from pathlib import Path
root=Path(__file__).resolve().parent
backup=json.loads((root/'backup.json').read_text())['structuredContent']['result']
code=(root/'convert.py').read_text()+"\nresult=convert()\nbpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-empty-camera/verified.blend',check_existing=False,compress=True)\n"
(root/'test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':backup['liveBackup'],'code':code}}))
