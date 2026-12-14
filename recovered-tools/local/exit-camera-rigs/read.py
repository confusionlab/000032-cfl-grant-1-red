import bpy

def curves(ad):
 if not ad:return None
 a=ad.action
 return {'action':a.name if a else None,'slot':ad.action_slot.identifier if ad.action_slot else None,'range':list(a.frame_range) if a else None,'paths':sorted(set(f.data_path for l in a.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves)) if a else [],'nla':[(t.name,[(st.name,st.action.name if st.action else None,st.frame_start,st.frame_end) for st in t.strips]) for t in ad.nla_tracks],'drivers':[(f.data_path,f.driver.expression,[(v.name,[(getattr(t.id,'name',None),t.data_path,getattr(t,'bone_target',None)) for t in v.targets]) for v in f.driver.variables]) for f in ad.drivers]}
def obj(o):
 return {'name':o.name,'type':o.type,'parent':o.parent.name if o.parent else None,'parentType':o.parent_type,'parentBone':o.parent_bone,'children':[c.name for c in o.children],'collections':[c.name for c in o.users_collection],'scenes':[s.name for s in bpy.data.scenes if o.name in s.objects],'basis':[list(r) for r in o.matrix_basis],'parentInverse':[list(r) for r in o.matrix_parent_inverse],'constraints':[{'name':c.name,'type':c.type,'target':getattr(c,'target',None).name if getattr(c,'target',None) else None,'subtarget':getattr(c,'subtarget',None)} for c in o.constraints],'animation':curves(o.animation_data),'dataAnimation':curves(o.data.animation_data) if o.data else None,'data':o.data.name if o.data else None}
scenes=[];objects=set()
for sid in ['SH030','SH040']:
 s=next(s for s in bpy.data.scenes if s.get('sb_shot_id')==sid)
 cams={o for o in s.objects if o.type=='CAMERA'}|{m.camera for m in s.timeline_markers if m.camera}|({s.camera} if s.camera else set())
 chain=set(cams)
 for o in list(cams):
  p=o.parent
  while p:chain.add(p);p=p.parent
 objects|=chain
 scenes.append({'name':s.name,'id':sid,'frame':s.frame_current,'range':[s.frame_start,s.frame_end],'fps':s.render.fps/s.render.fps_base,'camera':s.camera.name if s.camera else None,'cameraObjects':[o.name for o in cams],'markers':[{'name':m.name,'frame':m.frame,'camera':m.camera.name if m.camera else None} for m in s.timeline_markers],'collections':[(c.name,[o.name for o in c.all_objects]) for c in s.collection.children],'render':{'resolution':[s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage],'pixelAspect':[s.render.pixel_aspect_x,s.render.pixel_aspect_y]}})
result={'file':bpy.data.filepath,'activeScene':bpy.context.scene.name,'scenes':scenes,'objects':[obj(o) for o in sorted(objects,key=lambda o:o.name)]}
