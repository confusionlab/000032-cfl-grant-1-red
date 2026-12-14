import bpy
n=bpy.data.node_groups.new('probe','GeometryNodeTree');s=n.interface.new_socket(name='Amount',in_out='INPUT',socket_type='NodeSocketFloat')
o=bpy.data.objects.new('probe',None);bpy.context.collection.objects.link(o);m=o.modifiers.new('GN','NODES');m.node_group=n
v=getattr(m.properties.inputs,s.identifier);print('VALUE RNA',[(p.identifier,p.type) for p in v.bl_rna.properties]);print(dir(v))
