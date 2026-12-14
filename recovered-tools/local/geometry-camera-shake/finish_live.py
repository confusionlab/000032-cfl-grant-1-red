import bpy
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red')
for area in bpy.context.screen.areas:
 if area.type=='PROPERTIES':area.spaces.active.context='MODIFIER'
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type='VIEW_3D' if area.height>400 else 'DOPESHEET_EDITOR'
 if area.type=='DOPESHEET_EDITOR' and area.height<150:area.ui_type='TIMELINE'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'local/geometry-camera-shake/live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('GEOMETRY_CAMERA_SHAKE_SAVED')
