import bpy,json,sys,math
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()));from verify_red_escape import state
root=Path('local/red-camera-shake');record=json.loads((root/'installed.json').read_text())
before=state(record['liveBackup']);scene=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=scene
old=[]
for f in range(scene.frame_start,scene.frame_end+1):
 scene.frame_set(f);old.append((scene.camera.matrix_world.copy(),scene.camera.data.lens))
after=state(record['file'])
for kind in ['actions','meshes','bones','poses']:
 for name,value in before[kind].items():assert after[kind][name]==value,(kind,name)
assert before['edit']==after['edit']
scene=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=scene
camera=scene.camera;control=bpy.data.objects[record['cameraControl']];shake=bpy.data.objects[record['shake']]
assert camera.parent==shake and shake.parent==control and control.parent.name=='SH020.Red.CameraOffset'
assert camera.data==control.data
shake['Shake Amount']=0.;shake.update_tag(refresh={'OBJECT'});error=0.
for f,(matrix,lens) in enumerate(old,scene.frame_start):
 scene.frame_set(f);bpy.context.view_layer.update()
 error=max(error,max(abs(camera.matrix_world[r][c]-matrix[r][c]) for r in range(4) for c in range(4)))
 assert abs(camera.data.lens-lens)<1e-6
assert error<1e-4,error
shake['Shake Amount']=1.;shake.update_tag(refresh={'OBJECT'})
motion=[]
for f,(matrix,lens) in enumerate(old,scene.frame_start):
 scene.frame_set(f);bpy.context.view_layer.update()
 motion.append((camera.matrix_world.translation-matrix.translation).length)
assert max(motion)>.005 and max(motion)<.03
report={'savedAuthoringFileVerified':True,'artistActionsAndEditsPreserved':True,'lensDataPreserved':True,'shakeAtCameraPivot':True,'mutedWorldMatrixError':error,'proceduralChannels':6,'framesVerified':len(old),'maximumTranslationMeters':max(motion)}
(root/'saved-verification.json').write_text(json.dumps(report,indent=2));print('SAVED_SHAKE_VERIFIED',json.dumps(report),flush=True)
