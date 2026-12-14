import bpy,json
from pathlib import Path
source=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Blender/Human/Run Forward.fbx')
bpy.ops.import_scene.fbx(filepath=str(source),use_anim=True,automatic_bone_orientation=False)
report={'objects':[],'actions':[]}
for obj in bpy.context.scene.objects:
    if obj.type=='ARMATURE':
        report['objects'].append({'name':obj.name,'matrix':[list(r) for r in obj.matrix_world],'bones':[(b.name,b.parent.name if b.parent else None,list(b.head_local),list(b.tail_local)) for b in obj.data.bones], 'action':obj.animation_data.action.name if obj.animation_data and obj.animation_data.action else None})
for a in bpy.data.actions:
    report['actions'].append({'name':a.name,'range':list(a.frame_range),'channels':[(f.data_path,f.array_index,len(f.keyframe_points)) for l in a.layers for s in l.strips for bag in s.channelbags for f in bag.fcurves]})
Path('local/red-escape/source-motion.json').write_text(json.dumps(report,indent=2))
print('MOTION',[(a['name'],a['range'],len(a['channels'])) for a in report['actions']])
for o in report['objects']:print('RIG',o['name'],len(o['bones']),o['matrix'],o['action'])
