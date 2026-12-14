import bpy
s=bpy.data.scenes['SH020_Movement'];route=bpy.data.objects['SH020.Red.RunPath'];body=next(o for o in s.objects if o.get('sb_source_id')=='red.mesh')
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D' and area.spaces.active.region_3d.view_perspective!='CAMERA':
  region=next(r for r in area.regions if r.type=='WINDOW')
  with bpy.context.temp_override(area=area,region=region):bpy.ops.view3d.view_selected(use_all_regions=False)
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
with bpy.context.temp_override(object=body,active_object=body):bpy.ops.wm.save_mainfile()
result={'saved':bpy.data.filepath,'selected':bpy.context.active_object.name,'mode':bpy.context.mode,'readyToEdit':bpy.context.active_object==route}
