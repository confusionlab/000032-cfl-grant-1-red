import bpy,sys,numpy as np,json
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);s=bpy.data.scenes['hug'];bpy.context.window.scene=s;s.frame_set(94);obj=bpy.data.objects['Main_PAINTFILTER_LAYER.003'];mod=next(m for m in obj.modifiers if m.type=='NODES');g=mod.node_group.copy();mod.node_group=g;output=next(n for n in g.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
for l in list(output.links):g.links.remove(l)
g.links.new(g.nodes['Delete Geometry.011'].outputs[0],output);mod.show_viewport=True;obj.hide_viewport=False;bpy.context.view_layer.update();ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();p=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',p);p=p.reshape(-1,3);matrix=np.array(ev.matrix_world);print('FILTER_MATRIX',matrix.tolist(),flush=True);p=p@matrix[:3,:3].T+matrix[:3,3];e=np.empty(len(m.edges)*2,np.uint32);m.edges.foreach_get('vertices',e);Path(a[1]).write_text(json.dumps({'points':p.tolist(),'edges':e.reshape(-1,2).tolist()}));print('NATIVE_SELECTED_EDGES',len(m.vertices),len(m.edges),flush=True)
