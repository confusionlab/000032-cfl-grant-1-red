"""Compare the original brush bytes with the browser's linear brush export."""
import bpy, sys, numpy as np
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1], load_ui=False, use_scripts=False)
root=Path(__file__).resolve().parents[1]
cached=bpy.data.images.load(str(root/'public/shot/oil-atlas.exr'), check_existing=False)
values=np.empty(len(cached.pixels),np.float32);cached.pixels.foreach_get(values)
for name in ['Tradigital_Oil Paint','Tradigital_Oil Paint.001']:
    image=bpy.data.images.get(name)
    if not image:continue
    source=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(source)
    linear=np.where(source<=.04045,source/12.92,((source+.055)/1.055)**2.4)
    print('ORIGINAL_BRUSH',name,'float',image.is_float,'colorspace',image.colorspace_settings.name,'directRMSE',float(np.sqrt(np.mean((values-source)**2))),'sRGBDecodedRMSE',float(np.sqrt(np.mean((values-linear)**2))),flush=True)
