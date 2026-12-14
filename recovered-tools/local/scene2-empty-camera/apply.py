import bpy,json
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-empty-camera')
verified=json.loads((root/'test-result.json').read_text())
assert not verified.get('isError') and verified['structuredContent']['maximumWorldMatrixError']<.0001
exec((root/'convert.py').read_text())
class SIMPLE_OT_scene2_empty_camera(bpy.types.Operator):
 bl_idname='simple.scene2_empty_camera';bl_label='Scene 2 Empty Camera Controller';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  report=convert();(root/'live-verification.json').write_text(json.dumps(report,indent=2))
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_scene2_empty_camera)
bpy.ops.simple.scene2_empty_camera()
shake=bpy.data.objects['SH020.Red.CameraShake']
for o in bpy.context.selected_objects:o.select_set(False)
shake.hide_set(False);shake.select_set(True);bpy.context.view_layer.objects.active=shake
for area in bpy.context.screen.areas:
 if area.type=='PROPERTIES':
  area.spaces.active.pin_id=None;area.spaces.active.context='MODIFIER'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile()
result=dict(json.loads((root/'live-verification.json').read_text()),savedFile=bpy.data.filepath,selectedObject=bpy.context.active_object.name)
