import bpy,sys,json,numpy as np
from pathlib import Path
source,out=sys.argv[sys.argv.index('--')+1:];out=Path(out);out.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=source,load_ui=False,use_scripts=False)
material=bpy.data.materials.new('Diagnostic only');material.use_nodes=True;material.node_tree.nodes.clear();em=material.node_tree.nodes.new('ShaderNodeEmission');mo=material.node_tree.nodes.new('ShaderNodeOutputMaterial');material.node_tree.links.new(em.outputs[0],mo.inputs['Surface'])
for scene in [bpy.data.scenes['dance'],bpy.data.scenes['hug']]:
 suffix='.003' if scene.name=='hug' else ''
 for prefix in ['Main','Layer']:
  obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix];mod=next(m for m in obj.modifiers if m.type=='NODES');outer=mod.node_group.copy();mod.node_group=outer;node=outer.nodes['Curve Interpolation.001'];inner=node.node_tree.copy();node.node_tree=inner
  inner_out=next(n for n in inner.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
  for l in list(inner_out.links):inner.links.remove(l)
  store=inner.nodes.new('GeometryNodeStoreNamedAttribute');store.data_type='FLOAT_VECTOR';store.inputs['Name'].default_value='native_tangent';inner.links.new(inner.nodes['Curve to Mesh.004'].outputs[0],store.inputs['Geometry']);inner.links.new(inner.nodes['Capture Attribute.001'].outputs['Attribute'],store.inputs['Value']);inner.links.new(store.outputs[0],inner_out)
  outer_out=next(n for n in outer.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
  for l in list(outer_out.links):outer.links.remove(l)
  outer.links.new(node.outputs[0],outer_out);obj.hide_render=False
 scene.render.use_overwrite=True;scene.render.resolution_percentage=100;scene.eevee.taa_render_samples=1;scene.eevee.use_raytracing=False;scene.eevee.use_fast_gi=False;scene.compositing_node_group=None;scene.render.use_compositing=False;scene.world=None
 for vl in scene.view_layers:vl.material_override=material
captured=set();report={}
def capture(s,dg=None):
 if dg is None or dg.mode!='RENDER' or s.name in captured:return
 captured.add(s.name);report[s.name]={};camera=np.array(s.camera.evaluated_get(dg).matrix_world.inverted());projection=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y))
 for obj in s.objects:
  if 'PAINTFILTER_LAYER' not in obj.name:continue
  mesh=obj.evaluated_get(dg).data;p=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',p);p=p.reshape(-1,3);t=np.empty(len(mesh.vertices)*3,np.float32);mesh.attributes['native_tangent'].data.foreach_get('vector',t);t=t.reshape(-1,3);edges=np.empty(len(mesh.edges)*2,np.int32);mesh.edges.foreach_get('vertices',edges);edges=edges.reshape(-1,2)
  view=np.c_[p,np.ones(len(p))]@camera.T;clip=view@projection.T;uv=(clip[:,:2]/clip[:,3:4]+1)*.5;uv[:,0]*=s.render.resolution_x/s.render.resolution_y;t=t@camera[:3,:3].T
  report[s.name]['Main' if obj.name.startswith('Main') else 'Layer']={'points':np.c_[uv,t[:,:2]].tolist(),'edges':edges.tolist()};print('ACTUAL_CONTOURS',s.name,obj.name,len(p),len(edges),flush=True)
bpy.app.handlers.frame_change_post.append(capture);bpy.app.handlers.depsgraph_update_post.append(capture)
for name,frame in [('dance',25),('hug',94)]:
 s=bpy.data.scenes[name];bpy.context.window.scene=s;s.frame_start=frame;s.frame_end=frame;s.render.filepath=str(out/(name+'-proxy-'));bpy.ops.render.render(animation=True)
(out/'contours.json').write_text(json.dumps(report))
