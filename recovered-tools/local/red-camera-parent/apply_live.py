import bpy,json,sys,shutil
from pathlib import Path
from datetime import datetime
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from parent_red_camera import parent_camera
assert (root/'local/red-camera-parent/verification.json').exists()
class SIMPLE_OT_parent_red_camera(bpy.types.Operator):
 bl_idname='simple.parent_red_camera';bl_label='Parent shot camera to Red';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  source=Path(bpy.data.filepath);stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
  folder=source.parent/'Backups';folder.mkdir(exist_ok=True)
  disk=folder/f'Simple Blender.before-camera-parent.disk.{stamp}.blend';live=folder/f'Simple Blender.before-camera-parent.live.{stamp}.blend'
  assert bpy.data.scenes['SH020_Movement'].camera.parent is None
  shutil.copy2(source,disk)
  bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,compress=True,check_existing=False)
  report=parent_camera();report.update({'file':str(source),'diskBackup':str(disk),'liveBackup':str(live)})
  (root/'local/red-camera-parent/installed.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_parent_red_camera)
bpy.ops.simple.parent_red_camera()
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type='SEQUENCE_EDITOR' if area.x<10 and area.height>500 else 'DOPESHEET_EDITOR'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/red-camera-parent/live-after.blend'),copy=True,compress=True,check_existing=False)
bpy.ops.wm.save_mainfile()
print('RED_CAMERA_PARENTED')
