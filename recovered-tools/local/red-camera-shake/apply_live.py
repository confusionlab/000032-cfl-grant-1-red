import bpy,json,sys,shutil
from pathlib import Path
from datetime import datetime
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from add_red_camera_shake import add_shake
assert (root/'local/red-camera-shake/verification.json').exists()
class SIMPLE_OT_add_red_camera_shake(bpy.types.Operator):
 bl_idname='simple.add_red_camera_shake';bl_label='Add procedural Red camera shake';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  source=Path(bpy.data.filepath);stamp=datetime.now().strftime('%Y%m%d-%H%M%S');folder=source.parent/'Backups';folder.mkdir(exist_ok=True)
  assert bpy.data.scenes['SH020_Movement'].camera.parent.name=='SH020.Red.CameraOffset'
  disk=folder/f'Simple Blender.before-camera-shake.disk.{stamp}.blend';live=folder/f'Simple Blender.before-camera-shake.live.{stamp}.blend'
  shutil.copy2(source,disk);bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,check_existing=False,compress=True)
  report=add_shake();report.update({'file':str(source),'diskBackup':str(disk),'liveBackup':str(live)})
  (root/'local/red-camera-shake/installed.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_add_red_camera_shake);bpy.ops.simple.add_red_camera_shake()
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type='SEQUENCE_EDITOR' if area.x<10 and area.height>500 else 'DOPESHEET_EDITOR'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/red-camera-shake/live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('RED_CAMERA_SHAKE_INSTALLED')
