"""Export raw source topology and geometric normals, never contours or strokes."""
import bpy,sys,json,argparse,numpy as np
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);root=Path(a.output).resolve();folder=root/'source-topology';folder.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);manifest=json.loads((root/'original.json').read_text())
for shot in manifest['shots']:
 scene=bpy.data.scenes[shot['id']];bpy.context.window.scene=scene;suffix='.003' if scene.name=='hug' else '';sources=[];(folder/scene.name).mkdir(exist_ok=True)
 for prefix,layer in [('Layer',1),('Main',2)]:
  obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix];mod=next(m for m in obj.modifiers if m.type=='NODES');g=mod.node_group.copy();mod.node_group=g;out=next(n for n in g.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
  for link in list(out.links):g.links.remove(link)
  for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:g.nodes[name].inputs['B'].default_value=.0001
  g.links.new(g.nodes['Separate Components.003'].outputs['Mesh'],out);mod.show_viewport=True;obj.hide_viewport=False;sources.append((obj,layer))
 for frame in shot['frames']:
  if a.preview and frame['frame']!=(25 if scene.name=='dance' else 94):continue
  scene.frame_set(frame['frame']);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();chunks=[np.array([0x43504d31,2],np.uint32).tobytes()]
  for obj,layer in sources:
   ev=obj.evaluated_get(dg);m=ev.to_mesh();v,e,f,l=len(m.vertices),len(m.edges),len(m.polygons),len(m.loops);chunks.append(np.array([layer,v,e,f,l],np.uint32).tobytes())
   pos=np.empty(v*3,np.float32);m.vertices.foreach_get('co',pos);normal=np.empty(v*3,np.float32);m.attributes['NormalX'].data.foreach_get('vector',normal);matrix=np.array(ev.matrix_world,np.float32);pos=pos.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3];normal=normal.reshape(-1,3)@np.linalg.inv(matrix[:3,:3]);chunks.append(np.c_[pos,normal].astype(np.float32).tobytes())
   edges=np.empty(e*2,np.uint32);m.edges.foreach_get('vertices',edges);chunks.append(edges.tobytes())
   for name,count,dtype,prop in [('Crease',e,np.float32,'value'),('Boundery Edge',e,np.int32,'value'),('Back Plane',v,np.int32,'value')]:
    values=np.zeros(count,dtype);attr=m.attributes.get(name)
    if attr:attr.data.foreach_get(prop,values)
    chunks.append(values.tobytes())
   offsets=np.empty(f,np.uint32);m.polygons.foreach_get('loop_start',offsets);chunks.append(np.r_[offsets,np.uint32(l)].astype(np.uint32).tobytes());loops=np.empty(l,np.uint32);m.loops.foreach_get('vertex_index',loops);chunks.append(loops.tobytes());ev.to_mesh_clear()
  path=f'source-topology/{scene.name}/{frame["frame"]:04d}.bin';(root/path).write_bytes(b''.join(chunks));frame['sourceTopology']=path;print('RAW_TOPOLOGY',scene.name,frame['frame'],sum(map(len,chunks)),flush=True)
 temp=root/'original.json.tmp';temp.write_text(json.dumps(manifest,indent=2));temp.replace(root/'original.json')
