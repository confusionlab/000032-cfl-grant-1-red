import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()));from verify_red_escape import state
root=Path('local/scene-fps-10');record=json.loads((root/'installed.json').read_text())
before=state(record['liveBackup']);after=state(record['file'])
for kind in ['actions','meshes','bones','poses']:assert before[kind]==after[kind],kind+' changed'
scenes={s.name:{'fps':s.render.fps,'fpsBase':s.render.fps_base,'frameRange':[s.frame_start,s.frame_end]} for s in bpy.data.scenes}
assert set(scenes)==set(record['scenes'])
for name,s in scenes.items():
 assert s['fps']==10 and s['fpsBase']==1.,name
 assert s['frameRange']==record['scenes'][name]['frameRange'],name+' range changed'
assert [(s[0],s[1],s[2],s[5]) for s in before['edit']]==[(s[0],s[1],s[2],s[5]) for s in after['edit']],'Strip start or source changed'
report={'savedFileVerified':True,'scenes':scenes,'keyframesGeometryAndPosesPreserved':True,'stripStartsAndSourcesPreserved':True,'editBefore':before['edit'],'editAfter':after['edit']}
(root/'verification.json').write_text(json.dumps(report,indent=2));print('ALL_SCENES_FPS_VERIFIED',json.dumps(report),flush=True)
