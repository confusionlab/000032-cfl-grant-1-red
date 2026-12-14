"""Executed through Blender's visible Python Console after isolated QA."""
import bpy,json,shutil
from datetime import datetime
from pathlib import Path

ROOT=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/red-escape')
CANDIDATE=ROOT/'escape-v2.blend'
REPORT=json.loads((ROOT/'escape-v2.escape.json').read_text())
assert (ROOT/'verification.json').exists(),'Isolated verification must pass first'

class SIMPLE_OT_red_escape(bpy.types.Operator):
 bl_idname='simple.red_escape';bl_label='Red: Frantic escape run';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  scene=bpy.data.scenes['SH020_Movement']
  rig=next(o for o in scene.objects if o.get('sb_source_id')=='red.armature')
  ground=next(o for o in scene.objects if o.get('sb_source_id')=='ground.mesh')
  assert rig.get('sb_escape_revision')!='red-escape/1','Already applied'
  assert rig.data.get('sb_rig_revision')=='simple-character-legs/1'
  assert [scene.frame_start,scene.frame_end]==REPORT['frameRange']
  assert rig.animation_data.action.name==REPORT['previousAction'],'Red action changed during staging'
  assert scene.camera.parent is None
  stamp=datetime.now().strftime('%Y%m%d-%H%M%S');source=Path(bpy.data.filepath)
  backup=source.parent/'Backups';backup.mkdir(exist_ok=True)
  disk_backup=backup/f'Simple Blender.before-red-escape.disk.{stamp}.blend'
  live_backup=backup/f'Simple Blender.before-red-escape.live.{stamp}.blend'
  shutil.copy2(source,disk_backup)
  bpy.ops.wm.save_as_mainfile(filepath=str(live_backup),copy=True,check_existing=False,compress=True)
  with bpy.data.libraries.load(str(CANDIDATE),link=False) as (available,loaded):
   loaded.actions=[REPORT['action'],'SH020 · Escape tracking camera']
   loaded.texts=['SH020 · Red Escape']
  run,camera_action=loaded.actions
  rig.animation_data.action.use_fake_user=True
  rig.animation_data.action=run;rig.animation_data.action_slot=run.slots[0]
  for bone in rig.pose.bones:
   bone.rotation_mode='QUATERNION';bone.matrix_basis.identity()
  rig['sb_escape_revision']='red-escape/1'
  camera=scene.camera;camera.animation_data_create()
  if camera.animation_data.action:camera.animation_data.action.use_fake_user=True
  camera.animation_data.action=camera_action;camera.animation_data.action_slot=camera_action.slots[0]
  camera.rotation_mode='QUATERNION';camera.data.lens=REPORT['cameraLens']
  distance=REPORT['travelMeters'];depth=max(v.co.y for v in ground.data.vertices)-min(v.co.y for v in ground.data.vertices)
  ground.scale.y=max(ground.scale.y,(distance+60)/depth);ground.location.y=-distance/2;ground['sb_local_transform']=True
  scene.frame_set(scene.frame_current);context.view_layer.update()
  record={'file':str(source),'diskBackup':str(disk_backup),'liveBackup':str(live_backup),'runAction':run.name,'cameraAction':camera_action.name,'frame':scene.frame_current}
  (ROOT/'installed.json').write_text(json.dumps(record,indent=2))
  self.report({'INFO'},'Red escape run applied; original action and live edits backed up')
  return {'FINISHED'}

bpy.utils.register_class(SIMPLE_OT_red_escape)
bpy.ops.simple.red_escape()
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile()
print('RED_ESCAPE_INSTALLED',str(ROOT/'installed.json'))
