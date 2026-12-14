"""Add native procedural camera noise above SH020's existing camera motion.

CLI works on a copy. CameraOffset remains editable, and the original camera
Action is unchanged. The Shake Amount custom property scales all six channels.
"""
import argparse,json,math,sys
from pathlib import Path
import bpy
from mathutils import Matrix

def add_shake():
 scene=bpy.data.scenes['SH020_Movement'];control=scene.camera;offset=control.parent
 assert offset and offset.name=='SH020.Red.CameraOffset','Expected the existing Red camera hierarchy'
 assert not bpy.data.objects.get('SH020.Red.CameraShake'),'Shake already exists'
 collection=next(iter(control.users_collection));previous=bpy.context.window.scene;frame=scene.frame_current
 bpy.context.window.scene=scene
 samples=list(range(scene.frame_start,scene.frame_end+1));before=[]
 for f in samples:
  scene.frame_set(f);before.append(control.matrix_world.copy())
 source=bpy.data.objects.new('SH020.Red.CameraNoise',None);collection.objects.link(source)
 source.parent=control;source.matrix_parent_inverse=Matrix.Identity(4);source.rotation_mode='XYZ'
 source.empty_display_type='PLAIN_AXES';source.empty_display_size=.08
 source['purpose']='Native Noise F-curve source. Adjust Noise modifier Scale for frequency and Strength per axis.'
 source.animation_data_create();action=bpy.data.actions.new('SH020 · Camera · Procedural noise');source.animation_data.action=action
 noise_settings=[]
 for path,amplitudes,scales in [
  ('location',[.036,.024,.016],[4.3,3.7,5.1]),
  ('rotation_euler',[math.radians(1.04),math.radians(.80),math.radians(.46)],[3.5,4.3,5.7])]:
  for index,(amplitude,scale) in enumerate(zip(amplitudes,scales)):
   curve=action.fcurve_ensure_for_datablock(source,path,index=index)
   # Native additive Noise is centered on strength/2; cancel that DC offset
   # so the camera jitters around its existing framing instead of drifting.
   for f in [scene.frame_start,scene.frame_end]:curve.keyframe_points.insert(f,-amplitude/2)
   modifier=curve.modifiers.new('NOISE');modifier.blend_type='ADD';modifier.strength=amplitude;modifier.scale=scale
   modifier.phase=17.+index*31.+(100. if path=='rotation_euler' else 0.);modifier.depth=1
   noise_settings.append({'path':path,'axis':index,'strength':amplitude,'scaleFrames':scale})
 source.animation_data.action_slot=action.slots[0]
 shake=bpy.data.objects.new('SH020.Red.CameraShake',None);collection.objects.link(shake)
 shake.parent=control;shake.matrix_parent_inverse=Matrix.Identity(4);shake.rotation_mode='XYZ'
 shake.empty_display_type='SPHERE';shake.empty_display_size=.13
 shake['Shake Amount']=1.
 shake.id_properties_ui('Shake Amount').update(min=0.,max=3.,soft_min=0.,soft_max=2.,description='0 disables shake; 1 is the default handheld shake. Can be keyframed.')
 shake['purpose']='Adjust or keyframe Shake Amount. CameraOffset still controls the main camera framing.'
 for path,prefix in [('location','LOC_'),('rotation_euler','ROT_')]:
  for index,axis in enumerate('XYZ'):
   driver=shake.driver_add(path,index).driver;driver.type='SCRIPTED';driver.expression='amount * signal'
   amount=driver.variables.new();amount.name='amount';amount.type='SINGLE_PROP';amount.targets[0].id=shake;amount.targets[0].data_path='["Shake Amount"]'
   signal=driver.variables.new();signal.name='signal';signal.type='TRANSFORMS';target=signal.targets[0];target.id=source;target.transform_type=prefix+axis;target.transform_space='LOCAL_SPACE';target.rotation_mode='XYZ'
 # Keep the artist's camera and its complete animation as the control. A
 # camera child sharing its lens data adds shake at the optical center,
 # even when the control has a large animated local translation.
 camera=bpy.data.objects.new('SH020_Movement.Camera.Render',control.data);collection.objects.link(camera)
 camera.parent=shake;camera.matrix_parent_inverse=Matrix.Identity(4);camera.matrix_basis=Matrix.Identity(4)
 camera['purpose']='Render camera sharing the original camera lens; animate the original camera or CameraOffset.'
 scene.camera=camera
 max_disabled_error=0.;translation=[];rotation=[]
 shake['Shake Amount']=0.
 shake.update_tag(refresh={'OBJECT'})
 for f,original in zip(samples,before):
  scene.frame_set(f);bpy.context.view_layer.update()
  max_disabled_error=max(max_disabled_error,max(abs(camera.matrix_world[r][c]-original[r][c]) for r in range(4) for c in range(4)))
 assert max_disabled_error<.0001,('Muted shake changed the shot',max_disabled_error)
 shake['Shake Amount']=1.
 shake.update_tag(refresh={'OBJECT'})
 for f,original in zip(samples,before):
  scene.frame_set(f);bpy.context.view_layer.update()
  assert all(c.driver.is_valid for c in shake.animation_data.drivers),'Invalid shake driver'
  translation.append((camera.matrix_world.translation-original.translation).length)
  rotation.append(camera.matrix_world.to_quaternion().rotation_difference(original.to_quaternion()).angle)
 print('SHAKE_METRICS',json.dumps({'translation':max(translation),'rotation':max(rotation),'sourceLocation':list(source.location),'sourceRotation':list(source.rotation_euler),'shakeLocation':list(shake.location),'shakeRotation':list(shake.rotation_euler)}),flush=True)
 assert max(translation)>.001 and max(rotation)>.001,'Procedural noise is not moving the camera'
 assert max(translation)<.06 and max(rotation)<math.radians(2),'Shake exceeds intended handheld amplitude'
 note=bpy.data.texts.get('SH020 · Camera controls') or bpy.data.texts.new('SH020 · Camera controls')
 note.write('\nProcedural shake: CameraOffset > original animated Camera > CameraShake > Camera.Render.\n'
  'Select SH020.Red.CameraShake, Object Properties > Custom Properties > Shake Amount. 0 disables, 1 default, 2 stronger. This value can be animated.\n'
  'SH020.Red.CameraNoise holds native Noise modifiers. Adjust Scale in the Graph Editor for frequency, Strength for each axis. No frame handler or external add-on is required.\n')
 scene.frame_set(frame);bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return {'camera':camera.name,'cameraControl':control.name,'shake':shake.name,'noise':source.name,'action':action.name,'amount':1.,'framesVerified':len(samples),'disabledWorldMatrixError':max_disabled_error,'maximumTranslationMeters':max(translation),'maximumRotationDegrees':math.degrees(max(rotation)),'noiseSettings':noise_settings}

def main():
 p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);output=Path(a.output).resolve();assert not output.exists()
 bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),use_scripts=False)
 report=add_shake();bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)
 output.with_suffix('.json').write_text(json.dumps(report,indent=2));print('CAMERA_SHAKE_VERIFIED',json.dumps(report),flush=True)
if __name__=='__main__':main()
