import bpy,json
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-empty-camera')
s=bpy.data.scenes['SH020_Movement'];o=bpy.data.objects['SH020.Red.CameraShake'];cam=s.camera
assert cam.name=='SH020_Movement.Camera' and cam.parent==o and o.type=='EMPTY'
assert len([c for c in s.objects if c.type=='CAMERA'])==1
assert cam.constraints[0].is_valid
for area in bpy.context.screen.areas:
 if area.type=='PROPERTIES':
  try:area.spaces.active.context='MODIFIER'
  except TypeError:pass
 area.tag_redraw()
bpy.ops.wm.save_as_mainfile(filepath=str(root/'live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile()
result=dict(json.loads((root/'live-verification.json').read_text()),savedFile=bpy.data.filepath,selectedObject=bpy.context.active_object.name,modifierKeyframeable=o.modifiers[0].properties.inputs.Socket_1.is_property_animatable('value'),frame=s.frame_current)
