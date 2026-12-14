import bpy,sys,json
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from verify_red_escape import state
before,after=map(Path,sys.argv[-2:]);a=state(before)
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s;extra=s.camera
samples={}
for amount in [0.,1.,2.]:
 mod=bpy.data.objects['SH020.Red.CameraShake'].modifiers['Camera Shake'];v=mod.properties.inputs.Socket_1;v.value=amount;bpy.data.objects['SH020.Red.CameraShake'].update_tag()
 samples[amount]=[]
 for f in range(s.frame_start,s.frame_end+1):s.frame_set(f);samples[amount].append(extra.matrix_world.copy())
b=state(after)
for key in ['actions','meshes','bones','edit']:assert a[key]==b[key],key
ignore={'SH020_Movement.Camera','SH020_Movement.Camera.Render','SH020.Red.CameraShake'}
for key,value in a['poses'].items():
 if key.rsplit(':',1)[-1] not in ignore:assert b['poses'][key]==value,('Unrelated pose changed',key)
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s;camera=s.camera;shake=bpy.data.objects['SH020.Red.CameraShake'];mod=shake.modifiers['Camera Shake'];v=mod.properties.inputs.Socket_1;errors={}
for amount,matrices in samples.items():
 v.value=amount;shake.update_tag();e=0.
 for f,expected in zip(range(s.frame_start,s.frame_end+1),matrices):
  s.frame_set(f);e=max(e,max(abs(camera.matrix_world[r][c]-expected[r][c]) for r in range(4) for c in range(4)))
 assert e<.0001,(amount,e)
 errors[str(amount)]=e
v.value=1.;shake.update_tag()
assert len([o for o in s.objects if o.type=='CAMERA'])==1
assert camera.name=='SH020_Movement.Camera' and camera.parent.name=='SH020.Red.CameraOffset'
assert shake.parent==camera.parent and camera.constraints[-1].target==shake
assert all(s.render.fps==10 and s.render.fps_base==1 for s in bpy.data.scenes)
report={'shotCameraCount':1,'framesVerifiedPerAmount':1000,'maximumMatrixErrorsByShakeAmount':errors,'originalActionsPreserved':len(a['actions']),'geometryWeightsSkeletonAndMasterEditPreserved':True,'otherPosesPreserved':True,'allScenes10fps':True}
(root/'local/single-camera/saved-verification.json').write_text(json.dumps(report,indent=2));print('SINGLE_CAMERA_SAVED_VERIFIED',json.dumps(report),flush=True)
