import json,textwrap
from pathlib import Path
p=Path(__file__).resolve().parent;backup=json.loads((p/'backup.json').read_text())['structuredContent']['result']
body="result=test_port()\nbpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/exit-camera-rigs/verified.blend',check_existing=False,compress=True)\n"
code=(p/'port.py').read_text()+'\n'+(p/'verify.py').read_text()+'\nimport traceback\ntry:\n'+textwrap.indent(body,' ')+'except Exception:\n result={"error":traceback.format_exc()}\n'
(p/'test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':backup['liveBackup'],'code':code}}))
