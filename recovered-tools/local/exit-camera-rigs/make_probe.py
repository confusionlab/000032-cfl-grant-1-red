from pathlib import Path
import json
p=Path(__file__).resolve().parent;backup=json.loads((p/'backup.json').read_text())['structuredContent']['result']
code='''import bpy
result={'rigs':[],'samples':[]}
for sid in ['SH030','SH040']:
 s=next(s for s in bpy.data.scenes if s.get('sb_shot_id')==sid);bpy.context.window.scene=s
 rigs={role:next(o for o in s.objects if o.get('sb_source_id')==role+'.armature') for role in ['red','black']}
 for role,o in rigs.items():
  ad=o.animation_data;a=ad.action if ad else None
  result['rigs'].append({'scene':s.name,'role':role,'name':o.name,'location':list(o.location),'rotation':list(o.rotation_euler),'action':a.name if a else None,'objectPaths':sorted(set(f.data_path for l in a.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves if not f.data_path.startswith('pose.'))) if a else []})
 for f in [1,37,128,146,147,200,254,255,296]:
  s.frame_set(f);bpy.context.view_layer.update()
  result['samples'].append({'scene':s.name,'frame':f,'camera':s.camera.name if s.camera else None,'rigs':{role:{'matrix':[list(row) for row in o.matrix_world],'hipsWorld':list(o.matrix_world@o.pose.bones['mixamorig:Hips'].head)} for role,o in rigs.items()}})
'''
(p/'probe-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':backup['liveBackup'],'code':code}}))
