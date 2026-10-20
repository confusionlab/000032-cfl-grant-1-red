"""Capture the actual RENDER depsgraph to validate exported calibration geometry."""
import bpy,sys,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
from bl_ext.user_default.custom_paint import guides,settings,roi
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister()

material=bpy.data.materials['Tradigital Oil Paint'];node=material.node_tree.nodes['Group.004'];shader=node.node_tree.copy();node.node_tree=shader
random=next(n for n in shader.nodes if n.type=='ATTRIBUTE' and n.attribute_name=='Random');emission=shader.nodes.new('ShaderNodeEmission');shader.links.new(random.outputs['Vector'],emission.inputs['Color']);shader.links.new(emission.outputs[0],shader.nodes['Mix Shader.003'].inputs[2])
s.compositing_node_group=None;s.render.use_compositing=False;s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8';s.render.resolution_percentage=100;s.render.filepath=str(root/'local/reference-visibility.png');bpy.ops.render.render(write_still=True)
