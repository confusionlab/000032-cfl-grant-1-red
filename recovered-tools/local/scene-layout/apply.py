import bpy,json,shutil
from pathlib import Path
from datetime import datetime
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-layout');test=json.loads((p/'test-result.json').read_text())
assert not test.get('isError') and test['structuredContent']['verification']['worldPositionStabilityError']==0
assert test['structuredContent']['verification']['fixedLayoutWorldPositionError']==0
source=Path(bpy.data.filepath);folder=source.parent/'Backups';stamp=datetime.now().strftime('%Y%m%d-%H%M%S');backup=folder/f'Simple Blender.before-scene-layout.apply-live.{stamp}.blend'
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True,check_existing=False,compress=True)
for name in ['camera_crowd.py','layout.py','verify.py']:exec((p/name).read_text())
class SIMPLE_OT_running_exit_dance(bpy.types.Operator):
 bl_idname='simple.running_exit_dance';bl_label='Running Exit Dance Scene Layout';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  before=capture_before();layout=setup_layout();checks=verify_layout(before)
  (p/'live-verification.json').write_text(json.dumps({'layout':layout,'verification':checks,'liveBackup':str(backup)},indent=2));return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_running_exit_dance);bpy.ops.simple.running_exit_dance()
window=bpy.context.window
if bpy.data.workspaces.get('Animate'):window.workspace=bpy.data.workspaces['Animate']
window.scene=bpy.data.scenes['Running'];bpy.context.view_layer.update();crowd=bpy.data.objects['Running.Crowd.CameraPopulation']
for obj in bpy.context.selected_objects:obj.select_set(False)
crowd.select_set(True);bpy.context.view_layer.objects.active=crowd
for area in window.screen.areas:
 if area.type=='PROPERTIES':
  area.spaces.active.pin_id=None
  try:area.spaces.active.context='MODIFIER'
  except TypeError:pass
 if area.type=='VIEW_3D' and area.spaces.active.region_3d.view_perspective=='CAMERA':area.spaces.active.region_3d.view_perspective='CAMERA'
 area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
with bpy.context.temp_override(object=crowd,active_object=crowd):
 bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,check_existing=False,compress=True)
 bpy.ops.wm.save_mainfile()
result=dict(json.loads((p/'live-verification.json').read_text()),savedFile=bpy.data.filepath,selectedObject=bpy.context.active_object.name,currentScene=bpy.context.scene.name)
