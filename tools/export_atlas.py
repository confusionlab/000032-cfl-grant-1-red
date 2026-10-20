"""Refresh only the full-precision atlas from a saved source, without rendering."""
import bpy,sys,argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);source=Path(a.source).resolve();output=Path(a.output).resolve()
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
s=bpy.context.scene;s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='16';s.render.image_settings.exr_codec='ZIP'
bpy.data.images['Tradigital_Oil Paint'].save_render(filepath=str(output/'oil-atlas.exr'),scene=s)
p=output/'shot.json';d=json.loads(p.read_text());d['brush']='oil-atlas.exr';p.write_text(json.dumps(d,indent=2))
print('FULL_PRECISION_ATLAS_READY',flush=True)
