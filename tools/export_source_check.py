"""Isolate source lighting from paint geometry for material parity checks."""
import bpy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from render_context import use_render_branches
from bl_ext.user_default.custom_paint import guides
bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
guides.unregister();use_render_branches(bpy)
s=bpy.context.scene
for layer in s.paint_filter.layers:layer.effect_object.hide_render=True
s.compositing_node_group=None;s.render.use_compositing=False;s.render.resolution_percentage=100;s.render.use_border=False
s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_depth='16';s.render.filepath=str(root/'public/calibration/source-clean.exr')
bpy.ops.render.render(write_still=True)
s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8'
bpy.data.images['Render Result'].save_render(str(root/'public/calibration/source-clean.png'),scene=s)
old=bpy.data.images.load(str(root/'public/shot/source.exr'))
old.save_render(str(root/'public/calibration/source-old.png'),scene=s)
print('SOURCE_CHECK_DONE',flush=True)
