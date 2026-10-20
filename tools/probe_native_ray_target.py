"""Inspect unpainted ray-test geometry only; no scene saved."""
import bpy,sys,json,numpy as np
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);s=bpy.data.scenes['hug'];bpy.context.window.scene=s;s.frame_set(94);out=Path(a[1]);out.mkdir(parents=True,exist_ok=True)
for prefix in ['Main','Layer']:
 obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER.003'];mod=next(m for m in obj.modifiers if m.type=='NODES');g=mod.node_group.copy();mod.node_group=g;output=next(n for n in g.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
 for l in list(output.links):g.links.remove(l)
 g.links.new(g.nodes['Switch.017'].outputs[0],output);mod.show_viewport=True;obj.hide_viewport=False;bpy.context.view_layer.update();ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();m.calc_loop_triangles();pos=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',pos);norm=np.array([v.normal[:] for v in m.vertices],np.float32);ix=np.empty(len(m.loop_triangles)*3,np.int32);m.loop_triangles.foreach_get('vertices',ix);ix=ix.reshape(-1,3);data=np.c_[pos.reshape(-1,3),norm][ix].reshape(-1,6);data.tofile(out/(prefix+'.bin'));print('RAW_RAY_TARGET',prefix,len(m.vertices),len(m.loop_triangles),list(m.materials),flush=True);ev.to_mesh_clear()
