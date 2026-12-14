import bpy,json
from pathlib import Path
r=Path(__file__).parent
root=Path.home()/'Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender'
paths=[root/'Simple Blender.blend',r/'quit-preserved-20261021-090429.blend',root/'Simple Blender.blend1',*sorted((root/'Backups').glob('*.blend')),r.parent/'single-camera/prototype.blend',r.parent/'geometry-camera-shake/live-after.blend']
result=[]
for p in paths:
 bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
 row={'file':str(p),'cameras':[],'all_lens_curves':[]}
 for act in bpy.data.actions:
  for layer in act.layers:
   for strip in layer.strips:
    for slot in act.slots:
     cb=strip.channelbag(slot)
     if cb:
      for fc in cb.fcurves:
       if 'lens' in fc.data_path.lower():row['all_lens_curves'].append({'action':act.name,'slot':slot.identifier,'path':fc.data_path,'keys':[[k.co.x,k.co.y,k.interpolation] for k in fc.keyframe_points]})
 for obj in bpy.data.objects:
  if obj.type!='CAMERA':continue
  cam={'name':obj.name,'lens':obj.data.lens,'animations':[]}
  for target in [obj,obj.data]:
   ad=target.animation_data
   if not ad or not ad.action:continue
   act=ad.action
   for layer in act.layers:
    for strip in layer.strips:
     cb=strip.channelbag(ad.action_slot) if ad.action_slot else None
     if not cb:continue
     for fc in cb.fcurves:
      cam['animations'].append({'target':target.name,'action':act.name,'path':fc.data_path,'index':fc.array_index,'keys':[[round(k.co.x,4),round(k.co.y,6),k.interpolation] for k in fc.keyframe_points]})
  row['cameras'].append(cam)
 result.append(row)
(r/'camera-all-actions.json').write_text(json.dumps(result,indent=2))
for row in result:
 print('FILE',row['file'])
 for cam in row['cameras']:
  lens=[a for a in cam['animations'] if a['path']=='lens']
  const=sum(sum(k[2]=='CONSTANT' for k in a['keys']) for a in cam['animations'])
  print(cam['name'],'current lens',cam['lens'],'constant keys',const,'lens curves',lens)
