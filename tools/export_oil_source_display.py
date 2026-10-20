import bpy
from pathlib import Path
root=Path(__file__).resolve().parents[1];s=bpy.context.scene
s.view_settings.view_transform='AgX';s.view_settings.look='None';s.view_settings.exposure=0;s.view_settings.gamma=1
s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
image=bpy.data.images.load(str(root/'public/shot/source.exr'));image.save_render(str(root/'local/research/source-display.png'),scene=s)
print('UNPAINTED_DISPLAY_SOURCE_EXPORTED',flush=True)
