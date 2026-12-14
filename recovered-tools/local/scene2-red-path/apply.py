import bpy,json,shutil
from pathlib import Path
from datetime import datetime
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-red-path')
verified=json.loads((p/'test-result.json').read_text())
assert not verified.get('isError') and verified['structuredContent']['maximumBoneWorldMatrixError']<.0003
assert not bpy.data.objects.get('SH020.Red.RunPath')
source=Path(bpy.data.filepath);folder=source.parent/'Backups';stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
backup=folder/f'Simple Blender.before-red-path.apply-live.{stamp}.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True,check_existing=False,compress=True)
exec((p/'convert.py').read_text())
class SIMPLE_OT_red_editable_run_path(bpy.types.Operator):
 bl_idname='simple.red_editable_run_path';bl_label='Red Editable Run Path';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  report=setup_path();report['liveBackup']=str(backup);(p/'live-verification.json').write_text(json.dumps(report,indent=2));return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_red_editable_run_path);bpy.ops.simple.red_editable_run_path()
route=bpy.data.objects['SH020.Red.RunPath']
for obj in bpy.context.selected_objects:obj.select_set(False)
route.select_set(True);bpy.context.view_layer.objects.active=route
for area in bpy.context.screen.areas:
 if area.type=='PROPERTIES':
  area.spaces.active.pin_id=None;area.spaces.active.context='OBJECT'
 area.tag_redraw()
bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile()
result=dict(json.loads((p/'live-verification.json').read_text()),savedFile=bpy.data.filepath,selectedObject=bpy.context.active_object.name,frame=bpy.context.scene.frame_current)
