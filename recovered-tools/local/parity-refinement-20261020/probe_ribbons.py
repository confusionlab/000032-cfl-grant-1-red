"""Capture the actual RENDER graph, rather than simulated viewport branches.

Validation only. The source blend is never saved; paint measurements stay local.
"""
import argparse, json, sys
from pathlib import Path
import bpy, numpy as np
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--out',required=True);p.add_argument('--scene',default='dance');p.add_argument('--frame',type=int,default=25)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=a.source,load_ui=False,use_scripts=False)
for image in bpy.data.images:
    if 'anniversary_lounge' in image.name:
        image.filepath=str(Path(__file__).resolve().parents[1]/'public/animation/original/anniversary_lounge_2k.hdr');image.reload()
override=bpy.data.materials.new('Diagnostic only');override.use_nodes=True;override.node_tree.nodes.clear();em=override.node_tree.nodes.new('ShaderNodeEmission');mo=override.node_tree.nodes.new('ShaderNodeOutputMaterial');override.node_tree.links.new(em.outputs[0],mo.inputs['Surface'])
scene=bpy.data.scenes[a.scene];bpy.context.window.scene=scene;scene.frame_start=a.frame;scene.frame_end=a.frame;captured=False
def inspect(s,dg=None):
    global captured
    print('ACTUAL_GRAPH_CALLBACK',s.name,getattr(dg,'mode',None),flush=True)
    if captured or dg is None or dg.mode!='RENDER':return
    result={}
    paths={}
    camera=np.array(s.camera.evaluated_get(dg).matrix_world.inverted());projection=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y))
    for obj in s.objects:
        if 'PAINTFILTER_LAYER' not in obj.name:continue
        ev=obj.evaluated_get(dg);mesh=ev.data
        ids=np.empty(len(mesh.attributes['Stroke ID'].data),np.int32);mesh.attributes['Stroke ID'].data.foreach_get('value',ids)
        unique,starts,counts=np.unique(ids,return_index=True,return_counts=True)
        back=mesh.attributes.get('Back Plane')
        if back:
            flags=np.empty(len(back.data),np.float32);back.data.foreach_get('value',flags)
            print('NATIVE_BACK_PLANE',obj.name,back.domain,'values/counts',[(float(v),int(c)) for v,c in zip(*np.unique(flags,return_counts=True))],flush=True)
            if back.domain=='POINT':print('NATIVE_STROKE_BACK_PLANE',obj.name,[(float(v),int(c)) for v,c in zip(*np.unique(flags[starts[counts==60]],return_counts=True))],flush=True)
        for attr_name in ['HSV','Canvas','Canvas Texture','Min/Max Threshold','Flatten Offset','Opacity','Random','PositionX','NormalX']:
            attr=mesh.attributes.get(attr_name)
            if attr:
                field='vector' if attr.data_type=='FLOAT_VECTOR' else 'color' if attr.data_type=='FLOAT_COLOR' else 'value'
                sample=[list(getattr(attr.data[int(i)],field)) if field!='value' else getattr(attr.data[int(i)],field) for i in (starts[counts==60][:5] if attr.domain=='POINT' else range(min(5,len(attr.data))))]
                print('ATTR_VALUES',obj.name,attr_name,attr.domain,attr.data_type,sample,flush=True)
        positions_world=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',positions_world);positions_world.tofile(out/('world-'+('Main' if obj.name.startswith('Main') else 'Env')+'.bin'));ids.tofile(out/('ids-'+('Main' if obj.name.startswith('Main') else 'Env')+'.bin'))
        result[obj.name]={'vertices':len(mesh.vertices),'strokes':int(np.count_nonzero(counts==60)),'ids':[int(i)&0xffffffff for i,c in zip(unique,counts) if c==60]}
        positions=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',positions);view=np.c_[positions.reshape(-1,3),np.ones(len(mesh.vertices))]@camera.T;clip=view@projection.T;uv=(clip[:,:2]/clip[:,3:4]+1)*.5;uv[:,0]*=s.render.resolution_x/s.render.resolution_y
        uvattr=mesh.attributes.get('UVMap');uvvalues=np.empty(len(uvattr.data)*3,np.float32);uvattr.data.foreach_get('vector',uvvalues);uvvalues=uvvalues.reshape(-1,3)
        if uvattr.domain=='CORNER':
            loopverts=np.empty(len(mesh.loops),np.int32);mesh.loops.foreach_get('vertex_index',loopverts);mapped=np.zeros((len(mesh.vertices),3),np.float32);mapped[loopverts]=uvvalues;uvvalues=mapped
        rows=[];slopes=[]
        for ident,start,amount in zip(unique,starts,counts):
            if amount!=60:continue
            ribbon=uv[start:start+60].reshape(12,5,2)
            coef=np.linalg.lstsq(np.c_[np.ones(60),uvvalues[start:start+60,:2]],-view[start:start+60,2],rcond=None)[0]
            slopes.append({'id':int(ident)&0xffffffff,'base':float(coef[0]),'uvSlopes':coef[1:].tolist()})
            rows.append({'id':int(ident)&0xffffffff,'path':ribbon.mean(axis=1).tolist(),'width':float(np.median(np.linalg.norm(ribbon[:,0]-ribbon[:,-1],axis=1))),'paintDepth':float(np.median(-view[start:start+60,2])),'anchor':list(mesh.attributes['PositionX'].data[start].vector)})
        paths['Main' if obj.name.startswith('Main') else 'Env']=rows
        (out/('depth-slopes-'+('Main' if obj.name.startswith('Main') else 'Env')+'.json')).write_text(json.dumps(slopes))
    (out/'actual-render-ids.json').write_text(json.dumps(result))
    (out/'actual-render-paths.json').write_text(json.dumps(paths))
    captured=True;print('ACTUAL_RENDER_COUNTS',[(k,v['vertices'],v['strokes']) for k,v in result.items()],flush=True)
bpy.app.handlers.frame_change_post.append(inspect);bpy.app.handlers.depsgraph_update_post.append(inspect)
scene.eevee.taa_render_samples=1;scene.eevee.use_raytracing=False;scene.eevee.use_fast_gi=False;scene.compositing_node_group=None;scene.render.use_compositing=False;scene.world=None
for vl in scene.view_layers:vl.material_override=override
scene.render.resolution_percentage=100;scene.render.use_overwrite=True;scene.render.image_settings.file_format='PNG';scene.render.filepath=str(out/'native-')
bpy.ops.render.render(animation=True)
print('ACTUAL_RENDER_CAPTURED',captured,flush=True)
