import bpy,sys,json
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from verify_red_escape import state
from geometry_red_camera_shake import verify_shake
before=Path(sys.argv[-2]);after=Path(sys.argv[-1]);a=state(before);b=state(after)
for k in ['actions','meshes','bones','edit']:assert a[k]==b[k],k
ignore=('SH020.Red.CameraShake','SH020.Red.CameraNoise')
for key,val in a['poses'].items():
 if not any(key.endswith(':'+name) for name in ignore):assert b['poses'][key]==val,('Pose changed',key)
for s in bpy.data.scenes:assert s.render.fps==10 and s.render.fps_base==1.
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s;shake=bpy.data.objects['SH020.Red.CameraShake'];mod=shake.modifiers['Camera Shake']
ids={x.name:x.identifier for x in mod.node_group.interface.items_tree if x.item_type=='SOCKET' and x.in_out=='INPUT'}
report=verify_shake(s,bpy.data.objects['SH020_Movement.Camera'],s.camera,shake,mod,ids)
report.update(originalActionsPreserved=len(a['actions']),meshWeightsAndSkeletonPreserved=True,masterEditAndOtherPosesPreserved=True,allScenes10fps=True)
(root/'local/geometry-camera-shake/verification.json').write_text(json.dumps(report,indent=2));print('SAVED_GN_VERIFIED',json.dumps(report))
# Native render using the real camera, no save of preview overrides.
s.frame_set(83);s.render.engine='CYCLES';s.cycles.samples=8;s.render.resolution_x=768;s.render.resolution_y=320;s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG';s.render.filepath=str(root/'local/geometry-camera-shake/native-frame83.png');bpy.ops.render.render(write_still=True)
