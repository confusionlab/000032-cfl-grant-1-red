import bpy,json
from mathutils import Matrix

def scene_by_id(sid):return next(s for s in bpy.data.scenes if s.get('sb_shot_id')==sid)
def role_rig(scene,role):return next(o for o in scene.objects if o.get('sb_source_id')==role+'.armature')
def action_fcurves(a):return [f for l in a.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves]
def authored_world(obj):
 assert obj.parent_type=='OBJECT' and not obj.constraints,('Inspect constrained camera anchor',obj.name)
 return (authored_world(obj.parent)@obj.matrix_parent_inverse@obj.matrix_basis) if obj.parent else obj.matrix_basis.copy()

def port_cameras():
 source=scene_by_id('SH040');dest=scene_by_id('SH030')
 assert not bpy.data.objects.get('SH030_Exit.Camera.Black'),'Exit camera rig already exists; inspect before duplicating.'
 cuts=sorted([m for m in source.timeline_markers if m.camera],key=lambda m:m.frame)
 cameras={m.camera for m in cuts}|{o for o in source.objects if o.type=='CAMERA'}
 assert len(cameras)==2 and cuts,'Expected Dance two-camera cut setup'
 red_rig=role_rig(source,'red');black_rig=role_rig(source,'black');exit_red=role_rig(dest,'red');exit_black=role_rig(dest,'black')
 red_camera=next(c for c in cameras if c.parent==red_rig)
 black_camera=next(c for c in cameras if c!=red_camera);orbit=black_camera.parent
 assert orbit and orbit.type=='EMPTY' and orbit.parent is None
 assert not any(o.constraints for o in [red_camera,black_camera,orbit]),'Inspect camera constraints before retargeting'
 assert source.render.fps/source.render.fps_base==dest.render.fps/dest.render.fps_base,'Different frame rates require explicit timing conversion'
 collection=bpy.data.collections.new('SH030_Exit · Dance Camera Rigs');dest.collection.children.link(collection)
 mapping={};action_mapping={}
 def copy_animation(original,new):
  ad=original.animation_data
  if not ad:return
  out=new.animation_data
  if ad.action:
   if ad.action not in action_mapping:action_mapping[ad.action]=ad.action.copy()
   out.action=action_mapping[ad.action];out.action_slot_handle=ad.action_slot_handle
  for original_track,new_track in zip(ad.nla_tracks,out.nla_tracks):
   for old_strip,new_strip in zip(original_track.strips,new_track.strips):
    if old_strip.action:
     if old_strip.action not in action_mapping:action_mapping[old_strip.action]=old_strip.action.copy()
     new_strip.action=action_mapping[old_strip.action]
 for original,name in [(orbit,'SH030_Exit.Camera.Black.Orbit'),(black_camera,'SH030_Exit.Camera.Black'),(red_camera,'SH030_Exit.Camera.Red')]:
  new=original.copy();new.name=name
  if original.type=='CAMERA':new.data=original.data.copy();new.data.name=name+'.Lens';copy_animation(original.data,new.data)
  copy_animation(original,new);collection.objects.link(new);mapping[original]=new
 for old,new in action_mapping.items():new.name='SH030_Exit · '+old.name
 mapping[orbit].parent=exit_black
 mapping[orbit].matrix_parent_inverse=authored_world(black_rig).inverted()
 mapping[black_camera].parent=mapping[orbit]
 mapping[black_camera].matrix_parent_inverse=black_camera.matrix_parent_inverse.copy()
 mapping[red_camera].parent=exit_red
 mapping[red_camera].matrix_parent_inverse=red_camera.matrix_parent_inverse.copy()
 # The copied Red camera keeps its authored inverse and all local keys.
 for original,new in mapping.items():
  if new.animation_data:
   for fc in new.animation_data.drivers:
    for variable in fc.driver.variables:
     for target in variable.targets:
      if isinstance(target.id,bpy.types.Object):target.id=mapping.get(target.id,exit_red if target.id==red_rig else exit_black if target.id==black_rig else target.id)
 old_camera=dest.camera
 recovery=bpy.data.collections.new('SH030_Exit · Previous Camera (Recovery)');recovery.hide_viewport=True;recovery.hide_render=True;dest.collection.children.link(recovery)
 if old_camera:
  recovery.objects.link(old_camera)
  # Unlink only from Exit-owned collections; preserve the original object/data.
  exit_collections=set()
  def collect(c):
   exit_collections.add(c)
   for child in c.children:collect(child)
  collect(dest.collection)
  for c in list(old_camera.users_collection):
   if c!=recovery and c in exit_collections:c.objects.unlink(old_camera)
 old_cuts=[{'name':m.name,'frame':m.frame,'camera':m.camera.name} for m in dest.timeline_markers if m.camera]
 for marker in list(dest.timeline_markers):
  if marker.camera:dest.timeline_markers.remove(marker)
 for source_marker in cuts:
  marker=dest.timeline_markers.new(source_marker.name,frame=source_marker.frame);marker.camera=mapping[source_marker.camera]
 active=next((m for m in reversed(cuts) if m.frame<=dest.frame_current),cuts[0]);dest.camera=mapping[active.camera]
 strip_overrides=[]
 for scene in bpy.data.scenes:
  if not scene.sequence_editor:continue
  for strip in scene.sequence_editor.strips:
   if strip.type=='SCENE' and strip.scene==dest and getattr(strip,'scene_camera',None):
    strip_overrides.append({'strip':strip.name,'oldCamera':strip.scene_camera.name});strip.scene_camera=None
 mapping[orbit]['purpose']='Dance Black orbit animation, independently copied and attached to Exit Black. Animate this Empty to adjust the orbit.'
 mapping[red_camera]['purpose']='Dance Red camera animation and lens keys, independently copied and attached to Exit Red.'
 note=bpy.data.texts.get('SH030_Exit · Camera cuts') or bpy.data.texts.new('SH030_Exit · Camera cuts');note.clear()
 note.write('Exit uses independent copies of Dance Black camera, its animated orbit Empty, and Red camera (including lens keys).\nBlack orbit is attached to Exit Black, and Red camera is attached to Exit Red. Original local framing/animation is retained relative to each corresponding rig.\nNative camera-bound timeline markers preserve Dance cut frames: '+', '.join(str(m.frame)+' '+mapping[m.camera].name for m in cuts)+'.\nOriginal Exit camera is retained in the hidden Previous Camera (Recovery) collection. Exit characters, crowd, frame range, frame rate and existing edit timings are unchanged.\n')
 bpy.context.view_layer.update()
 return {'sourceScene':source.name,'destinationScene':dest.name,'blackCamera':mapping[black_camera].name,'blackOrbit':mapping[orbit].name,'redCamera':mapping[red_camera].name,'sourceBlackCamera':black_camera.name,'sourceRedCamera':red_camera.name,'sourceOrbit':orbit.name,'cuts':[{'frame':m.frame,'name':m.name,'camera':mapping[m.camera].name} for m in cuts],'originalCamera':old_camera.name if old_camera else None,'recoveryCollection':recovery.name,'copiedActions':[a.name for a in action_mapping.values()],'replacedExitCuts':old_cuts,'clearedStripOverrides':strip_overrides}
