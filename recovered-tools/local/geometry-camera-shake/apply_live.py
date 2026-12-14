import bpy,json,sys,shutil
from pathlib import Path
from datetime import datetime
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');sys.path.insert(0,str(root/'tools'))
from geometry_red_camera_shake import convert_shake
assert (root/'local/geometry-camera-shake/verification.json').exists()
class SIMPLE_OT_geometry_camera_shake(bpy.types.Operator):
 bl_idname='simple.geometry_camera_shake';bl_label='Convert camera shake to Geometry Nodes';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  source=Path(bpy.data.filepath);folder=source.parent/'Backups';folder.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
  disk=folder/f'Simple Blender.before-geometry-shake.disk.{stamp}.blend';live=folder/f'Simple Blender.before-geometry-shake.live.{stamp}.blend'
  shutil.copy2(source,disk);bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,check_existing=False,compress=True)
  report=convert_shake();report.update(file=str(source),diskBackup=str(disk),liveBackup=str(live))
  (root/'local/geometry-camera-shake/installed.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_geometry_camera_shake);bpy.ops.simple.geometry_camera_shake()
shake=bpy.data.objects['SH020.Red.CameraShake']
for o in bpy.context.selected_objects:o.select_set(False)
shake.select_set(True);bpy.context.view_layer.objects.active=shake
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type='VIEW_3D'
 if area.type=='PROPERTIES':area.spaces.active.context='MODIFIER'
 if area.type=='DOPESHEET_EDITOR' and area.height<150:area.ui_type='TIMELINE'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/geometry-camera-shake/live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('GEOMETRY_CAMERA_SHAKE_INSTALLED')
