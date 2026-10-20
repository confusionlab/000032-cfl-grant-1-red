"""Unpainted lighting with the world seen by transmission rays, not the white
camera-only emission. Original camera lighting stays separate. No .blend saved.
"""
import bpy,sys,argparse,json,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);root=Path(a.output).resolve();manifest_path=root/'original.json';manifest=json.loads(manifest_path.read_text());backup=Path(__file__).resolve().parents[1]/'local/original-demo/before-transmission-manifest.json'
if not backup.exists():shutil.copy2(manifest_path,backup)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False)
for image in bpy.data.images:
 if 'anniversary_lounge' in image.name:image.filepath=str(root/'original/anniversary_lounge_2k.hdr');image.reload()
for obj in bpy.data.objects:
 if any(m.type=='NODES' and m.node_group and m.node_group.name.startswith(('Live Paint Filter','Custom Paint Filter')) for m in obj.modifiers):obj.hide_render=True
for shot in manifest['shots']:
 scene=bpy.data.scenes[shot['id']];bpy.context.window.scene=scene;scene.world=scene.world.copy();world=scene.world.node_tree;changed=0
 for node in world.nodes:
  if node.type=='LIGHT_PATH':
   for link in list(node.outputs['Is Camera Ray'].links):
    destination=link.to_socket;world.links.remove(link);destination.default_value=0.;changed+=1
 if not changed:raise RuntimeError('Expected original camera-only world branch')
 print('TRANSMISSION_WORLD',scene.name,'engine',scene.render.engine,'look',scene.view_settings.look,'exposure',scene.view_settings.exposure,flush=True)
 scene.compositing_node_group=None;scene.render.use_compositing=False;scene.render.resolution_percentage=100;scene.render.use_border=False;scene.render.use_crop_to_border=False;scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_mode='RGBA';scene.render.image_settings.color_depth='16';scene.render.image_settings.exr_codec='ZIP';sphere=scene.objects.get('Sphere')
 for frame in shot['frames']:
  if a.preview and frame['frame']!=(25 if scene.name=='dance' else 94):continue
  scene.frame_set(frame['frame']);bpy.context.view_layer.update()
  for enabled in ([False,True] if sphere else [False]):
   if sphere:sphere.hide_render=not enabled
   relative=f'original-transmission/{scene.name}/{frame["frame"]:04d}'+('-sphere' if enabled else '')+'.exr';dest=root/relative;dest.parent.mkdir(parents=True,exist_ok=True)
   if not dest.exists():scene.render.filepath=str(dest);bpy.ops.render.render(write_still=True)
   frame['pigmentLighting' if enabled else 'transmissionLighting']=relative;print('UNPAINTED_TRANSMISSION_LIGHTING',scene.name,frame['frame'],enabled,flush=True)
 manifest['pigmentLightingContext']='unpainted-transmission-world';temp=root/'original.json.tmp';temp.write_text(json.dumps(manifest,indent=2));temp.replace(manifest_path)
