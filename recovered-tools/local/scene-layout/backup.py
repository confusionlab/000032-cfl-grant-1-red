import bpy,shutil
from pathlib import Path
from datetime import datetime
source=Path(bpy.data.filepath);folder=source.parent/'Backups';folder.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
live=folder/f'Simple Blender.before-scene-layout.live.{stamp}.blend';disk=folder/f'Simple Blender.before-scene-layout.disk.{stamp}.blend'
shutil.copy2(source,disk)
mesh=next((o for o in bpy.context.scene.objects if o.type=='MESH'),None)
with bpy.context.temp_override(object=mesh,active_object=mesh):bpy.ops.wm.save_as_mainfile(filepath=str(live),copy=True,check_existing=False,compress=True)
result={'source':str(source),'liveBackup':str(live),'diskBackup':str(disk)}
