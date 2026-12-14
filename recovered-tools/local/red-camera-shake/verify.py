import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()));from verify_red_escape import state
root=Path('local/red-camera-shake');record=json.loads(Path('local/red-camera-parent/installed.json').read_text())
before_path=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender/Backups/Simple Blender.before-camera-shake.live.20261020-221455.blend')
before=state(before_path);after=state(root/'shake-v3.blend')
for kind in ['actions','meshes','bones','poses']:
 for name,value in before[kind].items():assert after[kind][name]==value,(kind,name)
assert before['edit']==after['edit']
scene=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=scene
camera=scene.camera;shake=bpy.data.objects['SH020.Red.CameraShake'];source=bpy.data.objects['SH020.Red.CameraNoise']
assert camera.parent==shake and shake.parent.name=='SH020_Movement.Camera' and shake.parent.parent.name=='SH020.Red.CameraOffset'
assert camera.data==shake.parent.data
assert source.parent==shake.parent
curves=[f for l in source.animation_data.action.layers for s in l.strips for bag in s.channelbags for f in bag.fcurves]
assert len(curves)==6 and all(len(f.modifiers)==1 and f.modifiers[0].type=='NOISE' for f in curves)
scene.frame_set(100);bpy.context.view_layer.update();first=camera.matrix_world.copy()
scene.frame_set(140);scene.frame_set(100);bpy.context.view_layer.update()
assert max(abs(camera.matrix_world[r][c]-first[r][c]) for r in range(4) for c in range(4))<1e-5,'Shake is not deterministic'
report={'artistEditsAndActionsPreserved':True,'masterEditPreserved':True,'nativeNoiseChannels':len(curves),'deterministic':True,'driversValid':all(c.driver.is_valid for c in shake.animation_data.drivers),'signalRanges':[(f.data_path,f.array_index,min(f.evaluate(t) for t in range(1,1001)),max(f.evaluate(t) for t in range(1,1001))) for f in curves]}
(root/'verification.json').write_text(json.dumps(report,indent=2));print('SHAKE_ISOLATION_VERIFIED',json.dumps(report),flush=True)
