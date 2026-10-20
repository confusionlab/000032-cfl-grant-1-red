"""Build an independent Blender GN fixture for browser RNG conformance."""
import bpy,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
from bl_ext.user_default.custom_paint import guides
bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
guides.unregister()
s=bpy.context.scene
for l in s.paint_filter.layers:l.get_modifier().show_viewport=False
aspect=s.render.resolution_x/s.render.resolution_y
mesh=s['cfl_contour_guide'].data.copy()
for v in mesh.vertices:v.co.x*=aspect
obj=bpy.data.objects.new('RNG contract',mesh);s.collection.objects.link(obj)
ng=bpy.data.node_groups.new('RNG contract','GeometryNodeTree')
ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
i=ng.nodes.new('NodeGroupInput');o=ng.nodes.new('NodeGroupOutput')
d=ng.nodes.new('GeometryNodeDistributePointsOnFaces');d.distribute_method='RANDOM';d.inputs['Density'].default_value=10240
ng.links.new(i.outputs[0],d.inputs['Mesh'])
geo=d.outputs['Points'];ids=ng.nodes.new('GeometryNodeInputID')
for channel in [11,23,37,43]:
 r=ng.nodes.new('FunctionNodeRandomValue');r.data_type='FLOAT';r.inputs['Seed'].default_value=channel;ng.links.new(ids.outputs['ID'],r.inputs['ID'])
 st=ng.nodes.new('GeometryNodeStoreNamedAttribute');st.data_type='FLOAT';st.inputs['Name'].default_value='shape'+str(channel);ng.links.new(geo,st.inputs['Geometry']);ng.links.new(r.outputs['Value'],st.inputs['Value']);geo=st.outputs[0]
w=ng.nodes.new('ShaderNodeTexWhiteNoise');w.noise_dimensions='1D';ng.links.new(ids.outputs['ID'],w.inputs['W'])
st=ng.nodes.new('GeometryNodeStoreNamedAttribute');st.data_type='FLOAT_VECTOR';st.inputs['Name'].default_value='style';ng.links.new(geo,st.inputs['Geometry']);ng.links.new(w.outputs['Color'],st.inputs['Value']);geo=st.outputs[0]
v=ng.nodes.new('GeometryNodePointsToVertices');ng.links.new(geo,v.inputs['Points']);ng.links.new(v.outputs['Mesh'],o.inputs[0])
m=obj.modifiers.new('Test','NODES');m.node_group=ng
bpy.context.view_layer.update();result=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
points=[{'x':v.co.x/aspect,'y':v.co.y,'id':a.value & 0xffffffff,'shape':[result.attributes['shape'+str(c)].data[j].value for c in [11,23,37,43]],'style':list(result.attributes['style'].data[j].vector)} for j,(v,a) in enumerate(zip(result.vertices,result.attributes['id'].data))]
dest=root/'tests/fixtures';dest.mkdir(exist_ok=True)
(dest/'blender-seeds.json').write_text(json.dumps({'aspect':aspect,'width':160,'height':84,'density':10240,'seed':0,'count':len(points),'samples':points[:100]},indent=2),encoding='utf-8')
print('RNG_CONTRACT',len(points),flush=True)
