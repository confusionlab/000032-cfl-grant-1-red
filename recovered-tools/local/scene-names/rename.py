import bpy,json,shutil
from pathlib import Path
from datetime import datetime
wanted={'SH020':'SH020_Running','SH030':'SH030_Exit','SH040':'SH040_Dance'}
scenes={sid:next(s for s in bpy.data.scenes if s.get('sb_shot_id')==sid) for sid in wanted}
for sid,name in wanted.items():
 existing=bpy.data.scenes.get(name)
 assert existing is None or existing==scenes[sid],('Name belongs to another scene',name)
source=Path(bpy.data.filepath);assert source.is_file()
folder=source.parent/'Backups';folder.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
live=folder/f'Simple Blender.before-scene-names.live.{stamp}.blend';disk=folder/f'Simple Blender.before-scene-names.disk.{stamp}.blend'
shutil.copy2(source,disk)
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,compress=True,check_existing=False)
old_names={sid:s.name for sid,s in scenes.items()}
strip_states=[(st,st.frame_start,st.frame_final_start,st.frame_final_end,st.channel) for s in bpy.data.scenes if s.sequence_editor for st in s.sequence_editor.strips]
class SIMPLE_OT_consistent_scene_names(bpy.types.Operator):
 bl_idname='simple.consistent_scene_names';bl_label='Consistent Shot Scene Names';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  for sid,s in scenes.items():s.name=wanted[sid]
  for s in bpy.data.scenes:
   if not s.sequence_editor:continue
   for st in s.sequence_editor.strips:
    if st.type=='SCENE' and st.scene and st.scene.get('sb_shot_id') in wanted:st.name=st.scene.name
  return {'FINISHED'}
bpy.utils.register_class(SIMPLE_OT_consistent_scene_names);bpy.ops.simple.consistent_scene_names()
for st,start,first,last,channel in strip_states:assert (st.frame_start,st.frame_final_start,st.frame_final_end,st.channel)==(start,first,last,channel)
for sid,name in wanted.items():assert scenes[sid].name==name
for area in bpy.context.screen.areas:area.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_mainfile()
result={'renamed':[(old_names[sid],s.name) for sid,s in scenes.items()],'shotScenes':[(s.get('sb_shot_id'),s.name) for s in bpy.data.scenes if s.get('sb_shot')],'savedFile':bpy.data.filepath,'liveBackup':str(live),'diskBackup':str(disk),'allStripTimingPreserved':True}
