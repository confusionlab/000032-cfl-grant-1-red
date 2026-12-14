import bpy,json,shutil
from pathlib import Path
from datetime import datetime

root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-fps-10')
class SIMPLE_OT_set_scene_fps_10(bpy.types.Operator):
 bl_idname='simple.set_scene_fps_10';bl_label='Set every scene to 10 fps';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  source=Path(bpy.data.filepath);folder=source.parent/'Backups';folder.mkdir(exist_ok=True)
  stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
  disk=folder/f'Simple Blender.before-10fps.disk.{stamp}.blend';live=folder/f'Simple Blender.before-10fps.live.{stamp}.blend'
  shutil.copy2(source,disk);bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,check_existing=False,compress=True)
  before={s.name:{'fps':s.render.fps,'fpsBase':s.render.fps_base,'frameRange':[s.frame_start,s.frame_end]} for s in bpy.data.scenes}
  for scene in bpy.data.scenes:scene.render.fps=10;scene.render.fps_base=1.
  report={'file':str(source),'diskBackup':str(disk),'liveBackup':str(live),'scenes':before,'newEffectiveFps':10,'keyframeNumbersPreserved':True}
  (root/'installed.json').write_text(json.dumps(report,indent=2))
  self.report({'INFO'},f'Set {len(before)} scenes to 10 fps')
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_set_scene_fps_10);bpy.ops.simple.set_scene_fps_10()
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type=('SEQUENCE_EDITOR' if area.x<10 else 'VIEW_3D') if area.height>400 else 'DOPESHEET_EDITOR'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'live-after.blend'),copy=True,check_existing=False,compress=True)
bpy.ops.wm.save_mainfile();print('ALL_SCENES_10_FPS')
