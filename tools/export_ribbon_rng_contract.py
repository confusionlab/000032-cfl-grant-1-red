"""Independent installed-Blender node checks. No project file is opened/saved."""
import bpy,json,numpy as np
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=True)
ids=np.array([-2147449454,-2145687643,-123456789,-1,0,1,123456789,2147449454],np.int32)
mesh=bpy.data.meshes.new('ID fixture');mesh.from_pydata([(float(i),0,0) for i in range(len(ids))],[],[]);mesh.attributes.new('id','INT','POINT').data.foreach_set('value',ids)
obj=bpy.data.objects.new('Fixture',mesh);bpy.context.scene.collection.objects.link(obj)
ng=bpy.data.node_groups.new('Native ribbon random contract','GeometryNodeTree');ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
input=ng.nodes.new('NodeGroupInput');output=ng.nodes.new('NodeGroupOutput');geo=input.outputs[0];idnode=ng.nodes.new('GeometryNodeInputID')
for name,seed,kind in [('depth',1,'FLOAT'),('uv',2,'FLOAT'),('width',0,'FLOAT'),('reverse',0,'BOOLEAN')]:
 r=ng.nodes.new('FunctionNodeRandomValue');r.data_type=kind;r.inputs['Seed'].default_value=seed;ng.links.new(idnode.outputs['ID'],r.inputs['ID']);st=ng.nodes.new('GeometryNodeStoreNamedAttribute');st.data_type=kind;st.inputs['Name'].default_value=name;ng.links.new(geo,st.inputs['Geometry']);value=next(o for o in r.outputs if o.enabled and not o.is_unavailable);ng.links.new(value,st.inputs['Value']);geo=st.outputs[0]
ng.links.new(geo,output.inputs[0]);m=obj.modifiers.new('Fixture','NODES');m.node_group=ng;bpy.context.view_layer.update();result=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
rows=[{'id':int(i),**{k:result.attributes[k].data[j].value for k in ['depth','uv','width','reverse']}} for j,i in enumerate(ids)]
path=Path(__file__).resolve().parents[1]/'tests/fixtures/native-ribbon-random.json';path.write_text(json.dumps(rows,indent=2));print(rows,flush=True)
