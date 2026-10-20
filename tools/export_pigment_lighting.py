"""Export unpainted Sphere-on lighting. Never exports finished paint or saves .blend."""
import bpy,sys,argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);root=Path(a.output).resolve()
bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),load_ui=False,use_scripts=False)
for image in bpy.data.images:
 if 'anniversary_lounge' in image.name:image.filepath=str(root/'original/anniversary_lounge_2k.hdr');image.reload()
for obj in bpy.data.objects:
 if any(m.type=='NODES' and m.node_group and m.node_group.name.startswith(('Live Paint Filter','Custom Paint Filter')) for m in obj.modifiers):obj.hide_render=True
manifest=json.loads((root/'original.json').read_text());shot=next(s for s in manifest['shots'] if s['id']=='hug');scene=bpy.data.scenes['hug'];bpy.context.window.scene=scene;scene.objects['Sphere'].hide_render=False
scene.compositing_node_group=None;scene.render.use_compositing=False;scene.render.resolution_percentage=100;scene.render.use_border=False;scene.render.use_crop_to_border=False
scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_mode='RGBA';scene.render.image_settings.color_depth='16';scene.render.image_settings.exr_codec='ZIP'
for frame in shot['frames']:
 if a.preview and frame['frame']!=94:continue
 path=f'original/hug/{frame["frame"]:04d}-pigment.exr';dest=root/path
 if not dest.exists():scene.frame_set(frame['frame']);scene.render.filepath=str(dest);bpy.ops.render.render(write_still=True)
 frame['pigmentLighting']=path;print('UNPAINTED_PIGMENT_LIGHTING',frame['frame'],flush=True)
manifest['pigmentSource']='Separate unpainted original lighting with the animated Sphere visible. It supplies color only; all paint geometry and effects are generated in Three.js.'
temp=root/'original.json.tmp';temp.write_text(json.dumps(manifest,indent=2),encoding='utf8');temp.replace(root/'original.json')
print('PIGMENT_LIGHTING_EXPORTED',flush=True)
