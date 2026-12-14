import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()));from verify_red_escape import state
p=Path('local/red-camera-parent');record=json.loads((p/'installed.json').read_text())
before=state(record['liveBackup']);after=state(record['file'])
for kind in ['actions','meshes','bones','poses']:
 for name,value in before[kind].items():assert after[kind][name]==value,(kind,name)
assert before['edit']==after['edit']
c=bpy.data.scenes['SH020_Movement'].camera
assert c.parent.name==record['offset'] and c.parent.parent.parent.name==record['red']
report={'savedCameraParentChain':[c.name,c.parent.name,c.parent.parent.name,c.parent.parent.parent.name],'artistEditsPreserved':True,'areas':[(s.name,[(a.type,a.x,a.height) for a in s.areas]) for s in bpy.data.screens]}
(p/'saved-verification.json').write_text(json.dumps(report,indent=2));print('SAVED_PARENT_VERIFIED',json.dumps(report),flush=True)
