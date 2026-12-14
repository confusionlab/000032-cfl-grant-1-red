import bpy,shutil
from pathlib import Path
from datetime import datetime
source=Path(bpy.data.filepath);folder=source.parent/'Backups';folder.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S');live=folder/f'Simple Blender.before-dance-crowd.live.{stamp}.blend';disk=folder/f'Simple Blender.before-dance-crowd.disk.{stamp}.blend'
shutil.copy2(source,disk)
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,compress=True,check_existing=False)
s=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH030');crowd=next(o for o in s.objects if o.get('sb_source_id')=='crowd.scatter' and not o.hide_render and not o.hide_viewport)
result={'source':str(source),'liveBackup':str(live),'diskBackup':str(disk),'crowd':crowd.name,'crowdAction':crowd.animation_data.action.name if crowd.animation_data and crowd.animation_data.action else None,'parentAction':crowd.parent.animation_data.action.name if crowd.parent and crowd.parent.animation_data and crowd.parent.animation_data.action else None,'parentAncestor':crowd.parent.parent.name if crowd.parent and crowd.parent.parent else None,'constraints':[(c.name,c.type) for c in crowd.constraints],'modifiers':[(m.name,m.type) for m in crowd.modifiers]}
