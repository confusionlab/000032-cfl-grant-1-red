"""Bake ORIGINAL demo source motion and lighting, never painted output.

Geometry Nodes instances, animated Boolean/combined geometry and cameras are
evaluated in Blender. Three.js generates all the final paint independently.
No .blend is saved. Run with --preview to inspect one frame of each shot.
"""
import bpy, sys, json, argparse, time
import numpy as np
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');p.add_argument('--geometry-only',action='store_true');p.add_argument('--render-context',action='store_true',help='Use render branches and modifier detail in this isolated process')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),load_ui=False,use_scripts=False)
from bl_ext.user_default.custom_paint import guides
guides.unregister()
if a.render_context:
 sys.path.insert(0,str(Path(__file__).parent))
 from render_context import use_render_branches
 use_render_branches(bpy)
 for obj in bpy.data.objects:
  for modifier in obj.modifiers:
   modifier.show_viewport=modifier.show_render
   if modifier.type=='SUBSURF':modifier.levels=modifier.render_levels
# Paint must never be included in the sequence's lighting/geometry input.
for o in bpy.data.objects:
 for m in o.modifiers:
  if m.type=='NODES' and m.node_group and m.node_group.name.startswith(('Live Paint Filter','Custom Paint Filter')):
   o.hide_render=True;o.hide_viewport=True
# Realize GN instances only in this export process, retaining original graph.
for name in ['Scater','Scater.003','combined']:
 obj=bpy.data.objects.get(name)
 if not obj:continue
 for m in obj.modifiers:
  if m.type!='NODES' or not m.node_group:continue
  ng=m.node_group.copy();m.node_group=ng
  for output in [n for n in ng.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output]:
   socket=next((i for i in output.inputs if i.type=='GEOMETRY'),None)
   if socket and socket.is_linked:
    link=socket.links[0];source=link.from_socket;ng.links.remove(link)
    realize=ng.nodes.new('GeometryNodeRealizeInstances');ng.links.new(source,realize.inputs['Geometry']);ng.links.new(realize.outputs['Geometry'],socket)
roles={'red':2,'black':3,'base':3,'shadow':4}
# Raw source hulls retain the original camera-culling bounds. Cropping triangles
# for streaming otherwise changes Z normalization (especially a close camera).
bounds_objects={}
if a.render_context:
 for scene_name,suffix in [('dance',''),('hug','.003')]:
  bounds_objects[scene_name]=[]
  for prefix,role in [('Layer',1),('Main',2)]:
   obj=bpy.data.objects[f'{prefix}_PAINTFILTER_LAYER{suffix}'];modifier=next(m for m in obj.modifiers if m.type=='NODES');group=modifier.node_group.copy();modifier.node_group=group
   output=next(n for n in group.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output);socket=next(i for i in output.inputs if i.type=='GEOMETRY')
   for link in list(socket.links):group.links.remove(link)
   group.links.new(group.nodes['Convex Hull.001'].outputs['Convex Hull'],socket)
   obj.hide_viewport=False;modifier.show_viewport=True;bounds_objects[scene_name].append((obj,role))
manifest={'schema':'custom-paint-animation/1','source':str(Path(a.source).resolve()),'evaluationContext':'render' if a.render_context else 'viewport','paintSource':'Original evaluated raw meshes and unpainted Blender lighting only','shots':[]}
for scene_name,names,sample in [('dance',['Scater','Human dance'],25),('hug',['Scater.003','combined'],94)]:
 s=bpy.data.scenes[scene_name];bpy.context.window.scene=s
 s.render.resolution_percentage=100;s.render.use_border=False;s.render.use_crop_to_border=False
 s.render.use_compositing=False;s.compositing_node_group=None
 s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='16';s.render.image_settings.exr_codec='ZIP'
 s.render.film_transparent=False
 if hasattr(s,'eevee'):s.eevee.taa_render_samples=16
 shot_dir=out/scene_name;shot_dir.mkdir(exist_ok=True)
 record={'id':scene_name,'label':'Dance' if scene_name=='dance' else 'Kiss / embrace','fps':s.render.fps/s.render.fps_base,'frameRange':[s.frame_start,s.frame_end],'resolution':[s.render.resolution_x,s.render.resolution_y],'frames':[]}
 frames=[sample] if a.preview else range(s.frame_start,s.frame_end+1)
 for f in frames:
  start=time.perf_counter();s.frame_set(f);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();parts=[];offset=0;chunks=[]
  for name in names:
   obj=bpy.data.objects[name];ev=obj.evaluated_get(dg);mesh=ev.to_mesh();mesh.calc_loop_triangles()
   pos=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',pos);pos=pos.reshape(-1,3)
   matrix=np.array(ev.matrix_world,np.float32);pos=pos@matrix[:3,:3].T+matrix[:3,3]
   ix=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('vertices',ix);ix=ix.reshape(-1,3)
   matids=np.empty(len(mesh.loop_triangles),np.int32);mesh.loop_triangles.foreach_get('material_index',matids)
   loopix=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('loops',loopix);loopix=loopix.reshape(-1,3)
   normals=np.empty(len(mesh.corner_normals)*3,np.float32);mesh.corner_normals.foreach_get('vector',normals);normals=normals.reshape(-1,3)
   normals=normals@np.linalg.inv(matrix[:3,:3]);normals/=np.maximum(1e-10,np.linalg.norm(normals,axis=1,keepdims=True))
   inv=np.array(s.camera.matrix_world.inverted(),np.float32);projection=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y),np.float32)
   view=pos@inv[:3,:3].T+inv[:3,3];clip=np.concatenate([view,np.ones((len(view),1),np.float32)],axis=1)@projection.T;screen=clip[:,:2]/np.maximum(1e-6,clip[:,3:4])
   projected=screen[ix];visible=(projected.min(axis=1)<1.25).all(axis=1)&(projected.max(axis=1)>-1.25).all(axis=1)&(view[ix,2].min(axis=1)<-.01)
   for mi in np.unique(matids):
    mat=mesh.materials[int(mi)] if int(mi)<len(mesh.materials) else None;label=mat.name.lower() if mat else 'base';role=next((v for k,v in roles.items() if k in label),3)
    mask=(matids==mi)&visible
    triangles=np.concatenate([pos[ix[mask]].reshape(-1,3),normals[loopix[mask]].reshape(-1,3)],axis=1).astype(np.float32)
    if not len(triangles):continue
    chunks.append(triangles);parts.append({'name':name,'material':label,'role':role,'offset':offset,'vertices':len(triangles)});offset+=len(triangles)
   ev.to_mesh_clear()
  filename=f'{f:04d}.bin';np.concatenate(chunks).tofile(shot_dir/filename)
  def flat(m):return [float(v) for row in m.transposed() for v in row]
  frame={'frame':f,'geometry':f'{scene_name}/{filename}','vertexStride':6,'parts':parts,'camera':{'matrixWorld':flat(s.camera.matrix_world),'projection':flat(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y))},'light':[]}
  if a.render_context:
   frame['sourceDepthRanges']={}
   camera=np.array(s.camera.matrix_world.inverted())
   for obj,role in bounds_objects[scene_name]:
    ev=obj.evaluated_get(dg);mesh=ev.to_mesh();points=np.array([v.co[:] for v in mesh.vertices]);matrix=np.array(ev.matrix_world);points=points@matrix[:3,:3].T+matrix[:3,3];z=-(points@camera[2,:3]+camera[2,3])
    if len(z) and z.min()>0:frame['sourceDepthRanges'][str(role)]=[float(z.min()),float(z.max())]
    ev.to_mesh_clear()
  for o in s.objects:
   if o.type=='LIGHT':frame['light'].append({'type':o.data.type,'energy':o.data.energy,'color':list(o.data.color),'matrixWorld':flat(o.matrix_world)})
  image=shot_dir/f'{f:04d}.exr';frame['lighting']=f'{scene_name}/{f:04d}.exr'
  if not a.geometry_only and not image.exists():
   s.render.filepath=str(image);bpy.ops.render.render(write_still=True)
  record['frames'].append(frame)
  print('ANIMATION_FRAME',scene_name,f,offset,'vertices',round(time.perf_counter()-start,2),'sec',flush=True)
 manifest['shots'].append(record)
 (out/('preview.json' if a.preview else 'animation.json')).write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('ANIMATION_EXPORTED',str(out),flush=True)
