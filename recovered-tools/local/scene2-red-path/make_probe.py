from pathlib import Path
import json
p=Path(__file__).resolve().parent;b=json.loads((p/'backup.json').read_text())['structuredContent']['result']
code='''import bpy
from mathutils import Matrix
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
r=next(o for o in s.objects if o.get('sb_source_id')=='red.armature');root=r.parent
c=bpy.data.curves.new('_TestPath','CURVE');c.dimensions='3D';c.use_path=True;c.twist_mode='Z_UP';c.path_duration=749
spline=c.splines.new('BEZIER');spline.bezier_points.add(2)
for p,xyz in zip(spline.bezier_points,[(0,0,0),(0,-100,0),(0,-200,0)]):
 p.co=xyz;p.handle_left_type='AUTO';p.handle_right_type='AUTO'
o=bpy.data.objects.new('_TestPath',c);s.collection.objects.link(o);o.parent=root.parent
co=root.constraints.new('FOLLOW_PATH');co.target=o;co.use_fixed_location=True;co.use_curve_follow=True;co.forward_axis='TRACK_NEGATIVE_Y';co.up_axis='UP_Z';co.use_curve_radius=False
samples=[]
for v in [0.,.25,.5,1.]:
 co.offset_factor=v;root.update_tag();s.frame_set(s.frame_current);bpy.context.view_layer.update()
 samples.append({'factor':v,'rootWorld':[list(x) for x in root.matrix_world],'rigWorld':[list(x) for x in r.matrix_world],'pathWorld':[list(x) for x in o.matrix_world]})
result={'samples':samples,'actionRange':list(r.animation_data.action.frame_range),'actionSlots':[(x.identifier,x.handle) for x in r.animation_data.action.slots]}
'''
(p/'probe-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':b['liveBackup'],'code':code}}))
