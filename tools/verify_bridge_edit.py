"""Verify edit-only updates and failed-push atomicity using the QA project."""
import bpy,sys,time,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'tools'))
import simple_bridge_runtime as runtime
qa=root/'local/simple-bridge/qa';out=root/'public/bridge/qa'
bpy.ops.wm.open_mainfile(filepath=str(qa/'QA Authoring.blend'),load_ui=False,use_scripts=False)
before=json.loads((out/'project.json').read_text())
strips=bpy.data.scenes['00_EDIT'].sequence_editor.strips
first=next(s for s in strips if s.type=='SCENE' and s.scene.get('sb_shot_id')=='SH010')
target=3 if next(c for c in before['edit']['clips'] if c['shot']=='SH010')['sourceStart']!=3 else 4
first.frame_offset_start=target-1
runtime.register()
def run():
 job=runtime.start_push('EDIT')
 while job['process'].poll() is None:time.sleep(.1)
 code=job['process'].returncode;runtime.poll_push();return code,job
code,job=run();assert code==0,(job['path']/'export.log').read_text()
after=json.loads((out/'project.json').read_text())
assert after['revision']!=before['revision']
assert after['shots']==before['shots']
assert next(c for c in after['edit']['clips'] if c['shot']=='SH010')['sourceStart']==target
good_hash=hashlib.sha256((out/'project.json').read_bytes()).hexdigest()
bpy.data.scenes['00_EDIT'].sequence_editor.strips.new_effect(name='QA Unsupported Color',type='COLOR',channel=5,frame_start=1,length=3)
code,failed=run();assert code!=0
assert hashlib.sha256((out/'project.json').read_bytes()).hexdigest()==good_hash
report={'status':'passed','editOnlyReusesAllShots':True,'trimSourceStart':target,'failedPushPreservesManifest':True,'successfulJob':str(job['path']),'failedJob':str(failed['path']),'revision':after['revision']}
(qa/'edit-verification.json').write_text(json.dumps(report,indent=2));print('BRIDGE_EDIT_VERIFIED',json.dumps(report),flush=True)
