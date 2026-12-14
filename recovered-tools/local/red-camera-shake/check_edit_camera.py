import bpy,json
from pathlib import Path
p=Path('local/red-camera-shake');r=json.loads((p/'installed.json').read_text());bpy.ops.wm.open_mainfile(filepath=r['file'],use_scripts=False)
rows=[]
for scene in bpy.data.scenes:
 if scene.sequence_editor:
  for strip in scene.sequence_editor.strips:
   if strip.type=='SCENE':rows.append({'edit':scene.name,'strip':strip.name,'scene':strip.scene.name,'cameraOverride':strip.scene_camera.name if strip.scene_camera else None,'sceneCamera':strip.scene.camera.name if strip.scene.camera else None})
(p/'edit-camera-verification.json').write_text(json.dumps(rows,indent=2));print('EDIT_CAMERAS',json.dumps(rows),flush=True)
