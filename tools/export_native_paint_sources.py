"""Export assigned unpainted source meshes before point distribution.

Only model positions, surface normals and original triangle indices are written.
No stroke points, paint ribbons, contour guides, shader output or .blend saved.
"""
import bpy,sys,json,argparse,numpy as np
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');p.add_argument('--scene',choices=['dance','hug']);p.add_argument('--frames',nargs='*',type=int);a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);root=Path(a.output).resolve();folder=root/'paint-sources';folder.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);manifest=json.loads((root/'original.json').read_text())
for shot in manifest['shots']:
 if a.scene and shot['id']!=a.scene:continue
 scene=bpy.data.scenes[shot['id']];bpy.context.window.scene=scene;suffix='.003' if scene.name=='hug' else '';sources=[];(folder/scene.name).mkdir(exist_ok=True)
 for prefix,source_layer in [('Layer',1),('Main',2)]:
  obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix];modifier=next(m for m in obj.modifiers if m.type=='NODES');group=modifier.node_group.copy();modifier.node_group=group;output=next(n for n in group.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output);socket=next(i for i in output.inputs if i.type=='GEOMETRY')
  for link in list(socket.links):group.links.remove(link)
  # Original centroid membership tests lose Dance's character at frames 2/56
  # through float rounding. This private copy retains the intended assignment.
  for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:group.nodes[name].inputs['B'].default_value=.0001
  group.links.new(group.nodes['Separate Geometry.005'].outputs['Inverted'],socket);obj.hide_viewport=False;modifier.show_viewport=True;sources.append((obj,source_layer))
 for frame in shot['frames']:
  if a.frames and frame['frame'] not in a.frames:continue
  if a.preview and frame['frame']!=(25 if scene.name=='dance' else 94):continue
  scene.frame_set(frame['frame']);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();chunks=[];triangle_ids=[];parts=[];offset=0
  for obj,source_layer in sources:
   ev=obj.evaluated_get(dg);mesh=ev.to_mesh();mesh.calc_loop_triangles();matrix=np.array(ev.matrix_world,np.float32)
   pos=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',pos);pos=pos.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3]
   ix=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('vertices',ix);ix=ix.reshape(-1,3)
   loops=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('loops',loops);loops=loops.reshape(-1,3)
   matids=np.empty(len(mesh.loop_triangles),np.int32);mesh.loop_triangles.foreach_get('material_index',matids)
   normals=np.empty(len(mesh.corner_normals)*3,np.float32);mesh.corner_normals.foreach_get('vector',normals);normals=normals.reshape(-1,3)@np.linalg.inv(matrix[:3,:3]);normals/=np.maximum(1e-10,np.linalg.norm(normals,axis=1,keepdims=True))
   for mi in np.unique(matids):
    material=mesh.materials[int(mi)] if int(mi)<len(mesh.materials) else None;label=material.name.lower() if material else 'background';role=2 if source_layer==2 else 1 if material is None else 4 if 'shadow' in label else 3
    mask=matids==mi;values=np.c_[pos[ix[mask]].reshape(-1,3),normals[loops[mask]].reshape(-1,3)].astype(np.float32);chunks.append(values);triangle_ids.append(np.flatnonzero(mask).astype(np.uint32));parts.append({'name':'Main Sources' if source_layer==2 else 'Environment Sources','material':label,'role':role,'sourceLayer':source_layer,'offset':offset,'vertices':len(values)});offset+=len(values)
   ev.to_mesh_clear()
  stem=f'paint-sources/{scene.name}/{frame["frame"]:04d}';np.concatenate(chunks).tofile(root/(stem+'.bin'));np.concatenate(triangle_ids).tofile(root/(stem+'-triangles.bin'));frame['geometry']=stem+'.bin';frame['seedTriangles']=stem+'-triangles.bin';frame['parts']=parts
  print('UNPAINTED_ASSIGNED_SOURCES',scene.name,frame['frame'],offset,flush=True)
manifest['geometryEvaluationContext']='assigned-paint-source';manifest['sourceMembershipTolerance']=.0001;temp=root/'original.json.tmp';temp.write_text(json.dumps(manifest,indent=2),encoding='utf8');temp.replace(root/'original.json')
print('ASSIGNED_SOURCES_EXPORTED',flush=True)
