import bpy,json
from pathlib import Path
from datetime import datetime
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/exit-camera-rigs');test=json.loads((p/'test-result.json').read_text());verified=test['structuredContent']
assert not test.get('isError') and verified.get('framesVerified') and verified['maximumRelativeCameraMatrixError']<.0001
source_file=Path(bpy.data.filepath);backup=source_file.parent/'Backups'/('Simple Blender.before-exit-cameras.apply-live.'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.blend')
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True,compress=True,check_existing=False)
exec((p/'port.py').read_text())
source=scene_by_id('SH040');dest=scene_by_id('SH030');before_frames=(source.frame_current,dest.frame_current);before_range=(dest.frame_start,dest.frame_end,dest.render.fps,dest.render.fps_base)
original={o:(o.matrix_basis.copy(),o.animation_data.action if o.animation_data else None) for o in dest.objects}
class SIMPLE_OT_port_dance_cameras_to_exit(bpy.types.Operator):
 bl_idname='simple.port_dance_cameras_to_exit';bl_label='Port Dance Camera Rigs and Cuts to Exit';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  report=port_cameras();(p/'live-report.json').write_text(json.dumps(report,indent=2));return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_port_dance_cameras_to_exit);bpy.ops.simple.port_dance_cameras_to_exit()
assert before_frames==(source.frame_current,dest.frame_current)
assert before_range==(dest.frame_start,dest.frame_end,dest.render.fps,dest.render.fps_base)
for obj,(matrix,action) in original.items():
 assert max(abs(obj.matrix_basis[r][c]-matrix[r][c]) for r in range(4) for c in range(4))<1e-6,('Existing Exit object changed',obj.name)
 assert (obj.animation_data.action if obj.animation_data else None)==action
bpy.context.window.scene=dest;bpy.context.view_layer.update();orbit=bpy.data.objects['SH030_Exit.Camera.Black.Orbit']
for obj in bpy.context.selected_objects:obj.select_set(False)
orbit.select_set(True);bpy.context.view_layer.objects.active=orbit
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':area.spaces.active.use_local_camera=False
 if area.type=='PROPERTIES':area.spaces.active.pin_id=None;area.spaces.active.context='OBJECT'
 area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
body=next(o for o in dest.objects if o.get('sb_source_id')=='red.mesh')
with bpy.context.temp_override(object=body,active_object=body):
 bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,compress=True,check_existing=False)
 bpy.ops.wm.save_mainfile()
result=dict(json.loads((p/'live-report.json').read_text()),savedFile=bpy.data.filepath,liveBackup=str(backup),frame=dest.frame_current,activeCamera=dest.camera.name,exitCharactersAndCrowdPreserved=True,selectedObject=orbit.name)
