import json,textwrap
from pathlib import Path
p=Path(__file__).resolve().parent;backup=json.loads((p/'backup.json').read_text())['structuredContent']['result']
body='''report=add_exit_crowd_to_dance()
a=bpy.data.objects[report['source']];b=bpy.data.objects[report['crowd']]
sa=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH030');sb=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH040')
frames=sorted(set([sa.frame_start,sa.frame_current,sb.frame_current,sb.frame_end]))
checks=[]
for f in frames:
 sa.frame_set(f);sb.frame_set(f)
 pa,aa=sample_crowd(sa,a);pb,ab=sample_crowd(sb,b)
 assert len(pa)==len(pb) and len(pb)>0
 error=max(abs(x-y) for p,q in zip(pa,pb) for x,y in zip(p,q))
 assert error<1e-5 and aa==ab,('Crowd differs',f,error)
 checks.append({'frame':f,'people':len(pb),'worldPositionError':error})
if a.animation_data and a.animation_data.action:assert a.animation_data.action!=b.animation_data.action
result=dict(report,frames=checks,variantsScaleFacingMatch=True)
'''
code=(p/'copy.py').read_text()+'\nimport traceback\ntry:\n'+textwrap.indent(body,' ')+'except Exception:\n result={"error":traceback.format_exc()}\n'
(p/'test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':backup['liveBackup'],'code':code}}))
