"""Reference the actual shader-decoded atlas, to test texture color space."""
import bpy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from render_context import use_render_branches
from bl_ext.user_default.custom_paint import guides
bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
guides.unregister();use_render_branches(bpy)
s=bpy.context.scene
mat=bpy.data.materials['Tradigital Oil Paint'];group=mat.node_tree.nodes['Group.004'];local=group.node_tree.copy();group.node_tree=local
emission=local.nodes.new('ShaderNodeEmission')
texture=local.nodes['Separate Color'].inputs['Color'].links[0].from_socket
local.links.new(texture,emission.inputs['Color']);local.links.new(emission.outputs[0],local.nodes['Mix Shader.003'].inputs[2])
s.compositing_node_group=None;s.render.use_compositing=False;s.render.resolution_percentage=100;s.render.use_border=False
s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_depth='16';s.render.filepath=str(root/'public/calibration/reference-atlas.exr')
bpy.ops.render.render(write_still=True)
s.view_settings.view_transform='Standard';s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8'
bpy.data.images['Render Result'].save_render(str(root/'public/calibration/reference-atlas.png'),scene=s)
print('ATLAS_CHECK_DONE',flush=True)
