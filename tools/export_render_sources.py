"""Export assigned UNPAINTED meshes from Blender's actual RENDER depsgraph.

No paint points, ribbons, rendered effect pixels or contour guides are exported.
Private node copies expose ordinary source geometry; no blend file is saved.
"""
import argparse, json, shutil, sys
from pathlib import Path
import bpy
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--source',required=True);p.add_argument('--output',required=True)
p.add_argument('--preview',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
root=Path(a.output).resolve();manifest_path=root/'original.json'
manifest=json.loads(manifest_path.read_text())
backup=Path(__file__).resolve().parents[1]/'local/original-demo/before-render-depsgraph-manifest.json'
if not backup.exists():shutil.copy2(manifest_path,backup)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False)
override=bpy.data.materials.new('Isolated export: unpainted geometry only')
override.use_nodes=True;override.node_tree.nodes.clear()
emission=override.node_tree.nodes.new('ShaderNodeEmission')
output=override.node_tree.nodes.new('ShaderNodeOutputMaterial')
override.node_tree.links.new(emission.outputs[0],output.inputs['Surface'])
jobs={};captured=set()

def redirect(obj,node_name,socket_name):
    mod=next(m for m in obj.modifiers if m.type=='NODES')
    group=mod.node_group.copy();mod.node_group=group
    for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:
        group.nodes[name].inputs['B'].default_value=.0001
    out=next(n for n in group.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output).inputs[0]
    for link in list(out.links):group.links.remove(link)
    group.links.new(group.nodes[node_name].outputs[socket_name],out)

for shot in manifest['shots']:
    scene=bpy.data.scenes[shot['id']];suffix='.003' if scene.name=='hug' else ''
    entries=[]
    for prefix,layer in [('Layer',1),('Main',2)]:
        source=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix]
        topology=source.copy();topology.name=source.name+' Export topology';scene.collection.objects.link(topology)
        bounds=source.copy();bounds.name=source.name+' Export bounds';scene.collection.objects.link(bounds)
        redirect(topology,'Separate Components.003','Mesh')
        redirect(bounds,'Convex Hull.001','Convex Hull')
        redirect(source,'Separate Geometry.005','Inverted')
        for obj in [source,topology,bounds]:obj.hide_render=False
        entries.append((layer,source,topology,bounds))
    jobs[scene.name]=(shot,entries)
    scene.render.resolution_percentage=1
    scene.frame_step=1
    scene.render.use_border=False;scene.render.use_crop_to_border=False
    scene.render.use_overwrite=True;scene.render.use_compositing=False;scene.compositing_node_group=None
    scene.world=None
    scene.render.image_settings.file_format='PNG'
    scene.eevee.taa_render_samples=1;scene.eevee.use_raytracing=False;scene.eevee.use_fast_gi=False
    for view_layer in scene.view_layers:view_layer.material_override=override
    dest=backup.parent/'render-source-proxy-images'/scene.name;dest.mkdir(parents=True,exist_ok=True)
    scene.render.filepath=str(dest/'proxy-')

def write_topology(mesh,obj,layer):
    v,e,f,l=len(mesh.vertices),len(mesh.edges),len(mesh.polygons),len(mesh.loops)
    chunks=[np.array([layer,v,e,f,l],np.uint32).tobytes()]
    matrix=np.array(obj.matrix_world,np.float32)
    pos=np.empty(v*3,np.float32);mesh.vertices.foreach_get('co',pos)
    normal=np.empty(v*3,np.float32);mesh.attributes['NormalX'].data.foreach_get('vector',normal)
    pos=pos.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3]
    normal=normal.reshape(-1,3)@np.linalg.inv(matrix[:3,:3])
    chunks.append(np.c_[pos,normal].astype(np.float32).tobytes())
    edges=np.empty(e*2,np.uint32);mesh.edges.foreach_get('vertices',edges);chunks.append(edges.tobytes())
    for name,count,dtype in [('Crease',e,np.float32),('Boundery Edge',e,np.int32),('Back Plane',v,np.int32)]:
        values=np.zeros(count,dtype);attr=mesh.attributes.get(name)
        if attr:attr.data.foreach_get('value',values)
        chunks.append(values.tobytes())
    offsets=np.empty(f,np.uint32);mesh.polygons.foreach_get('loop_start',offsets)
    chunks.append(np.r_[offsets,np.uint32(l)].astype(np.uint32).tobytes())
    loops=np.empty(l,np.uint32);mesh.loops.foreach_get('vertex_index',loops);chunks.append(loops.tobytes())
    return b''.join(chunks)

def capture(scene,dg=None):
    if dg is None or dg.mode!='RENDER' or scene.name not in jobs:return
    key=(scene.name,scene.frame_current)
    if key in captured:return
    shot,entries=jobs[scene.name]
    frame=next((f for f in shot['frames'] if f['frame']==scene.frame_current),None)
    if frame is None:return
    chunks=[];triangles=[];parts=[];offset=0;ranges={}
    topology=[np.array([0x43504d31,2],np.uint32).tobytes()]
    camera=np.array(scene.camera.evaluated_get(dg).matrix_world.inverted())
    # Preserve Blender's float inverse rather than recomputing it through a
    # double-precision JS inverse. Tiny rotation differences affect close paint
    # planes after cancellation of this scene's large world translations.
    frame['camera']={
        'matrixWorld':np.array(scene.camera.evaluated_get(dg).matrix_world).T.reshape(-1).tolist(),
        'matrixWorldInverse':camera.T.reshape(-1).tolist(),
        'projection':np.array(scene.camera.calc_matrix_camera(dg,x=scene.render.resolution_x,y=scene.render.resolution_y)).T.reshape(-1).tolist(),
    }
    for layer,source,topo,bounds in entries:
        obj=source.evaluated_get(dg);mesh=obj.data;mesh.calc_loop_triangles()
        matrix=np.array(obj.matrix_world,np.float32)
        pos=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',pos)
        pos=pos.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3]
        ix=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('vertices',ix);ix=ix.reshape(-1,3)
        loops=np.empty(len(mesh.loop_triangles)*3,np.int32);mesh.loop_triangles.foreach_get('loops',loops);loops=loops.reshape(-1,3)
        matids=np.empty(len(mesh.loop_triangles),np.int32);mesh.loop_triangles.foreach_get('material_index',matids)
        normals=np.empty(len(mesh.corner_normals)*3,np.float32);mesh.corner_normals.foreach_get('vector',normals)
        normals=normals.reshape(-1,3)@np.linalg.inv(matrix[:3,:3]);normals/=np.maximum(1e-10,np.linalg.norm(normals,axis=1,keepdims=True))
        for mi in np.unique(matids):
            material=mesh.materials[int(mi)] if int(mi)<len(mesh.materials) else None
            label=material.name.lower() if material else 'background'
            role=2 if layer==2 else 1 if material is None else 4 if 'shadow' in label else 3
            mask=matids==mi;values=np.c_[pos[ix[mask]].reshape(-1,3),normals[loops[mask]].reshape(-1,3)].astype(np.float32)
            chunks.append(values);triangles.append(np.flatnonzero(mask).astype(np.uint32))
            parts.append({'name':'Main Sources' if layer==2 else 'Environment Sources','material':label,'role':role,'sourceLayer':layer,'offset':offset,'vertices':len(values)})
            offset+=len(values)
        topo_obj=topo.evaluated_get(dg);topology.append(write_topology(topo_obj.data,topo_obj,layer))
        bound_obj=bounds.evaluated_get(dg);bound_mesh=bound_obj.data
        bound_pos=np.empty(len(bound_mesh.vertices)*3,np.float32);bound_mesh.vertices.foreach_get('co',bound_pos)
        transform=camera@np.array(bound_obj.matrix_world);depth=-(bound_pos.reshape(-1,3)@transform[2,:3]+transform[2,3])
        ranges[str(layer)]=[float(depth.min()),float(depth.max())]
    stem=f'render-sources/{scene.name}/{frame["frame"]:04d}'
    (root/stem).parent.mkdir(parents=True,exist_ok=True)
    for suffix,values in [('.bin',np.concatenate(chunks)),('-triangles.bin',np.concatenate(triangles))]:
        dest=root/(stem+suffix);temp=Path(str(dest)+'.tmp');values.tofile(temp);temp.replace(dest)
    topo_path=f'render-topology/{scene.name}/{frame["frame"]:04d}.bin';(root/topo_path).parent.mkdir(parents=True,exist_ok=True)
    dest=root/topo_path;temp=Path(str(dest)+'.tmp');temp.write_bytes(b''.join(topology));temp.replace(dest)
    frame.update(geometry=stem+'.bin',seedTriangles=stem+'-triangles.bin',sourceTopology=topo_path,parts=parts,sourceDepthRanges=ranges)
    captured.add(key)
    print('ACTUAL_RENDER_SOURCE',scene.name,frame['frame'],offset,ranges,flush=True)

bpy.app.handlers.frame_change_post.append(capture);bpy.app.handlers.depsgraph_update_post.append(capture)
for shot in manifest['shots']:
    scene=bpy.data.scenes[shot['id']];bpy.context.window.scene=scene
    frames=[f for f in shot['frames'] if not a.preview or f['frame']==(25 if scene.name=='dance' else 94)]
    scene.frame_start=frames[0]['frame'];scene.frame_end=frames[-1]['frame']
    bpy.ops.render.render(animation=True)
    if any((scene.name,f['frame']) not in captured for f in frames):raise RuntimeError('The actual render graph did not capture all requested frames')
manifest['geometryEvaluationContext']='actual-render-depsgraph-preview' if a.preview else 'actual-render-depsgraph'
manifest['sourceMembershipTolerance']=.0001
temp=root/'original.json.tmp';temp.write_text(json.dumps(manifest,indent=2));temp.replace(manifest_path)
print('ACTUAL_RENDER_SOURCES_EXPORTED',len(captured),flush=True)
