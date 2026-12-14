import bpy,json,sys,importlib
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
import add_red_camera_shake as shake_module
importlib.reload(shake_module)
assert (root/'local/red-camera-shake/verification.json').exists()
backup=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender/Backups/Simple Blender.before-camera-shake.live.20261020-221455.blend')
class SIMPLE_OT_finish_camera_shake(bpy.types.Operator):
 bl_idname='simple.finish_camera_shake';bl_label='Add shake at the animated camera pivot';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  scene=bpy.data.scenes['SH020_Movement'];control=bpy.data.objects['SH020_Movement.Camera'];source_path=bpy.data.filepath
  partial=bpy.data.objects.get('SH020.Red.CameraShake')
  assert partial and control.parent==partial and partial.parent.name=='SH020.Red.CameraOffset'
  bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/red-camera-shake/partial-before-pivot-correction.blend'),copy=True,check_existing=False,compress=True)
  # Remove only the new layer left by the failed amplitude check. Existing
  # camera keys, local transforms and parent inverse have not been modified.
  control.parent=partial.parent
  source=bpy.data.objects['SH020.Red.CameraNoise'];action=source.animation_data.action
  bpy.data.objects.remove(source,do_unlink=True);bpy.data.objects.remove(partial,do_unlink=True)
  if action.users==0:bpy.data.actions.remove(action)
  scene.camera=control;scene.frame_set(83);context.view_layer.update()
  report=shake_module.add_shake();report.update({'file':source_path,'liveBackup':str(backup),'diskBackup':str(backup).replace('.live.','.disk.')})
  (root/'local/red-camera-shake/installed.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_finish_camera_shake);bpy.ops.simple.finish_camera_shake()
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type='SEQUENCE_EDITOR' if area.x<10 and area.height>500 else 'DOPESHEET_EDITOR'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/red-camera-shake/live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('RED_CAMERA_SHAKE_INSTALLED')
