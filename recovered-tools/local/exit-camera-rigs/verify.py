import bpy,hashlib

def flat(m):return [float(v) for row in m for v in row]
def max_error(a,b):return max((abs(x-y) for x,y in zip(a,b)),default=0.)
def action_hash(a):return hashlib.sha256(repr([(f.data_path,f.array_index,[(tuple(k.co),tuple(k.handle_left),tuple(k.handle_right),k.interpolation) for k in f.keyframe_points]) for f in action_fcurves(a)]).encode()).hexdigest()
def existing_pose(objects):return {o.name:flat(o.matrix_world)+[float(v) for b in o.pose.bones for row in b.matrix for v in row] if o.type=='ARMATURE' else flat(o.matrix_world) for o in objects}
def strip_times():return [(s.name,st.as_pointer(),st.frame_start,st.frame_final_start,st.frame_final_end,st.channel) for s in bpy.data.scenes if s.sequence_editor for st in s.sequence_editor.strips]

def test_port():
 source=scene_by_id('SH040');dest=scene_by_id('SH030');source_frame=source.frame_current;dest_frame=dest.frame_current;previous=bpy.context.window.scene
 all_actions={a.name:action_hash(a) for a in bpy.data.actions};strips=strip_times();original_objects=list(dest.objects);old_range=(dest.frame_start,dest.frame_end,dest.render.fps,dest.render.fps_base)
 pose_before={};relative_before={};lens_before={};camera_for_frame={};source_black_world=[]
 source_red=role_rig(source,'red');source_black=role_rig(source,'black')
 cuts=sorted([m for m in source.timeline_markers if m.camera],key=lambda m:m.frame)
 red=next(m.camera for m in cuts if m.camera.parent==source_red);black=next(m.camera for m in cuts if m.camera!=red)
 frames=list(range(dest.frame_start,dest.frame_end+1))
 for f in frames:
  bpy.context.window.scene=dest;dest.frame_set(f);pose_before[f]=existing_pose(original_objects)
  bpy.context.window.scene=source;source.frame_set(f);bpy.context.view_layer.update()
  relative_before[f]={'red':flat(source_red.matrix_world.inverted()@red.matrix_world),'black':flat(source_black.matrix_world.inverted()@black.matrix_world)}
  lens_before[f]={'red':red.data.lens,'black':black.data.lens}
  camera_for_frame[f]=next((m.camera for m in reversed(cuts) if m.frame<=f),cuts[0].camera)
  source_black_world.append(flat(source_black.matrix_world))
 assert max(max_error(source_black_world[0],m) for m in source_black_world)<1e-6,'Source Black object moves: orbit needs animated reference compensation'
 source.frame_set(source_frame);dest.frame_set(dest_frame);bpy.context.window.scene=previous
 report=port_cameras();new_red=bpy.data.objects[report['redCamera']];new_black=bpy.data.objects[report['blackCamera']]
 exit_red=role_rig(dest,'red');exit_black=role_rig(dest,'black');matrix_error=pose_error=lens_error=0.;worst={}
 bpy.context.window.scene=dest
 for f in frames:
  dest.frame_set(f);bpy.context.view_layer.update();current=existing_pose(original_objects)
  pose_error=max(pose_error,max(max_error(pose_before[f][name],values) for name,values in current.items()))
  for role,rig,cam in [('red',exit_red,new_red),('black',exit_black,new_black)]:
   err=max_error(relative_before[f][role],flat(rig.matrix_world.inverted()@cam.matrix_world))
   if err>matrix_error:matrix_error=err;worst={'frame':f,'role':role,'sourceRelative':relative_before[f][role],'copyRelative':flat(rig.matrix_world.inverted()@cam.matrix_world),'parentInverse':flat(cam.matrix_parent_inverse),'actionSlot':cam.animation_data.action_slot.identifier if cam.animation_data else None}
   lens_error=max(lens_error,abs(lens_before[f][role]-cam.data.lens))
  expected=new_red if camera_for_frame[f]==red else new_black
  assert dest.camera==expected,('Wrong camera cut',f,dest.camera.name,expected.name)
 assert pose_error<1e-5,('Existing Exit content moved',pose_error)
 assert matrix_error<.0001,('Relative camera animation differs',matrix_error,worst)
 assert lens_error<1e-6,('Lens animation differs',lens_error)
 assert old_range==(dest.frame_start,dest.frame_end,dest.render.fps,dest.render.fps_base)
 assert strips==strip_times(),'Existing edit timings changed'
 for name,h in all_actions.items():assert action_hash(bpy.data.actions[name])==h,('Original action changed',name)
 assert new_red.data.animation_data.action==new_red.animation_data.action,'Multi-slot object and lens action was not kept together'
 assert new_red.data.animation_data.action!=red.data.animation_data.action
 assert new_black.animation_data.action!=black.animation_data.action
 source.frame_set(source_frame);dest.frame_set(dest_frame);bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return dict(report,framesVerified=len(frames),maximumRelativeCameraMatrixError=matrix_error,maximumLensError=lens_error,maximumExistingExitPoseError=pose_error,originalActionsPreserved=len(all_actions),masterEditTimingsPreserved=True,exitRangeAndFpsPreserved=True)
