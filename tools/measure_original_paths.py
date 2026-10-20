"""Independent native ribbon measurements for validation, never app inputs.

Opens the original read-only and writes JSON measurements; no blend is saved.
"""
import argparse, json, sys
from pathlib import Path
import bpy
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('--source', required=True)
p.add_argument('--output', required=True)
p.add_argument('--scene', default='dance')
p.add_argument('--frame', type=int, default=25)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
bpy.ops.wm.open_mainfile(filepath=a.source, load_ui=False, use_scripts=False)
sys.path.insert(0, str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy)
s = bpy.data.scenes[a.scene]
bpy.context.window.scene = s
s.frame_set(a.frame)
for obj in s.objects:
    if 'PAINTFILTER_LAYER' in obj.name:
        obj.hide_viewport = False
        for mod in obj.modifiers:
            mod.show_viewport = True
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
camera = np.array(s.camera.matrix_world.inverted())
projection = np.array(s.camera.calc_matrix_camera(dg, x=s.render.resolution_x, y=s.render.resolution_y))
result = {}
for obj in s.objects:
    if 'PAINTFILTER_LAYER' not in obj.name:
        continue
    ev = obj.evaluated_get(dg)
    mesh = ev.to_mesh()
    count = len(mesh.vertices)
    ids = np.empty(count, np.int32)
    mesh.attributes['Stroke ID'].data.foreach_get('value', ids)
    pos = np.empty(count * 3, np.float32)
    mesh.vertices.foreach_get('co', pos)
    view = np.c_[pos.reshape(-1, 3), np.ones(count)] @ camera.T
    clip = view @ projection.T
    uv = (clip[:, :2] / clip[:, 3:4] + 1) * .5
    uv[:, 0] *= s.render.resolution_x / s.render.resolution_y
    unique, starts, counts = np.unique(ids, return_index=True, return_counts=True)
    random_attr=mesh.attributes['Random'];random_values=np.empty(len(random_attr.data)*3,np.float32);random_attr.data.foreach_get('vector',random_values);random_values=random_values.reshape(-1,3)
    if random_attr.domain=='FACE':
        loop_vertices=np.empty(len(mesh.loops),np.int32);mesh.loops.foreach_get('vertex_index',loop_vertices)
        totals=np.empty(len(mesh.polygons),np.int32);mesh.polygons.foreach_get('loop_total',totals)
        per_vertex=np.zeros((count,3),np.float32);per_vertex[loop_vertices]=np.repeat(random_values,totals,axis=0);random_values=per_vertex
    first_stroke = next(int(start) for start, amount in zip(starts, counts) if amount == 60)
    uv_attr = mesh.attributes.get('UVMap')
    uv_values = np.empty(len(uv_attr.data) * 3, np.float32)
    uv_attr.data.foreach_get('vector', uv_values)
    uv_values = uv_values.reshape(-1, 3)
    if uv_attr.domain == 'CORNER':
        vertex_indices = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get('vertex_index', vertex_indices)
        point_uv = np.zeros((count, 3), np.float32)
        point_uv[vertex_indices] = uv_values
        uv_values = point_uv
    print('NATIVE_RIBBON_UV', obj.name, uv_attr.domain, uv_values[first_stroke:first_stroke + 15].tolist(), flush=True)
    rows = []
    for ident, start, amount in zip(unique, starts, counts):
        if amount != 60:
            continue
        ribbon = uv[start:start + 60].reshape(12, 5, 2)
        rows.append({'id': int(ident) & 0xffffffff,
                     'random': random_values[start].tolist(),
                     'path': ribbon.mean(axis=1).tolist(),
                     'width': float(np.median(np.linalg.norm(ribbon[:, 0] - ribbon[:, -1], axis=1))),
                     'paintDepth': float(np.median(-view[start:start + 60, 2])),
                     'anchor': list(mesh.attributes['PositionX'].data[start].vector)})
    result['Main' if obj.name.startswith('Main') else 'Env'] = rows
    for ident, start, amount in zip(unique, starts, counts):
        if amount == 60:
            continue
        attrs = {}
        for name in ['PositionX', 'HSV', 'Canvas', 'Canvas Color', 'Canvas Texture', 'Back Plane', 'Random']:
            attr = mesh.attributes.get(name)
            if not attr:
                continue
            value = attr.data[start if attr.domain == 'POINT' else 0]
            attrs[name] = list(value.vector) if hasattr(value, 'vector') else list(value.color) if hasattr(value, 'color') else value.value
        print('NATIVE_EXTRA_GEOMETRY', obj.name, int(ident), amount, 'view', view[start].tolist(), 'attributes', json.dumps(attrs), flush=True)
    print('NATIVE_PATH_MEASUREMENTS', obj.name, len(rows), flush=True)
    ev.to_mesh_clear()
Path(a.output).write_text(json.dumps(result), encoding='utf8')
