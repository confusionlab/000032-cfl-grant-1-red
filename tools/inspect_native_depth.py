"""Read native depth node constants; does not evaluate or save the source."""
import bpy, sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
for group in bpy.data.node_groups:
    if group.bl_idname!='GeometryNodeTree':continue
    for node in group.nodes:
        tiny=[]
        for socket in node.inputs:
            value=getattr(socket,'default_value',None)
            if isinstance(value,float) and 0<abs(value)<.00005:tiny.append((socket.name,value))
        if not tiny:continue
        print('DEPTH_NODE',group.name,node.name,node.bl_idname,getattr(node,'operation',''),tiny,flush=True)
        for socket in node.inputs:
            value=getattr(socket,'default_value',None)
            print(' IN',socket.name,[(l.from_node.name,l.from_socket.name) for l in socket.links] if socket.is_linked else str(value),flush=True)
        for socket in node.outputs:
            if socket.is_linked:print(' OUT',socket.name,[(l.to_node.name,l.to_socket.name) for l in socket.links],flush=True)
