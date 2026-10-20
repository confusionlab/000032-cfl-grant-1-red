"""Read unpainted, pre-distribution source meshes. No strokes or .blend saved."""
import bpy,sys,json,numpy as np
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=args[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);out=Path(args[1]);out.mkdir(parents=True,exist_ok=True);report={}
for name,frame,suffix in [('dance',25,''),('hug',94,'.003')]:
 s=bpy.data.scenes[name];bpy.context.window.scene=s;s.frame_set(frame);report[name]={}
 for prefix in ['Layer','Main']:
  obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix];modifier=next(m for m in obj.modifiers if m.type=='NODES');group=modifier.node_group.copy();modifier.node_group=group;output=next(n for n in group.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output);socket=next(i for i in output.inputs if i.type=='GEOMETRY')
  for link in list(socket.links):group.links.remove(link)
  target=group.nodes['Separate Components.003'].outputs['Mesh'] if len(args)>2 and args[2]=='guide' else group.nodes['Separate Geometry.005'].outputs['Inverted']
  group.links.new(target,socket);modifier.show_viewport=True;obj.hide_viewport=False;bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();ev=obj.evaluated_get(dg);mesh=ev.to_mesh();mesh.calc_loop_triangles()
  p=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',p);p=p.reshape(-1,3);normals=np.array([v.normal[:] for v in mesh.vertices],np.float32);matrix=np.array(ev.matrix_world);p=(p@matrix[:3,:3].T+matrix[:3,3]).astype(np.float32)
  ix=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('vertices',ix);ix=ix.reshape(-1,3);mat=np.empty(len(mesh.loop_triangles),np.int32);mesh.loop_triangles.foreach_get('material_index',mat)
  values=np.c_[p,normals].astype(np.float32);values.tofile(out/f'{name}-{prefix}-vertices.bin');ix.astype(np.uint32).tofile(out/f'{name}-{prefix}-indices.bin');mat.tofile(out/f'{name}-{prefix}-materials.bin')
  inv=np.array(s.camera.matrix_world.inverted());z=-(p@inv[2,:3]+inv[2,3]);record={'vertices':len(p),'triangles':len(ix),'cameraDepth':[float(z.min()),float(z.max())],'materials':[m.name if m else "unassigned" for m in mesh.materials],'attributes':[(a.name,a.data_type,a.domain) for a in mesh.attributes]};report[name][prefix]=record;print(name,prefix,record,flush=True);ev.to_mesh_clear()
(out/'report.json').write_text(json.dumps(report,indent=2))

