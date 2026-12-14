import bpy,json,math
from pathlib import Path
from mathutils import Quaternion
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-red-path');s=bpy.data.scenes['SH020_Movement'];route=bpy.data.objects['SH020.Red.RunPath']
bpy.context.window.scene=s;bpy.context.view_layer.update();s.frame_set(s.frame_current)
for o in bpy.context.selected_objects:o.select_set(False)
route.hide_set(False);route.select_set(True);bpy.context.view_layer.objects.active=route
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D' and area.spaces.active.region_3d.view_perspective!='CAMERA':
  region=area.spaces.active.region_3d;region.view_perspective='ORTHO';region.view_rotation=Quaternion((0,0,1),-math.pi/2)
  a=route.matrix_world@route.data.splines[0].bezier_points[0].co;b=route.matrix_world@route.data.splines[0].bezier_points[-1].co
  region.view_location=(a+b)/2;region.view_distance=(b-a).length*.68;area.spaces.active.overlay.show_relationship_lines=False
 if area.type=='PROPERTIES':area.spaces.active.context='OBJECT'
 area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
assert bpy.context.object==route
with bpy.context.temp_override(object=route,active_object=route):
 bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,check_existing=False,compress=True)
 bpy.ops.wm.save_mainfile()
result={'savedFile':bpy.data.filepath,'selected':bpy.context.object.name,'routeType':route.type,'curvePoints':len(route.data.splines[0].bezier_points),'progress':route['Path Progress'],'frame':s.frame_current,'singleCamera':len([o for o in s.objects if o.type=='CAMERA'])==1}
