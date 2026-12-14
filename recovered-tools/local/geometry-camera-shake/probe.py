import bpy
n=bpy.data.node_groups.new('probe','GeometryNodeTree')
for kind in ['FunctionNodeCombineTransform','GeometryNodePoints','GeometryNodeInputSceneTime','FunctionNodeEulerToRotation','ShaderNodeTexNoise']:
 x=n.nodes.new(kind)
 if kind=='ShaderNodeTexNoise':x.noise_dimensions='4D'
 print(kind,[(s.name,s.type) for s in x.inputs],[(s.name,s.type) for s in x.outputs])
x=n.nodes.new('GeometryNodeStoreNamedAttribute');x.data_type='FLOAT4X4';print('STOREMATRIX',[(s.name,s.type) for s in x.inputs])
