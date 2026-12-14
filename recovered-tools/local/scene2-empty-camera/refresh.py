import bpy,json
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-empty-camera')
shake=bpy.data.objects['SH020.Red.CameraShake']
for window in bpy.context.window_manager.windows:
 if window.scene.name=='SH020_Movement':
  with bpy.context.temp_override(window=window):
   for o in bpy.context.selected_objects:o.select_set(False)
   shake.select_set(True);bpy.context.view_layer.objects.active=shake
   for area in window.screen.areas:
    if area.type=='PROPERTIES':
     area.spaces.active.pin_id=None
     try:area.spaces.active.context='MODIFIER'
     except TypeError:area.spaces.active.context='OBJECT'
    area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
result=dict(json.loads((root/'live-verification.json').read_text()),savedFile=bpy.data.filepath,selectedObject=bpy.context.active_object.name,frame=bpy.context.scene.frame_current,windows=[{'scene':w.scene.name,'workspace':w.workspace.name,'active':w.view_layer.objects.active.name if w.view_layer.objects.active else None} for w in bpy.context.window_manager.windows])
