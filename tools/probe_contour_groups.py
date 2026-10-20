import bpy,sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
for name in ['.Pixelsize Resample Curve','.Boundary Edge','.Screenspace Raycast']:
 g=bpy.data.node_groups[name];print('\nGROUP',name)
 for n in g.nodes:
  if n.type in ['REROUTE','FRAME']:continue
  print(n.name,n.bl_idname,{p:getattr(n,p) for p in ['domain','mode','data_type','operation'] if hasattr(n,p)})
  if n.type=='VALUE':print(' OUTPUT',n.outputs[0].default_value)
  for s in n.inputs:
   if s.is_linked:print(' ',s.name,[(l.from_node.name,l.from_socket.name) for l in s.links])
   elif hasattr(s,'default_value') and s.enabled:print(' ',s.name,str(s.default_value))
mesh=bpy.data.meshes.new('boolean-contract');mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[],[(0,1,2,3)]);obj=bpy.data.objects.new('boolean-contract',mesh);bpy.context.collection.objects.link(obj)
attr=mesh.attributes.new('input','BOOLEAN','POINT')
for i,v in enumerate([False,True,True,True]):attr.data[i].value=v
g=bpy.data.node_groups.new('boolean-contract','GeometryNodeTree');g.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');g.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry');inp=g.nodes.new('NodeGroupInput');out=g.nodes.new('NodeGroupOutput');named=g.nodes.new('GeometryNodeInputNamedAttribute');named.data_type='BOOLEAN';named.inputs['Name'].default_value='input';on=g.nodes.new('GeometryNodeFieldOnDomain');on.data_type='BOOLEAN';on.domain='FACE';store=g.nodes.new('GeometryNodeStoreNamedAttribute');store.data_type='BOOLEAN';store.domain='FACE';store.inputs['Name'].default_value='result';g.links.new(inp.outputs[0],store.inputs['Geometry']);g.links.new(named.outputs['Attribute'],on.inputs['Value']);g.links.new(on.outputs[0],store.inputs['Value']);g.links.new(store.outputs[0],out.inputs[0]);mod=obj.modifiers.new('contract','NODES');mod.node_group=g;bpy.context.view_layer.update();ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();print('BOOLEAN_POINT_TO_FACE',m.attributes['result'].data[0].value,flush=True)
