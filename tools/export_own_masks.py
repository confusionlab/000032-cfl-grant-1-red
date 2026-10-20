"""Export independent source silhouettes for fit/spill, without other-layer occlusion."""
import bpy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from render_context import use_render_branches
from bl_ext.user_default.custom_paint import guides,settings,roi
bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister();use_render_branches(bpy)
for l in s.paint_filter.layers:l.get_modifier().show_render=False;l.get_modifier().show_viewport=False
s.compositing_node_group=None;s.render.use_compositing=False;s.render.resolution_percentage=100;s.render.use_border=False;s.render.use_crop_to_border=False
mat=bpy.data.materials.new('EXPORT_OWN_SILHOUETTE');mat.use_nodes=True;mat.node_tree.nodes.clear();e=mat.node_tree.nodes.new('ShaderNodeEmission');e.inputs[0].default_value=(1,1,1,1);o=mat.node_tree.nodes.new('ShaderNodeOutputMaterial');mat.node_tree.links.new(e.outputs[0],o.inputs[0])
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();sources={o for l in s.paint_filter.layers for o in l.collection.all_objects if o.type=='MESH'}
baked={o:bpy.data.meshes.new_from_object(o.evaluated_get(dg),depsgraph=dg) for o in sources}
for o,mesh in baked.items():o.modifiers.clear();o.data=mesh;mesh.materials.clear();mesh.materials.append(mat)
for o in s.objects:
 if o.type=='MESH':o.hide_render=o not in sources
s.world=s.world.copy()
for n in s.world.node_tree.nodes:
 if n.type=='BACKGROUND':n.inputs['Color'].default_value=(0,0,0,1);n.inputs['Strength'].default_value=0
s.view_settings.view_transform='Raw';s.view_settings.exposure=0;s.view_settings.gamma=1;s.render.dither_intensity=0;s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8'
for l in s.paint_filter.layers:
 for o in sources:o.hide_render=o not in l.collection.all_objects[:]
 s.render.filepath=str(root/'public/shot'/('own-'+l.name.lower()+'.png'));bpy.ops.render.render(write_still=True);print('MASK_DONE',l.name,flush=True)
