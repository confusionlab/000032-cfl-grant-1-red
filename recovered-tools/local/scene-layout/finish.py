import bpy,json
from pathlib import Path
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-layout');s=bpy.data.scenes['Running'];bpy.context.window.scene=s;bpy.context.view_layer.update();obj=bpy.data.objects['Running.Crowd.CameraPopulation'];mod=obj.modifiers[0];group=mod.node_group
order=['Camera','Density','View Distance','Distance Falloff','Seed','Character Source','Pick Character','Character Scale','Scale Variation','Facing Angle','Facing Variation','Frame Margin','Cell Spacing','Floor Height']
for index,name in enumerate(order):
 item=next(i for i in group.interface.items_tree if i.item_type=='SOCKET' and i.in_out=='INPUT' and i.name==name);group.interface.move(item,index)
group.update_tag();obj.update_tag();bpy.context.view_layer.update()
settings={i.name:getattr(mod.properties.inputs,i.identifier) for i in group.interface.items_tree if i.item_type=='SOCKET' and i.in_out=='INPUT'}
assert settings['Camera'].value==s.camera
settings['Points Only'].value=True;obj.update_tag();bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();e=obj.evaluated_get(dg);mesh=e.to_mesh()
count=len(mesh.vertices);zerr=max(abs(v.co.z) for v in mesh.vertices);e.to_mesh_clear();assert count>100 and zerr<1e-6
settings['Points Only'].value=False;obj.update_tag();bpy.context.view_layer.update()
for selected in bpy.context.selected_objects:selected.select_set(False)
obj.select_set(True);bpy.context.view_layer.objects.active=obj
for area in bpy.context.screen.areas:
 if area.type=='PROPERTIES':area.spaces.active.context='MODIFIER'
 area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
with bpy.context.temp_override(object=obj,active_object=obj):
 bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,check_existing=False,compress=True)
 bpy.ops.wm.save_mainfile()
result={'savedFile':bpy.data.filepath,'sceneNames':[bpy.data.scenes.get(n).name for n in ['Running','Exit','Dance']],'selected':obj.name,'currentFrame':s.frame_current,'runningFloorPeople':count,'floorHeightError':zerr,'controls':order,'danceObjects':[(o.name,o.get('sb_source_id')) for o in bpy.data.scenes['Dance'].objects],'sceneStrips':[(st.name,st.scene.name,st.frame_final_start,st.frame_final_end,st.channel) for st in bpy.data.scenes['00_EDIT'].sequence_editor.strips if st.type=='SCENE']}
