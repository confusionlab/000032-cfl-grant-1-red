import bpy,json,hashlib
from mathutils import Matrix

def find_scene(sid):return next(s for s in bpy.data.scenes if s.get('sb_shot_id')==sid)
def fixed_inputs(m):return {k:v.value for k,v in crowd_inputs(m).items()}

def copy_scene_without_crowd(source):
 scene=source.copy();scene.name='Dance';scene['sb_shot_id']='SH040';scene['sb_shot_order']=4
 mapping={};collections={}
 def clone_collection(original,parent):
  # Crowd is an asset instance: omit it entirely, so Refresh cannot restore it.
  asset=original.get('sb_asset')
  if original.get('sb_crowd_layout') or (isinstance(asset,bpy.types.Collection) and asset.get('sb_asset_id') in {'crowd','crowd-character','crowd.people'}):return
  new=original.copy();new.name=original.name.replace('SH030_Ending','Dance').replace('Exit','Dance')
  for c in list(new.children):new.children.unlink(c)
  for o in list(new.objects):new.objects.unlink(o)
  parent.children.link(new);collections[original]=new
  for obj in original.objects:
   if obj.get('sb_source_id','').startswith('crowd.'):continue
   if obj not in mapping:
    out=obj.copy();out.name=obj.name.replace('SH030_Ending','Dance').replace('Exit','Dance')
    if obj.type in {'CAMERA','LIGHT'}:out.data=obj.data.copy();out.data.name='Dance.'+obj.type.title()
    if out.animation_data:
     slot=out.animation_data.action_slot_handle
     if out.animation_data.action:out.animation_data.action=out.animation_data.action.copy();out.animation_data.action.name='Dance · '+obj.type.title()+' · '+obj.name.split('.')[-1];out.animation_data.action_slot_handle=slot
     for track in out.animation_data.nla_tracks:
      for strip in track.strips:
       if strip.action:strip.action=strip.action.copy()
    mapping[obj]=out
   new.objects.link(mapping[obj])
  for child in original.children:clone_collection(child,new)
 for original in list(scene.collection.children):scene.collection.children.unlink(original);clone_collection(original,scene.collection)
 for original,out in mapping.items():
  out.parent=mapping.get(original.parent,original.parent)
  for mod in out.modifiers:
   if mod.type=='ARMATURE':mod.object=mapping.get(mod.object,mod.object)
  for c in out.constraints:
   if hasattr(c,'target'):c.target=mapping.get(c.target,c.target)
  if out.type=='ARMATURE':
   for b in out.pose.bones:
    for c in b.constraints:
     if hasattr(c,'target'):c.target=mapping.get(c.target,c.target)
 for original,new in collections.items():
  if original.get('sb_handle'):new['sb_handle']=mapping[original['sb_handle']]
 scene.camera=mapping[source.camera]
 if source.world:scene.world=source.world.copy();scene.world.name='Dance.World'
 if getattr(scene,'compositing_node_group',None):
  scene.compositing_node_group=scene.compositing_node_group.copy();scene.compositing_node_group.name='Dance.Compositor'
 compositor=getattr(scene,'node_tree',None) or getattr(scene,'compositing_node_group',None)
 if compositor:
  for n in compositor.nodes:
   if n.bl_idname=='CompositorNodeRLayers' and n.scene==source:n.scene=scene
 scene['sb_description']='Dance: independent Red and Black rigs, shared original character assets, no crowd.'
 return scene

def setup_layout():
 running=find_scene('SH020');exit_scene=find_scene('SH030');master=bpy.data.scenes['00_EDIT']
 assert not any(s.get('sb_shot_id')=='SH040' or s.name=='Dance' for s in bpy.data.scenes),'Dance already exists; inspect first.'
 assert not bpy.data.objects.get('Running.Crowd.CameraPopulation')
 crowd=next(o for o in running.objects if o.get('sb_source_id')=='crowd.scatter')
 exit_crowd=next(o for o in exit_scene.objects if o.get('sb_source_id')=='crowd.scatter')
 old_mod=next(m for m in crowd.modifiers if m.type=='NODES');settings=fixed_inputs(old_mod)
 old_exit_crowd=exit_crowd
 fixed_collection=bpy.data.collections.new('Exit · Authored Crowd');fixed_collection['sb_crowd_layout']=True;exit_scene.collection.children.link(fixed_collection)
 exit_crowd=old_exit_crowd.copy();exit_crowd.name='Exit.Crowd.AuthoredLayout';fixed_collection.objects.link(exit_crowd)
 exit_mod=next(m for m in exit_crowd.modifiers if m.type=='NODES')
 old_exit_crowd.hide_render=True;old_exit_crowd.hide_viewport=True
 # Exit inherits the complete current artist layout, with its own editable group.
 exit_mod.node_group=old_mod.node_group.copy();exit_mod.node_group.name='Exit · Authored Crowd Layout'
 for name,value in settings.items():crowd_inputs(exit_mod)[name].value=value
 exit_crowd.parent.matrix_basis=crowd.parent.matrix_basis.copy();exit_crowd.parent.matrix_parent_inverse=crowd.parent.matrix_parent_inverse.copy()
 exit_crowd.matrix_basis=crowd.matrix_basis.copy();exit_crowd.matrix_parent_inverse=crowd.matrix_parent_inverse.copy();exit_crowd['sb_local_transform']=True
 # A shot modifier survives the routine shared-asset refresh unchanged.
 exit_mod.name='Shot.Exit Crowd';exit_crowd['purpose']='Exit authored crowd: edit Area Width / Area Depth / Population / Seed in Shot.Exit Crowd, or edit this local Geometry Nodes group.'
 exit_scene['sb_crowd_mode']='authored';running['sb_crowd_mode']='camera';running.name='Running';exit_scene.name='Exit'
 running['sb_shot_order']=2;exit_scene['sb_shot_order']=3
 running['sb_description']='Running: editable Red route, single camera with shake Empty, camera-populated crowd on the floor.'
 exit_scene['sb_description']='Exit: Red and Black with the copied artist-defined fixed Geometry Nodes crowd layout.'
  # Preserve the old crowd in its existing instance, hidden in Running.
 crowd.hide_render=True;crowd.hide_viewport=True;crowd['purpose']='Preserved authored crowd layout, now used visibly in Exit. Hidden here because Running uses camera population.'
 new_crowd,new_mod=camera_crowd(running,crowd)
 # Give every populated floor point a matching shot-local ground surface.
 ground=next(o for o in running.objects if o.get('sb_source_id')=='ground.mesh')
 ground['sb_local_transform']=True;ground.scale.x=max(ground.scale.x,30.);ground.scale.y=max(ground.scale.y,30.)
 exit_ground=next(o for o in exit_scene.objects if o.get('sb_source_id')=='ground.mesh');exit_ground['sb_local_transform']=True
 exit_ground.scale.x=max(exit_ground.scale.x,3.);exit_ground.scale.y=max(exit_ground.scale.y,5.)
 # Dance starts from the Exit staging, but omits the crowd instance collection.
 dance=copy_scene_without_crowd(exit_scene);dance['sb_crowd_mode']='none'
 for scene in [exit_scene,dance]:
  for role in ['red','black']:
   body=next(o for o in scene.objects if o.get('sb_source_id')==role+'.mesh');body.hide_render=False;body.hide_viewport=False
   rig=next(o for o in scene.objects if o.get('sb_source_id')==role+'.armature');rig.hide_render=False;rig.hide_viewport=False
 # Keep the existing cut/music timing, and continue the shot row with Exit/Dance.
 editor=master.sequence_editor_create();shot_strips=[st for st in editor.strips if st.type=='SCENE']
 for st in shot_strips:
  if st.scene==running:st.name='Running'
  elif st.scene==exit_scene:st.name='Exit'
 last=max((int(st.frame_final_end) for st in shot_strips),default=1)
 channel=next((st.channel for st in shot_strips if st.scene==running),3)
 added=[]
 for scene,color in [(exit_scene,'COLOR_05'),(dance,'COLOR_06')]:
  if any(st.scene==scene for st in shot_strips):continue
  st=editor.strips.new_scene(scene.name,scene,channel,last);st.scene_input='CAMERA';st.color_tag=color
  added.append({'name':st.name,'channel':st.channel,'start':int(st.frame_final_start),'end':int(st.frame_final_end)})
  last=int(st.frame_final_end)
 master.frame_end=max(master.frame_end,last-1)
 note=bpy.data.texts.get('SCENES · Running Exit Dance') or bpy.data.texts.new('SCENES · Running Exit Dance');note.clear()
 note.write('SCENE 2: Running\nThe shot camera automatically populates the visible floor with the original person variants. Select Running.Crowd.CameraPopulation > Shot.Camera Crowd: Density, View Distance, Cell Spacing, Distance Falloff, Seed and appearance. The people stay anchored to stable world floor cells; camera angles reveal other cells. Population includes a margin around the frame.\nThe original authored scatter remains hidden in Running for recovery. Red run path and single camera/shake setup remain intact.\n\nSCENE 3: Exit\nRed and Black. Uses Running\'s authored crowd positions and settings at the time of setup. Select Exit.Crowd.AuthoredLayout > Shot.Exit Crowd to edit the fixed layout. Its own Geometry Nodes group is Exit · Authored Crowd Layout.\n\nSCENE 4: Dance\nIndependent Red and Black rigs/camera, shared original meshes/materials, no crowd collection. No new dance performance was invented.\nExit and Dance follow Running in the master edit. Existing trims and music remain in place.\n')
 return {'scenes':[(s.name,s.get('sb_shot_id'),s.get('sb_crowd_mode')) for s in [running,exit_scene,dance]],'cameraCrowd':new_crowd.name,'fixedCrowd':exit_crowd.name,'fixedCrowdSettings':{k:v if isinstance(v,(str,int,float,bool)) else repr(v) for k,v in settings.items()},'danceObjects':len(dance.objects),'addedStrips':added,'originalCrowdHidden':crowd.hide_render and crowd.hide_viewport}
