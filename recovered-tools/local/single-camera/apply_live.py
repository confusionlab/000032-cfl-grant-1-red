import bpy,sys,json,shutil
from pathlib import Path
from datetime import datetime
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from single_red_camera import simplify_camera
assert (root/'local/single-camera/saved-verification.json').exists()
class SIMPLE_OT_single_red_camera(bpy.types.Operator):
 bl_idname='simple.single_red_camera';bl_label='Use one Red camera';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  source=Path(bpy.data.filepath);folder=source.parent/'Backups';folder.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
  live=folder/f'Simple Blender.before-single-camera.live.{stamp}.blend';disk=folder/f'Simple Blender.before-single-camera.disk.{stamp}.blend'
  shutil.copy2(source,disk);bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,check_existing=False,compress=True)
  report=simplify_camera();report.update(file=str(source),liveBackup=str(live),diskBackup=str(disk))
  (root/'local/single-camera/installed.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_single_red_camera);bpy.ops.simple.single_red_camera()
camera=bpy.data.objects['SH020_Movement.Camera']
for o in bpy.context.selected_objects:o.select_set(False)
camera.select_set(True);bpy.context.view_layer.objects.active=camera
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':
  area.type='OUTLINER' if any(space.type=='OUTLINER' for space in area.spaces) else ('VIEW_3D' if area.height>400 else 'DOPESHEET_EDITOR')
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/single-camera/live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('SINGLE_RED_CAMERA_SAVED')
