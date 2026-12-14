import bpy,math
from mathutils import Matrix

def convert():
 scene=bpy.data.scenes['SH020_Movement']; camera=bpy.data.objects['SH020_Movement.Camera']; extra=bpy.data.objects['SH020_Movement.Camera.Render']; shake=bpy.data.objects['SH020.Red.CameraShake']
 offset=camera.parent
 assert scene.camera==extra and extra.parent==camera and shake.parent==camera
 assert camera.type=='CAMERA' and shake.type=='EMPTY' and camera.data==extra.data
 assert not camera.constraints and not extra.children and not extra.animation_data
 assert not shake.constraints and not shake.animation_data
 assert len(extra.constraints)==1 and extra.constraints[0].type=='GEOMETRY_ATTRIBUTE'
 anim=camera.animation_data
 assert anim and anim.action and not anim.nla_tracks and not anim.drivers
 assert all(f.data_path in {'location','rotation_quaternion','rotation_euler','scale'} for l in anim.action.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves)
 previous=bpy.context.window.scene; frame=scene.frame_current; bpy.context.window.scene=scene
 frames=range(scene.frame_start,scene.frame_end+1)
 before=[]
 for f in frames:
  scene.frame_set(f);before.append(extra.matrix_world.copy())
 scene.frame_set(frame)
 # The Empty now owns the former camera's exact local motion and parent space.
 shake.parent=offset;shake.matrix_parent_inverse=camera.matrix_parent_inverse.copy()
 for prop in ['rotation_mode','location','rotation_euler','rotation_quaternion','rotation_axis_angle','scale','delta_location','delta_rotation_euler','delta_rotation_quaternion','delta_scale']:
  value=getattr(camera,prop);setattr(shake,prop,value.copy() if hasattr(value,'copy') else value)
 action=anim.action;slot=anim.action_slot
 shake.animation_data_create();shake.animation_data.action=action;shake.animation_data.action_slot=slot
 camera.animation_data_clear()
 camera.parent=shake;camera.matrix_parent_inverse=Matrix.Identity(4)
 camera.delta_location=(0,0,0);camera.delta_rotation_euler=(0,0,0);camera.delta_rotation_quaternion=(1,0,0,0);camera.delta_scale=(1,1,1)
 camera.matrix_basis=Matrix.Identity(4)
 old=extra.constraints[0];constraint=camera.constraints.new('GEOMETRY_ATTRIBUTE')
 for prop in ['name','target','attribute_name','domain','apply_target_transform','data_type','sample_index','mix_loc','mix_rot','mix_scl','mix_mode','influence','mute','owner_space','target_space']:
  setattr(constraint,prop,getattr(old,prop))
 extra.user_remap(camera);bpy.data.objects.remove(extra,do_unlink=True);scene.camera=camera
 errors=[]
 for f,expected in zip(frames,before):
  scene.frame_set(f);errors.append(max(abs(camera.matrix_world[r][c]-expected[r][c]) for r in range(4) for c in range(4)))
 assert max(errors)<.0001,('Framing changed',max(errors))
 assert [o for o in scene.objects if o.type=='CAMERA']==[camera]
 assert constraint.is_valid
 # Verify both editable Empty motion and the actual procedural shake signal.
 scene.frame_set(frame);bpy.context.view_layer.update()
 start=camera.matrix_world.copy();orig=shake.location.copy()
 shake.location.x+=.25;bpy.context.view_layer.update()
 moved=(camera.matrix_world.translation-start.translation).length
 shake.location=orig;bpy.context.view_layer.update()
 assert moved>.2,('Empty does not move camera',moved)
 mod=shake.modifiers[0];sock=next(s for s in mod.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT' and s.name=='Shake Amount')
 knob=getattr(mod.properties.inputs,sock.identifier);amount=knob.value
 try:
  knob.value=0.;shake.update_tag();bpy.context.view_layer.update()
  zero=max(abs(camera.matrix_world[r][c]-shake.matrix_world[r][c]) for r in range(4) for c in range(4))
  assert zero<.0001,('Zero shake mismatch',zero)
  knob.value=1.;shake.update_tag();bpy.context.view_layer.update();a=camera.matrix_world.copy();base=shake.matrix_world.copy()
  knob.value=2.;shake.update_tag();bpy.context.view_layer.update();b=camera.matrix_world.copy()
  translation=(a.translation-base.translation).length
  assert translation>1e-6
  ratio=(b.translation-base.translation).length/translation
  assert abs(ratio-2)<.02,('Shake amount response incorrect',ratio)
 finally:
  knob.value=amount;shake.update_tag();scene.frame_set(frame);bpy.context.view_layer.update()
 shake.empty_display_type='CUBE';shake.empty_display_size=.4
 shake['purpose']='Keyframe this Empty for camera motion. Geometry Nodes modifier Camera Shake adds shake to its child main camera.'
 camera['purpose']='Scene 2 main camera; child of SH020.Red.CameraShake. Keyframe the Empty for motion and its modifier inputs for shake.'
 note=bpy.data.texts.get('SH020 · Camera controls') or bpy.data.texts.new('SH020 · Camera controls');note.clear()
 note.write('Scene 2: one camera, SH020_Movement.Camera, parented to Empty SH020.Red.CameraShake.\nSelect CameraShake and keyframe its Location / Rotation for camera motion. Its existing motion keys are preserved.\nModifiers > Camera Shake: keyframe Shake Amount (0 off, 1 default, 2 double), Speed, Translation, Rotation or Seed.\nCameraFollow and CameraOffset retain the existing Red-follow and framing animation upstream.\nThe main camera reads the Empty Geometry Nodes camera_shake matrix with a Geometry Attribute constraint.\n')
 scene.frame_set(frame);bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return {'camera':camera.name,'parent':camera.parent.name,'parentType':shake.type,'cameraCount':1,'framesVerified':len(errors),'maximumWorldMatrixError':max(errors),'emptyMoveCameraDistance':moved,'zeroShakeError':zero,'doubleShakeRatio':ratio,'emptyAction':action.name,'nodeGroup':mod.node_group.name,'shakeKeyframePath':knob.path_from_id('value')}
