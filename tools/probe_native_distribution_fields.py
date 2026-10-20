"""Native distribution field measurements, validation only, not app inputs."""
import bpy,sys,numpy as np
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);s=bpy.data.scenes['hug'];bpy.context.window.scene=s;s.frame_set(94);chunks=[]
for prefix in ['Layer','Main']:
 obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER.003'];mod=next(m for m in obj.modifiers if m.type=='NODES');g=mod.node_group.copy();mod.node_group=g;out=next(n for n in g.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
 for link in list(out.links):g.links.remove(link)
 previous=g.nodes['Separate Geometry.005'].outputs['Inverted']
 for name,kind,socket in [('native_selection','BOOLEAN','Selection'),('native_density','FLOAT','Density')]:
  store=g.nodes.new('GeometryNodeStoreNamedAttribute');store.domain='CORNER';store.data_type=kind;store.inputs['Name'].default_value=name;g.links.new(previous,store.inputs['Geometry']);field=g.nodes['Distribute Points on Faces.003'].inputs[socket].links[0].from_socket;g.links.new(field,store.inputs['Value']);previous=store.outputs[0]
 g.links.new(previous,out);mod.show_viewport=True;obj.hide_viewport=False;bpy.context.view_layer.update();ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();m.calc_loop_triangles();loops=np.empty(len(m.loop_triangles)*3,np.int32);m.loop_triangles.foreach_get('loops',loops);loops=loops.reshape(-1,3);mat=np.empty(len(m.loop_triangles),np.int32);m.loop_triangles.foreach_get('material_index',mat);values=[]
 for name in ['native_selection','native_density']:
  value=np.empty(len(m.loops),np.float32);m.attributes[name].data.foreach_get('value',value);values.append(value)
 data=np.array(values).T
 for mi in np.unique(mat):chunks.append(data[loops[mat==mi]].reshape(-1,2))
 print('DISTRIBUTION_FIELDS',prefix,len(m.vertices),sum(m.attributes['native_selection'].data[i].value for i in range(len(m.loops))),flush=True);ev.to_mesh_clear()
np.concatenate(chunks).astype(np.float32).tofile(a[1])
