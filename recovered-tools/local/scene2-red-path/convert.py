import bpy,json,math,hashlib
from mathutils import Matrix,Vector

def action_curves(a):
 return [f for l in a.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves]

def digest_action(a):
 return hashlib.sha256(repr([(f.data_path,f.array_index,[(tuple(k.co),tuple(k.handle_left),tuple(k.handle_right),k.interpolation) for k in f.keyframe_points]) for f in action_curves(a)]).encode()).hexdigest()

def setup_path():
 s=bpy.data.scenes['SH020_Movement'];rig=next(o for o in s.objects if o.get('sb_source_id')=='red.armature');root=rig.parent;placement=root.parent
 assert not bpy.data.objects.get('SH020.Red.RunPath'),'Path already exists; inspect rather than overwrite.'
 assert root.type=='EMPTY' and not root.constraints and not root.animation_data
 assert not rig.constraints and not rig.animation_data.nla_tracks and not rig.animation_data.drivers
 assert max(abs(rig.matrix_basis[i][j]-(i==j)) for i in range(4) for j in range(4))<1e-7
 assert max(abs(root.matrix_basis[i][j]-(i==j)) for i in range(4) for j in range(4))<1e-7
 original=rig.animation_data.action;slot_handle=rig.animation_data.action_slot_handle;old_digest=digest_action(original)
 hip=rig.pose.bones['mixamorig:Hips'];rest=hip.bone.matrix_local.to_3x3()
 path='pose.bones["mixamorig:Hips"].location'
 root_curves={f.array_index:f for f in action_curves(original) if f.data_path==path}
 assert len(root_curves)==3
 first=s.frame_start;last=min(s.frame_end,round(max(k.co.x for f in root_curves.values() for k in f.keyframe_points)))
 assert last>first
 def original_hip_loc(frame):return Vector([root_curves[i].evaluate(frame) for i in range(3)])
 start_y=(rest@original_hip_loc(first)).y;end_y=(rest@original_hip_loc(last)).y;distance=end_y-start_y
 assert distance<-1,('Unexpected run direction or distance',distance)
 def progress(frame):return max(0.,min(1.,(frame-first)/(last-first)))
 def travel(frame):return rest.inverted()@Vector((0,distance*progress(frame),0))
 previous=bpy.context.window.scene;frame=s.frame_current;bpy.context.window.scene=s
 names=[b.name for b in rig.pose.bones];frames=range(s.frame_start,s.frame_end+1)
 before=[];camera_before=[]
 for f in frames:
  s.frame_set(f)
  before.append([rig.matrix_world@rig.pose.bones[n].matrix for n in names]);camera_before.append(s.camera.matrix_world.copy())
 s.frame_set(frame)
 collection=bpy.data.collections.new('SH020 · Red Run Path');s.collection.children.link(collection)
 data=bpy.data.curves.new('SH020 · Editable Run Route','CURVE');data.dimensions='3D';data.resolution_u=32;data.render_resolution_u=32;data.twist_mode='Z_UP';data.use_path=True;data.path_duration=last-first
 spline=data.splines.new('BEZIER');spline.bezier_points.add(6)
 for i,p in enumerate(spline.bezier_points):
  p.co=(0,distance*i/6,0);p.handle_left_type='AUTO';p.handle_right_type='AUTO'
 route=bpy.data.objects.new('SH020.Red.RunPath',data);collection.objects.link(route)
 route.parent=placement;route.matrix_parent_inverse=Matrix.Identity(4);route.matrix_basis=root.matrix_basis.copy()
 route.show_in_front=True;route.hide_render=True;route.color=(1.,.15,.025,1.)
 route['Path Progress']=0.;route.id_properties_ui('Path Progress').update(min=0.,max=1.,soft_min=0.,soft_max=1.,description='0 = start, 1 = end of route. Keyframes preserve the current running timing.')
 for f,p in [(first,0.),(last,1.)]:
  route['Path Progress']=p;route.keyframe_insert(data_path='["Path Progress"]',frame=f,group='Run Timing')
 route.animation_data.action.name='SH020 · Red · Path progress'
 for f in action_curves(route.animation_data.action):
  for k in f.keyframe_points:k.interpolation='LINEAR'
 follower=bpy.data.objects.new('SH020.Red.PathFollow',None);collection.objects.link(follower);follower.empty_display_type='ARROWS';follower.empty_display_size=.5
 follow=follower.constraints.new('FOLLOW_PATH');follow.name='Follow editable Red run path';follow.target=route;follow.use_fixed_location=True;follow.use_curve_follow=True;follow.use_curve_radius=False;follow.forward_axis='TRACK_NEGATIVE_Y';follow.up_axis='UP_Z'
 driver=follow.driver_add('offset_factor').driver;driver.type='SCRIPTED';driver.expression='progress'
 variable=driver.variables.new();variable.name='progress';variable.type='SINGLE_PROP';variable.targets[0].id=route;variable.targets[0].data_path='["Path Progress"]'
 attach=root.constraints.new('COPY_TRANSFORMS');attach.name='Travel on Red run path';attach.target=follower;attach.target_space='WORLD';attach.owner_space='WORLD';attach.mix_mode='REPLACE'
 # Keep the original asset parent links intact so asset sync keeps this setup.
 inplace=original.copy();inplace.name='SH020 · Red · Run mocap over editable path';original.use_fake_user=True
 rig.animation_data.action=inplace;rig.animation_data.action_slot_handle=slot_handle
 for f in action_curves(inplace):
  if f.data_path!=path:continue
  axis=f.array_index
  # Add boundary keys if artist edits left a gap across either timing endpoint.
  for boundary in [first,last]:
   if not any(abs(k.co.x-boundary)<1e-5 for k in f.keyframe_points):
    key=f.keyframe_points.insert(boundary,f.evaluate(boundary),options={'FAST'});key.interpolation='LINEAR'
  for k in f.keyframe_points:
   k.co.y-=travel(k.co.x)[axis]
   k.handle_left.y-=travel(k.handle_left.x)[axis];k.handle_right.y-=travel(k.handle_right.x)[axis]
  f.update()
 inplace['sb_path_motion']='Longitudinal travel is carried by SH020.Red.RunPath. Original running pose, vertical bounce and lateral sway are retained.'
 rig['sb_run_path']=route;rig['sb_local_transform']=True
 route['purpose']='EDIT THIS CURVE: Tab > move Bezier points/handles in XY to reshape Red running route. Path Progress controls timing.'
 follower['purpose']='Automatic path position and tangent heading. Animate Path Progress on SH020.Red.RunPath.'
 root['purpose']='Original Red asset root follows the editable run route; rig mocap plays on top.'
 errors=[];camera_errors=[];zerrors=[]
 for f,expected,cam in zip(frames,before,camera_before):
  s.frame_set(f)
  actual=[rig.matrix_world@rig.pose.bones[n].matrix for n in names]
  errors.append(max(abs(a[r][c]-b[r][c]) for a,b in zip(actual,expected) for r in range(4) for c in range(4)))
  camera_errors.append(max(abs(s.camera.matrix_world[r][c]-cam[r][c]) for r in range(4) for c in range(4)))
  zerrors.append(max(abs(a.translation.z-b.translation.z) for a,b in zip(actual,expected)))
 assert max(errors)<.0003,('Straight-route mocap changed',max(errors))
 assert max(camera_errors)<.0003,('Camera framing changed',max(camera_errors))
 assert digest_action(original)==old_digest,'Original action was changed'
 assert attach.is_valid and follow.is_valid
 # An actual curve edit must alter position and heading while retaining the pose.
 test_frame=round(first+(last-first)*.38);s.frame_set(test_frame);bpy.context.view_layer.update()
 start=rig.matrix_world.copy();cam=s.camera.matrix_world.copy();pose_before=[rig.pose.bones[n].matrix.copy() for n in names]
 point=spline.bezier_points[2];co=point.co.copy();point.co.x+=5.;data.update_tag();s.frame_set(test_frame);bpy.context.view_layer.update()
 moved=(rig.matrix_world.translation-start.translation).length;turn=rig.matrix_world.to_quaternion().rotation_difference(start.to_quaternion()).angle
 camera_moved=(s.camera.matrix_world.translation-cam.translation).length
 pose_error=max(abs(rig.pose.bones[n].matrix[r][c]-m[r][c]) for n,m in zip(names,pose_before) for r in range(4) for c in range(4))
 assert moved>1 and turn>.005,('Edited route did not steer Red',moved,turn)
 assert camera_moved>1 and pose_error<1e-6,('Curve edit changed local mocap or camera did not follow',camera_moved,pose_error)
 point.co=co;data.update_tag();s.frame_set(frame);bpy.context.view_layer.update()
 assert len([o for o in s.objects if o.type=='CAMERA'])==1
 note=bpy.data.texts.get('SH020 · Red Run Path') or bpy.data.texts.new('SH020 · Red Run Path');note.clear()
 note.write('RED RUN ROUTE\nSelect SH020.Red.RunPath. Tab into Edit Mode and move the Bezier points/handles in XY to draw the route. Keep Z at 0 for the current flat ground.\nRed automatically faces the curve tangent. Its existing run mocap, bounce, side sway and look-backs play on top.\nThe initial curve preserves the current straight route and the original motion timing.\nTiming: Object Properties > Custom Properties > Path Progress, 0 start to 1 end. Two linear keys are at frames '+str(first)+' and '+str(last)+'. Moving those keys changes route timing; mocap timing remains in the rig Action.\nCameraFollow still follows Red, with the single main camera under CameraShake.\nThe original mocap Action is retained with a fake user; only a shot-local Action copy has the route travel removed.\n')
 bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return {'route':route.name,'follower':follower.name,'rig':rig.name,'originalAction':original.name,'inPlaceAction':inplace.name,'routePoints':len(spline.bezier_points),'timingFrames':[first,last],'distanceMeters':abs(distance),'verifiedFrames':len(errors),'maximumBoneWorldMatrixError':max(errors),'maximumCameraWorldMatrixError':max(camera_errors),'maximumBoneHeightError':max(zerrors),'editedCurveMovedRedMeters':moved,'editedCurveTurnedRedDegrees':math.degrees(turn),'editedCurveMovedCameraMeters':camera_moved,'localMocapErrorAfterCurveEdit':pose_error,'originalActionPreserved':True,'cameraCount':1}
