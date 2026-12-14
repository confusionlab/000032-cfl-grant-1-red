import bpy
from pathlib import Path
s=bpy.data.scenes['SH020_Movement'];route=bpy.data.objects['SH020.Red.RunPath'];body=next(o for o in s.objects if o.get('sb_source_id')=='red.mesh')
# Paint System 2.x parse_context assumes the active object is mesh or Empty.
# Give its normal save handler a mesh context, without changing the selected route.
with bpy.context.temp_override(object=body,active_object=body):
 assert bpy.context.active_object.type=='MESH'
 bpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-red-path/live-after.blend',copy=True,check_existing=False,compress=True)
 bpy.ops.wm.save_mainfile()
assert bpy.context.active_object==route
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
result={'savedFile':bpy.data.filepath,'selected':bpy.context.active_object.name,'routePoints':[list(p.co) for p in route.data.splines[0].bezier_points],'originalActionRetained':bool(bpy.data.actions.get('SH020 · Red · Frantic escape (Mixamo run)')),'camera':s.camera.name}
