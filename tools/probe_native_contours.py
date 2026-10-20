"""Native contour measurements for comparison only; never renderer inputs."""
import bpy,sys,json,numpy as np
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=args[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);out=Path(args[1]);out.mkdir(parents=True,exist_ok=True);report={}
for scene_name,frame,suffix in [('hug',94,'.003'),('dance',25,'')]:
 s=bpy.data.scenes[scene_name];bpy.context.window.scene=s;s.frame_set(frame);report[scene_name]={}
 for prefix in ['Main','Layer']:
  obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix];mod=next(m for m in obj.modifiers if m.type=='NODES');outer=mod.node_group.copy();mod.node_group=outer;node=outer.nodes['Curve Interpolation.001'];inner=node.node_tree.copy();node.node_tree=inner
  inner_out=next(n for n in inner.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
  for l in list(inner_out.links):inner.links.remove(l)
  store=inner.nodes.new('GeometryNodeStoreNamedAttribute');store.data_type='FLOAT_VECTOR';store.inputs['Name'].default_value='native_tangent';inner.links.new(inner.nodes['Curve to Mesh.004'].outputs[0],store.inputs['Geometry']);inner.links.new(inner.nodes['Vector Math.006'].outputs['Vector'],store.inputs['Value']);inner.links.new(store.outputs[0],inner_out)
  outer_out=next(n for n in outer.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
  for l in list(outer_out.links):outer.links.remove(l)
  outer.links.new(node.outputs[0],outer_out);mod.show_viewport=True;obj.hide_viewport=False;bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();ev=obj.evaluated_get(dg);m=ev.to_mesh()
  p=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',p);p=p.reshape(-1,3);t=np.empty(len(m.vertices)*3,np.float32);m.attributes['native_tangent'].data.foreach_get('vector',t);t=t.reshape(-1,3);edges=np.empty(len(m.edges)*2,np.int32);m.edges.foreach_get('vertices',edges);edges=edges.reshape(-1,2)
  camera=np.array(s.camera.matrix_world.inverted());projection=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y));view=np.c_[p,np.ones(len(p))]@camera.T;clip=view@projection.T;uv=(clip[:,:2]/clip[:,3:4]+1)*.5;uv[:,0]*=s.render.resolution_x/s.render.resolution_y;t=t@camera[:3,:3].T
  record={'points':np.c_[uv,t[:,:2]].tolist(),'edges':edges.tolist()};report[scene_name][prefix]=record;print('CONTOURS',scene_name,prefix,len(p),len(edges),flush=True);ev.to_mesh_clear()
  for n in outer.nodes:
   if n.name in ['Join Geometry.013','Join Geometry.002','Group.004','Switch.013','Join Geometry.010']:
    print('GEOMETRY_LINKS',n.name,[(i.name,[(l.from_node.name,l.from_socket.name) for l in i.links]) for i in n.inputs if i.is_linked],flush=True)
(out/'contours.json').write_text(json.dumps(report),encoding='utf8')
