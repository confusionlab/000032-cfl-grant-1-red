"""Export matching render-density geometry and pre-compositor reference.

Run only in an isolated Blender process. No .blend is saved and no project
defaults are written. Calibration geometry is explicitly separate from the
live browser generator.
"""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('--source', required=True)
p.add_argument('--output', required=True)
p.add_argument('--diagnostics', action='store_true')
args = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
out = Path(args.output).resolve()
out.mkdir(parents=True, exist_ok=True)
from bl_ext.user_default.custom_paint import guides, settings, roi
sys.path.insert(0,str(Path(__file__).resolve().parent))
from render_context import use_render_branches
bpy.ops.wm.open_mainfile(filepath=str(Path(args.source).resolve()), load_ui=False)
s = bpy.context.scene
roi.set_region(s, (0, 0, 1, 1), False)
settings.sync_scene(s)
guides.ensure_current(s)
guides.unregister()
print('RENDER_CONTEXT',use_render_branches(bpy),flush=True)
for layer in s.paint_filter.layers:
    mod = layer.get_modifier()
    values = settings.effective(s, layer)
    socket = next(x for x in mod.node_group.interface.items_tree if x.name == 'Viewport Density' and x.in_out == 'INPUT')
    mod.properties.inputs[socket.identifier]['value'] = values['Render Density']
    mod.show_viewport = True
    mod.show_render = True
    layer.effect_object.update_tag()
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
inv = np.array(s.camera.matrix_world.inverted())
projection = np.array(s.camera.calc_matrix_camera(dg, x=s.render.resolution_x, y=s.render.resolution_y))


def attr(mesh, name, width):
    a = mesh.attributes.get(name)
    if not a:
        return np.zeros((len(mesh.vertices), width), np.float32)
    size = 4 if a.data_type in {'FLOAT_COLOR', 'BYTE_COLOR'} else 3 if a.data_type == 'FLOAT_VECTOR' else 1
    v = np.empty(len(a.data) * size, np.float32)
    a.data.foreach_get('color' if size == 4 else 'vector' if size == 3 else 'value', v)
    v = v.reshape(-1, size)
    if a.domain in {'FACE', 'CORNER'}:
        if a.domain == 'FACE':
            v = np.repeat(v, [p.loop_total for p in mesh.polygons], axis=0)
        points = np.zeros((len(mesh.vertices), size), np.float32)
        points[[x.vertex_index for x in mesh.loops]] = v
        v = points
    return v[:, :width] if size >= width else np.repeat(v, width, axis=1)


meta = {'schema': 'custom-paint-calibration/1', 'layers': [], 'cameraInverse':inv.T.reshape(-1).tolist(),'projection': projection.T.reshape(-1).tolist(), 'resolution': [s.render.resolution_x, s.render.resolution_y]}
for layer in s.paint_filter.layers:
    mesh = layer.effect_object.evaluated_get(dg).data
    pos = attr(mesh, 'position', 3)
    pos.astype(np.float32).tofile(out/(layer.name.lower()+'-world.bin'))
    pos = pos @ inv[:3, :3].T + inv[:3, 3]
    clip = np.concatenate([pos, np.ones((len(pos), 1))], axis=1) @ projection.T
    anchor = attr(mesh, 'PositionX', 3) @ inv[:3, :3].T + inv[:3, 3]
    uv = attr(mesh, 'UVMap', 3)
    packed = np.concatenate([clip[:, :2] / clip[:, 3:4], -pos[:, 2:3], uv[:, :2], anchor, attr(mesh, 'Random', 3), attr(mesh, 'HSV', 4), attr(mesh, 'Opacity', 1)], axis=1).astype(np.float32)
    mesh.calc_loop_triangles()
    indices = np.array([list(t.vertices) for t in mesh.loop_triangles], np.uint32)
    packed.tofile(out / (layer.name.lower() + '-vertices.bin'))
    indices.tofile(out / (layer.name.lower() + '-indices.bin'))
    meta['layers'].append({'name': layer.name,'worldPositions':layer.name.lower()+'-world.bin', 'vertices': layer.name.lower() + '-vertices.bin', 'indices': layer.name.lower() + '-indices.bin', 'stride': 16, 'vertexCount': len(pos), 'density': settings.effective(s, layer)['Render Density'], 'firstHSV': attr(mesh, 'HSV', 4)[0].tolist()})
    print('CALIBRATION_LAYER', layer.name, len(pos), flush=True)
(out / 'calibration.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
s.render.resolution_percentage = 100
s.render.use_border = False
s.render.use_crop_to_border = False
s.compositing_node_group = None
s.render.use_compositing = False
s.render.image_settings.file_format = 'OPEN_EXR'
s.render.image_settings.color_depth = '16'
s.render.filepath = str(out / 'paint-linear.exr')
bpy.ops.render.render(write_still=True)
s.render.image_settings.file_format = 'PNG'
s.render.image_settings.color_depth = '8'
bpy.data.images['Render Result'].save_render(str(out / 'reference-prepost.png'), scene=s)
print('CALIBRATION_DONE', flush=True)
if args.diagnostics:
    mat=bpy.data.materials['Tradigital Oil Paint']
    group=mat.node_tree.nodes['Group.004']
    local=group.node_tree.copy();group.node_tree=local
    ref=local.nodes['Refraction BSDF.013']
    for link in list(ref.inputs['Color'].links):local.links.remove(link)
    ref.inputs['Color'].default_value=(1,1,1,1)
    local.nodes['Emission.001'].inputs['Strength'].default_value=0
    s.render.filepath=str(out/'reference-source-sample.png')
    bpy.ops.render.render(write_still=True)
    emission=local.nodes.new('ShaderNodeEmission')
    local.links.new(local.nodes['Mix.010'].outputs[2],emission.inputs['Color'])
    local.links.new(emission.outputs[0],local.nodes['Mix Shader.003'].inputs[2])
    s.render.filepath=str(out/'reference-factor.png')
    bpy.ops.render.render(write_still=True)
    print('CALIBRATION_DIAGNOSTICS_DONE',flush=True)
