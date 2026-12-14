import bpy
s=bpy.data.scenes['SH020_Movement'];r=next(o for o in s.objects if o.get('sb_source_id')=='red.armature');b=next(o for o in s.objects if o.get('sb_source_id')=='red.mesh');hip=r.pose.bones['mixamorig:Hips'];frame=s.frame_current
old=bpy.context.window.scene;bpy.context.window.scene=s

def ob(o):
 return {'name':o.name,'type':o.type,'parent':o.parent.name if o.parent else None,'parentType':o.parent_type,'location':list(o.location),'rotationMode':o.rotation_mode,'world':[list(row) for row in o.matrix_world],'basis':[list(row) for row in o.matrix_basis],'parentInverse':[list(row) for row in o.matrix_parent_inverse],'children':[c.name for c in o.children],'constraints':[(c.name,c.type,getattr(c,'target',None).name if getattr(c,'target',None) else None) for c in o.constraints],'modifiers':[(m.name,m.type) for m in o.modifiers],'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'nla':len(o.animation_data.nla_tracks) if o.animation_data else 0,'drivers':len(o.animation_data.drivers) if o.animation_data else 0}
parents=[];p=r
while p:parents.append(ob(p));p=p.parent
samples=[]
for f in [1,2,3,10,71,100,250,500,750,999,1000]:
 s.frame_set(f);samples.append({'frame':f,'rigWorld':[list(row) for row in r.matrix_world],'hipLocation':list(hip.location),'hipRotation':list(hip.rotation_quaternion),'hipArmature':list(hip.head),'hipWorld':list(r.matrix_world@hip.head),'leftFootWorld':list(r.matrix_world@r.pose.bones['mixamorig:LeftFoot'].head),'rightFootWorld':list(r.matrix_world@r.pose.bones['mixamorig:RightFoot'].head)})
s.frame_set(frame);bpy.context.window.scene=old
result={'file':bpy.data.filepath,'scene':s.name,'frame':frame,'range':[s.frame_start,s.frame_end],'fps':s.render.fps/s.render.fps_base,'rigParents':parents,'body':ob(b),'hips':{'parent':hip.parent.name if hip.parent else None,'rest':[list(row) for row in hip.bone.matrix_local],'constraints':[(c.name,c.type) for c in hip.constraints],'rotationMode':hip.rotation_mode},'actionPaths':sorted(set(f.data_path for l in r.animation_data.action.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves)),'samples':samples,'curves':[ob(o) for o in s.objects if o.type=='CURVE'],'rigOtherScenes':[ss.name for ss in bpy.data.scenes if ss!=s and r.name in ss.objects]}
