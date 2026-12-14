import bpy, json
from pathlib import Path
out = Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/person-crowd')
people = bpy.data.collections['People.001']
dg = bpy.context.evaluated_depsgraph_get()
report = {'file': bpy.data.filepath, 'scene': bpy.context.scene.name, 'frame': bpy.context.scene.frame_current, 'objects': [], 'scatters': []}
for obj in people.objects:
    evaluated = obj.evaluated_get(dg)
    mesh = evaluated.to_mesh()
    report['objects'].append({'name':obj.name, 'vertices':len(obj.data.vertices), 'evaluatedVertices':len(mesh.vertices), 'dimensions':list(evaluated.dimensions), 'matrix':[list(r) for r in obj.matrix_world], 'modifiers':[(m.name,m.type) for m in obj.modifiers], 'materials':[s.material.name if s.material else None for s in obj.material_slots], 'bounds':[list(v) for v in evaluated.bound_box]})
    evaluated.to_mesh_clear()
for obj in bpy.data.objects:
    for mod in obj.modifiers:
        if mod.type == 'NODES' and mod.node_group and ('cat' in obj.name or 'Scatter' in obj.name):
            report['scatters'].append({'object':obj.name,'group':mod.node_group.name,'nodes':[{'name':n.name,'type':n.bl_idname,'defaults':{s.name:str(s.default_value) for s in n.inputs if hasattr(s,'default_value')}} for n in mod.node_group.nodes],'links':[(l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name) for l in mod.node_group.links]})
bpy.data.libraries.write(str(out/'people-live.blend'), {people}, path_remap='ABSOLUTE', fake_user=True, compress=True)
(out/'capture.json').write_text(json.dumps(report,indent=2))
print('PEOPLE_CAPTURED',len(people.objects))
