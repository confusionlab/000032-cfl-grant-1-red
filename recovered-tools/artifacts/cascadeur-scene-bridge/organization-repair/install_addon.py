import json,socket,shutil
from pathlib import Path
root=Path.cwd();artifact=root/'artifacts/cascadeur-scene-bridge/organization-repair'
installed=Path.home()/'Library/Application Support/Blender/5.2/scripts/addons/cascadeur_scene_bridge'
backup=artifact/'installed-addon-before-0.2.2'
if not backup.exists():shutil.copytree(installed,backup)
for source in (root/'blender/addons/cascadeur_scene_bridge').glob('*.py'):shutil.copy2(source,installed/source.name)
shutil.copy2(root/'docs/cascadeur-scene-bridge.md',installed/'README.md')
code='''import bpy,importlib,json
import cascadeur_scene_bridge as addon
from cascadeur_bridge import addon_info
assert addon_info.operation_completed
snapshot=lambda:{'file':bpy.data.filepath,'scene':bpy.context.scene.name,'frame':bpy.context.scene.frame_current,'objects':len(bpy.data.objects),'actions':len(bpy.data.actions),'cameras':len(bpy.data.cameras)}
before=snapshot()
addon.unregister()
for name in ('storage','transfer','return_animation'):
 module=importlib.import_module('cascadeur_scene_bridge.'+name);importlib.reload(module)
importlib.reload(addon);addon.register()
assert addon.CSB_OT_transfer.is_registered
assert addon.bl_info['version']==(0,2,2)
assert snapshot()==before
result={'version':addon.bl_info['version'],'scene_unchanged':True,'snapshot':before,'operator':bpy.ops.cascadeur_scene.transfer.get_rna_type().identifier}
'''
with socket.create_connection(('127.0.0.1',9876),timeout=30) as s:
 s.sendall(json.dumps({'type':'execute','code':code,'strict_json':True}).encode()+b'\0')
 data=b''
 while b'\0' not in data:
  block=s.recv(65536)
  if not block:break
  data+=block
response=json.loads(data.split(b'\0')[0]);(artifact/'addon-installation.json').write_text(json.dumps(response,indent=2));print(json.dumps(response,indent=2))
assert response['status']=='ok'
