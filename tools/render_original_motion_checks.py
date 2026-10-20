"""Native motion spot checks; comparison outputs only, source never saved."""
import argparse, sys
from pathlib import Path
import bpy
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--out',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False)
for image in bpy.data.images:
    if 'anniversary_lounge' in image.name:
        image.filepath=str(Path(__file__).resolve().parents[1]/'public/animation/original/anniversary_lounge_2k.hdr');image.reload()
for name,frame in [('dance',1),('dance',80),('hug',120),('hug',137)]:
    scene=bpy.data.scenes[name];bpy.context.window.scene=scene;scene.frame_set(frame)
    if scene.objects.get('Sphere'):scene.objects['Sphere'].hide_render=False
    scene.render.resolution_percentage=100;scene.render.use_border=False;scene.render.use_crop_to_border=False
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
    dest=out/f'{name}-{frame:04d}{"-sphere" if name=="hug" else ""}.png'
    if dest.exists():continue
    scene.render.filepath=str(dest);bpy.ops.render.render(write_still=True)
    print('NATIVE_MOTION_CHECK',name,frame,flush=True)
