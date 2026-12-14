import bpy,json
from pathlib import Path
from datetime import datetime
p=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/dance-crowd');test=json.loads((p/'test-result.json').read_text());verified=test['structuredContent']
assert not test.get('isError') and verified.get('variantsScaleFacingMatch') and verified.get('frames')
source=Path(bpy.data.filepath);backup=source.parent/'Backups'/('Simple Blender.before-dance-crowd.apply-live.'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.blend')
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True,compress=True,check_existing=False)
exec((p/'copy.py').read_text())
dance=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH040');camera=dance.camera;frame=dance.frame_current
bpy.context.view_layer.update();existing={o:o.matrix_basis.copy() for o in dance.objects}
class SIMPLE_OT_add_exit_crowd_to_dance(bpy.types.Operator):
 bl_idname='simple.add_exit_crowd_to_dance';bl_label='Add Exit Crowd to Dance';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  report=add_exit_crowd_to_dance();(p/'live-report.json').write_text(json.dumps(report,indent=2));return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_add_exit_crowd_to_dance);bpy.ops.simple.add_exit_crowd_to_dance()
assert dance.camera==camera and dance.frame_current==frame
assert all(max(abs(o.matrix_basis[r][c]-m[r][c]) for r in range(4) for c in range(4))<1e-6 for o,m in existing.items()),'Existing Dance transforms changed'
bpy.context.window.scene=dance;bpy.context.view_layer.update();crowd=bpy.data.objects['SH040_Dance.Crowd.AuthoredLayout']
points,attrs=sample_crowd(dance,crowd);assert len(points)>0
for o in bpy.context.selected_objects:o.select_set(False)
crowd.select_set(True);bpy.context.view_layer.objects.active=crowd
for a in bpy.context.screen.areas:
 if a.type=='PROPERTIES':
  a.spaces.active.pin_id=None
  try:a.spaces.active.context='MODIFIER'
  except TypeError:pass
 a.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
with bpy.context.temp_override(object=crowd,active_object=crowd):
 bpy.ops.wm.save_as_mainfile(filepath=str(p/'live-after.blend'),copy=True,compress=True,check_existing=False)
 bpy.ops.wm.save_mainfile()
result=dict(json.loads((p/'live-report.json').read_text()),peopleAtCurrentFrame=len(points),frame=frame,savedFile=bpy.data.filepath,liveBackup=str(backup),existingDanceObjectsPreserved=True,activeCamera=camera.name)
