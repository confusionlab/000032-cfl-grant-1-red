"""Extract an original packed canvas tile; source brush data, no rendered paint."""
import bpy,sys,numpy as np
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False)
im=next(i for i in bpy.data.images if i.name.startswith('DAUB') and 'Backgrounds' in i.name and not i.name.endswith('.001'))
w,h=im.size;pixels=np.empty(w*h*4,np.float32);im.pixels.foreach_get(pixels);tile=np.ascontiguousarray(pixels.reshape(h,w,4)[:h//3,2*w//3:,:])
copy=bpy.data.images.new('Export Stucco',w//3,h//3,float_buffer=True);copy.colorspace_settings.name='Non-Color';copy.pixels.foreach_set(tile.ravel());copy.update()
s=bpy.context.scene;s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='16';s.render.image_settings.exr_codec='ZIP';copy.save_render(filepath=str(Path(a[1]).resolve()),scene=s)
print('ORIGINAL_CANVAS_EXPORTED',w//3,h//3,flush=True)
