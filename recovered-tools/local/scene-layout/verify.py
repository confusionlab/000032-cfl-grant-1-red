import bpy,math,hashlib,json
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

def action_hash(a):
 return hashlib.sha256(repr([(f.data_path,f.array_index,[(tuple(k.co),k.interpolation) for k in f.keyframe_points]) for l in a.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves]).encode()).hexdigest()
def strip_state(s):
 return [(st.as_pointer(),st.type,st.frame_start,st.frame_final_start,st.frame_final_end,st.channel) for st in s.sequence_editor.strips]

def sample_points(scene,obj,mod):
 setting=crowd_inputs(mod)['Points Only'];old=setting.value;setting.value=True;mod.node_group.update_tag();obj.update_tag();bpy.context.view_layer.update()
 dg=bpy.context.evaluated_depsgraph_get();e=obj.evaluated_get(dg);mesh=e.to_mesh()
 try:
  points=[obj.matrix_world@v.co for v in mesh.vertices]
  attrs={}
  for name in ['cfl_world_cell','cfl_agent_id','cfl_agent_rotation','cfl_agent_scale','cfl_agent_variant']:
   attr=mesh.attributes.get(name)
   if attr:attrs[name]=[tuple(d.vector) if attr.data_type=='FLOAT_VECTOR' else d.value for d in attr.data]
 finally:e.to_mesh_clear();setting.value=old;obj.update_tag();bpy.context.view_layer.update()
 return points,attrs

def verify_layout(before):
 running=bpy.data.scenes['Running'];exit_scene=bpy.data.scenes['Exit'];dance=bpy.data.scenes['Dance'];master=bpy.data.scenes['00_EDIT'];previous=bpy.context.window.scene;frame=running.frame_current
 for scene,sid in [(running,'SH020'),(exit_scene,'SH030'),(dance,'SH040')]:
  assert scene.get('sb_shot_id')==sid
  assert len([o for o in scene.objects if o.type=='CAMERA'])==1
  for role in ['red','black']:
   assert any(o.get('sb_source_id')==role+'.armature' for o in scene.objects)
   assert any(o.get('sb_source_id')==role+'.mesh' and not o.hide_render and not o.hide_viewport for o in scene.objects)
 assert not any('crowd' in o.name.lower() or o.get('sb_source_id','').startswith('crowd.') for o in dance.objects)
 assert not any(o in exit_scene.objects.values() for o in dance.objects)
 for role in ['red','black']:
  a=next(o for o in exit_scene.objects if o.get('sb_source_id')==role+'.armature');b=next(o for o in dance.objects if o.get('sb_source_id')==role+'.armature')
  assert a.animation_data.action!=b.animation_data.action
 for name,h in before['actions'].items():assert action_hash(bpy.data.actions[name])==h,('Original action changed',name)
 for state in before['strips']:assert state in strip_state(master),'Existing edit/music timing changed'
 # Exit must exactly reproduce the user-authored fixed layout.
 bpy.context.window.scene=exit_scene;exit_scene.frame_set(exit_scene.frame_current);bpy.context.view_layer.update()
 fixed=bpy.data.objects['Exit.Crowd.AuthoredLayout'];fm=fixed.modifiers[0];points,attrs=sample_points(exit_scene,fixed,fm)
 oldpoints=before['fixedPoints'];assert len(points)==len(oldpoints)
 fixed_error=max((Vector(a)-Vector(b)).length for a,b in zip(points,oldpoints))
 assert fixed_error<1e-4,('Fixed layout changed',fixed_error)
 assert not any(n.bl_idname=='GeometryNodeInputActiveCamera' for n in fm.node_group.nodes)
 assert not fixed.animation_data or not fixed.animation_data.drivers
 # Evaluate the real running camera across its edited run/camera animation.
 bpy.context.window.scene=running;crowd=bpy.data.objects['Running.Crowd.CameraPopulation'];mod=crowd.modifiers[0];samples=[]
 for f in [1,100,250,500,750,1000]:
  running.frame_set(f);pts,attrs=sample_points(running,crowd,mod)
  assert len(pts)>100 and max(abs(p.z) for p in pts)<1e-6
  visible=sum(1 for p in pts if (lambda uv:uv.z>0 and 0<=uv.x<=1 and 0<=uv.y<=1)(world_to_camera_view(running,running.camera,p+Vector((0,0,.9)))))
  assert visible>20,('No visible crowd',f,visible)
  samples.append({'frame':f,'floorInstances':len(pts),'insideActualFrame':visible})
 # A diagnostic camera tests all horizontal directions, a downward angle,
 # a different position, and changing focal lengths using the same node tree.
 old_camera=running.camera
 probe=bpy.data.objects.new('_CrowdVerificationCamera',old_camera.data.copy());probe.data.animation_data_clear();running.collection.objects.link(probe);running.camera=probe;crowd_inputs(mod)['Camera'].value=probe
 probe.location=(2.1,-25.,1.5);angles=[]
 for yaw in range(0,360,45):
  a=math.radians(yaw);direction=Vector((math.sin(a),math.cos(a),-.04));probe.rotation_euler=direction.to_track_quat('-Z','Y').to_euler();probe.update_tag();running.frame_set(100)
  pts,attrs=sample_points(running,crowd,mod);assert len(pts)>100,(yaw,len(pts));angles.append({'yaw':yaw,'count':len(pts)})
 probe.rotation_euler=Vector((0,1,-.08)).to_track_quat('-Z','Y').to_euler();probe.location=(2.1,-25,1.5);probe.data.lens=50.;probe.update_tag();running.frame_set(100)
 a,aa=sample_points(running,crowd,mod)
 def by_cell(points,attrs):return {tuple(c):(tuple(p),attrs['cfl_agent_variant'][i],attrs['cfl_agent_scale'][i],attrs['cfl_agent_rotation'][i]) for i,(p,c) in enumerate(zip(points,attrs['cfl_world_cell']))}
 old=by_cell(a,aa);probe.location.x+=2.4;probe.update_tag();running.frame_set(100);b,ba=sample_points(running,crowd,mod);new=by_cell(b,ba);common=old.keys()&new.keys();assert len(common)>100
 stability=max(max(abs(x-y) for x,y in zip(old[k][0],new[k][0])) for k in common)
 assert stability<1e-5,('Crowd moved with camera',stability)
 assert all(old[k][1:]==new[k][1:] for k in common),'Person identity changed with camera position'
 probe.location=(500,-400,1.6);probe.data.lens=24.;probe.rotation_euler=Vector((1,0,-.1)).to_track_quat('-Z','Y').to_euler();probe.update_tag();running.frame_set(100)
 relocated,_=sample_points(running,crowd,mod);assert len(relocated)>100
 probe.data.lens=120.;probe.data.update_tag();probe.update_tag();running.update_tag();running.frame_set(101);tele,_=sample_points(running,crowd,mod);assert len(tele)>30 and len(tele)<len(relocated),('Lens field failed',len(relocated),len(tele),'native Camera Info',[name for name in dir(bpy.types) if 'GeometryNode' in name and 'Camera' in name])
 running.camera=old_camera;crowd_inputs(mod)['Camera'].value=old_camera;bpy.data.objects.remove(probe,do_unlink=True)
 running.frame_set(frame);bpy.context.window.scene=previous;bpy.context.view_layer.update()
 assert not crowd.animation_data or all(d.driver.is_valid for d in crowd.animation_data.drivers)
 return {'sceneNames':['Running','Exit','Dance'],'redAndBlackInExitAndDance':True,'danceCrowdCount':0,'danceRigsAndCameraIndependent':True,'originalActionsPreserved':len(before['actions']),'existingEditAndMusicTimingPreserved':True,'fixedExitCrowdCount':len(points),'fixedLayoutWorldPositionError':fixed_error,'runningCameraSamples':samples,'allDirections':angles,'stablePeopleAcrossCameraMove':len(common),'worldPositionStabilityError':stability,'relocatedWideLensCount':len(relocated),'relocatedTeleLensCount':len(tele)}

def capture_before():
 master=bpy.data.scenes['00_EDIT'];running=find_scene('SH020');prev=bpy.context.window.scene;bpy.context.window.scene=running;running.frame_set(running.frame_current);bpy.context.view_layer.update()
 crowd=next(o for o in running.objects if o.get('sb_source_id')=='crowd.scatter');pts,_=sample_points(running,crowd,crowd.modifiers[0]);bpy.context.window.scene=prev
 return {'actions':{a.name:action_hash(a) for a in bpy.data.actions},'strips':strip_state(master),'fixedPoints':[list(p) for p in pts]}
