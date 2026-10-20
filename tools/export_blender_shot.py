"""Export a self-contained Custom Paint shot for the browser.

Run in an ISOLATED Blender process, never over the live canonical scene:
blender -b --python tools/export_blender_shot.py -- --source FILE --output DIR
The exporter writes no blend files and never modifies the source on disk.
"""
import bpy,sys,json,math,argparse,shutil,time
import numpy as np
from pathlib import Path
from mathutils import Matrix

args=argparse.ArgumentParser();args.add_argument('--source',required=True);args.add_argument('--output',required=True);args.add_argument('--skip-render',action='store_true');args.add_argument('--no-animation',action='store_true')
opt=args.parse_args(sys.argv[sys.argv.index('--')+1:]);out=Path(opt.output).resolve();source=Path(opt.source).resolve();out.mkdir(parents=True,exist_ok=True)
from bl_ext.user_default.custom_paint import settings,guides,roi
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);bpy.context.view_layer.update()
for layer in s.paint_filter.layers:layer.get_modifier().show_viewport=True
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
meta={'schema':'custom-paint-shot/1','name':s.name,'frame':s.frame_current,'fps':s.render.fps/s.render.fps_base,'frameRange':[s.frame_start,s.frame_end],
 'resolution':[s.render.resolution_x,s.render.resolution_y],'layers':[],'global':settings.load()['global'],'profiles':settings.load()['profiles'],'sceneOverrides':settings.local_values(s),
 'camera':{'matrixWorld':list(v for row in s.camera.matrix_world.transposed() for v in row),'projection':list(v for row in s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y).transposed() for v in row),'near':s.camera.data.clip_start,'far':s.camera.data.clip_end},
 'lights':[{'name':o.name,'energy':o.data.energy,'color':list(o.data.color),'matrix':list(v for row in o.matrix_world.transposed() for v in row),'type':o.data.type,'size':o.data.size} for o in s.objects if o.type=='LIGHT'],
 'post':{'embossStrength':.3,'embossDirection':154.2,'aberration':.0015,'noise':.012,'chromaNoise':.002},'scene':'scene.glb','brush':'oil-atlas.exr','reference':'reference.png','sourceColor':'source.exr','sourceLabels':'labels.png','sourceNormal':'normals.exr'}
post=s.compositing_node_group.nodes.get('Custom Paint Emboss')
if post:
 meta['post']['embossStrength']=post.inputs['Emboss Strength'].default_value
 meta['post']['embossDirection']=math.degrees(post.inputs['Emboss Direction'].default_value)
shared_post=s.compositing_node_group.nodes.get('Shared_PostProcessing')
if shared_post:
 for socket,key in [('Aberration','aberration'),('Noise','noise'),('Chroma Noise','chromaNoise')]:meta['post'][key]=shared_post.inputs[socket].default_value
shutil.copy2(Path(bpy.utils.resource_path('LOCAL'))/'datafiles/colormanagement/luts/AgX_Base_sRGB.cube',out/'AgX_Base_sRGB.cube')
sys.path.insert(0,str(Path(__file__).resolve().parent))
from export_guide import export_guide
export_guide(s,out)
from render_context import use_render_branches
use_render_branches(bpy)
guides.unregister()
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
from export_source_geometry import export_source_surfaces
source_surfaces=export_source_surfaces(bpy,s,out)
metadata=json.loads((Path(settings.__file__).parent/'settings_metadata.json').read_text());(out/'controls.json').write_text(json.dumps(metadata,indent=2))
bpy.data.images['Tradigital_Oil Paint'].save(filepath=str(out/'oil-atlas.png'),save_copy=True)
# A browser's PNG decoder quantizes a 16-bit PNG to 8 bits. That destroys subtle
# oil-height gradients even though the file itself is high precision. Preserve
# the original shader's LINEAR image pixels through a half-float EXR texture.
s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='16';s.render.image_settings.exr_codec='ZIP'
bpy.data.images['Tradigital_Oil Paint'].save_render(filepath=str(out/'oil-atlas.exr'),scene=s)

def attr(mesh,name,width=1):
    a=mesh.attributes.get(name)
    if not a:return np.zeros((len(mesh.vertices),width),dtype=np.float32)
    actual=4 if a.data_type in {'FLOAT_COLOR','BYTE_COLOR'} else 3 if a.data_type=='FLOAT_VECTOR' else 1
    v=np.empty(len(a.data)*actual,dtype=np.int32 if a.data_type=='INT' else np.float32);a.data.foreach_get('color' if actual==4 else 'vector' if actual==3 else 'value',v)
    result=v.reshape(-1,actual)
    if a.domain in {'FACE','CORNER'}:
        loops=np.empty(len(mesh.loops),dtype=np.int32);mesh.loops.foreach_get('vertex_index',loops)
        if a.domain=='FACE':
            totals=np.empty(len(mesh.polygons),dtype=np.int32);mesh.polygons.foreach_get('loop_total',totals);result=np.repeat(result,totals,axis=0)
        points=np.zeros((len(mesh.vertices),actual),dtype=np.float32);points[loops]=result;result=points
    return result[:,:width] if actual>=width else np.repeat(result,width,axis=1)

for index,layer in enumerate(s.paint_filter.layers):
    mesh=layer.effect_object.evaluated_get(dg).data
    ids=attr(mesh,'Stroke ID')[:,0].astype(np.int32);unique,first,counts=np.unique(ids,return_index=True,return_counts=True)
    record={'sourceSurface':source_surfaces[layer.name],'name':layer.name,'id':index+1,'profile':settings.profile(layer),'settings':settings.effective(s,layer),'overrides':settings.local_values(layer.effect_object),'sourceObjects':[o.name for o in layer.collection.all_objects if o.type=='MESH'],'strokeCount':len(unique)}
    # Keep actual baseline ribbons as a fidelity fixture; the live GPU generator
    # is independent and uses the same atlas/units. No final rendered pixels are
    # used as the painted output.
    fields={name:attr(mesh,name,w) for name,w in [('cfl_seed_metric',3),('cfl_screen_length',1),('cfl_screen_width',1),('cfl_screen_angle',1),('PositionX',3),('Random',3),('HSV',3),('Canvas Texture',3),('Opacity',1)]}
    screen=attr(mesh,'cfl_screen_metric',3)
    rows=[];paths=[]
    # Vertex ribbons retain 5 samples across their width. Export center paths
    # and per-stroke data, preserving whole-brush UVs and real stroke IDs.
    for sid,start,count in zip(unique,first,counts):
        if count<10:continue
        # Store the original 2D ribbon vertices; this fixture is exact even on
        # curved or fitted brushes and can be overlaid against live generation.
        rows.append([float(sid),float(start),float(count),*fields['cfl_seed_metric'][start,:2],float(fields['cfl_screen_length'][start,0]),float(fields['cfl_screen_width'][start,0]),float(fields['cfl_screen_angle'][start,0]),*fields['Random'][start,:3],*fields['HSV'][start,:3]])
    np.asarray(rows,dtype=np.float32).tofile(out/f'{layer.name.lower()}-strokes.bin')
    record['baselineRecords']=f'{layer.name.lower()}-strokes.bin';record['recordStride']=14
    # Export indexed projected ribbons and loop UVs without imposing assumptions
    # about vertex order, so baseline rendering can verify genuine geometry parity.
    mesh.calc_loop_triangles();triangles=np.array([list(t.vertices) for t in mesh.loop_triangles],dtype=np.uint32)
    positions=np.empty(len(mesh.vertices)*3,dtype=np.float32);mesh.vertices.foreach_get('co',positions);positions=positions.reshape(-1,3)
    camera_inverse=np.array(s.camera.matrix_world.inverted(),dtype=np.float32)
    local=positions@camera_inverse[:3,:3].T+camera_inverse[:3,3]
    clip=(np.concatenate([local,np.ones((len(local),1))],axis=1)@np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y)).T)
    uv=np.zeros((len(mesh.vertices),2),dtype=np.float32)
    uvattr=mesh.attributes.get('UVMap')
    if uvattr:
        loopuv=np.empty(len(uvattr.data)*3,dtype=np.float32);uvattr.data.foreach_get('vector',loopuv);loopuv=loopuv.reshape(-1,3)
        vertexloops=np.empty(len(mesh.loops),dtype=np.int32);mesh.loops.foreach_get('vertex_index',vertexloops);uv[vertexloops]=loopuv[:,:2]
    # [clip x/y, world depth, uv, ID, anchor world xyz, random xyz, HSV xyz]
    packed=np.concatenate([clip[:,:2]/clip[:,3:4],-local[:,2:3],uv,ids[:,None],fields['PositionX'],fields['Random'],fields['HSV']],axis=1).astype(np.float32)
    packed.tofile(out/f'{layer.name.lower()}-ribbons.bin');triangles.tofile(out/f'{layer.name.lower()}-indices.bin')
    record.update({'ribbons':f'{layer.name.lower()}-ribbons.bin','indices':f'{layer.name.lower()}-indices.bin','vertexStride':15,'vertexCount':len(mesh.vertices),'indexCount':triangles.size})
    meta['layers'].append(record)
    print('SHOT_LAYER',layer.name,record['strokeCount'],record['vertexCount'],flush=True)

# Real cameras, meshes, rigs and animations. Paint meshes/managed guides remain
# outside the source glTF: the browser recreates those effects itself.
for layer in s.paint_filter.layers:layer.get_modifier().show_viewport=False
guides.unregister()  # Export sampling must not regenerate paint for every bone frame.
selected=set()
for layer in s.paint_filter.layers:
    for obj in layer.collection.all_objects:
        if obj.type in {'MESH','ARMATURE','EMPTY'}:
            if obj.type=='MESH':obj['custom_paint_layer']=next(l['id'] for l in meta['layers'] if l['name']==layer.name)
            selected.add(obj)
            if obj.type=='MESH':
                for mod in obj.modifiers:
                    if mod.type=='ARMATURE' and mod.object:selected.add(mod.object)
            parent=obj.parent
            while parent:selected.add(parent);parent=parent.parent
selected.add(s.camera)
for obj in s.objects:
    obj.select_set(obj in selected)
bpy.context.view_layer.objects.active=s.camera
meta['sourcePalette']={m.name:list(m.diffuse_color) for m in bpy.data.materials if m.name.startswith('MAT_')}
bpy.ops.export_scene.gltf(filepath=str(out/'scene.glb'),export_format='GLB',use_selection=True,export_cameras=True,export_animations=not opt.no_animation,export_frame_range=True,export_force_sampling=True,export_extras=True,export_yup=True,export_apply=True)
guides.ensure_current(s)
(out/'shot.json').write_text(json.dumps(meta,indent=2));print('SHOT_GLTF_EXPORTED',flush=True)

if not opt.skip_render:
    s.render.resolution_percentage=100;s.render.use_border=False;s.render.use_crop_to_border=False
    s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8';s.render.image_settings.color_mode='RGBA';s.render.filepath=str(out/'reference.png')
    bpy.ops.render.render(write_still=True)
    for layer in s.paint_filter.layers:layer.get_modifier().show_render=False
    original_post=s.compositing_node_group;s.compositing_node_group=None;s.render.use_compositing=False
    s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_depth='16';s.render.filepath=str(out/'source.exr')
    bpy.ops.render.render(write_still=True)
    # Non-color object labels preserve exact roles; normals remain view-space.
    # Bake evaluated source geometry before assigning IDs. A Geometry Nodes Set
    # Material node otherwise replaces our ID material on the cyclorama/shadow.
    bpy.context.view_layer.update();source_dg=bpy.context.evaluated_depsgraph_get()
    baked={o:bpy.data.meshes.new_from_object(o.evaluated_get(source_dg),depsgraph=source_dg) for o in selected if o.type=='MESH'}
    for obj,data in baked.items():
        obj.modifiers.clear();obj.data=data
    materials=[]
    for record,layer in zip(meta['layers'],s.paint_filter.layers):
        mat=bpy.data.materials.new('EXPORT_ID_'+layer.name);mat.use_nodes=True;mat.node_tree.nodes.clear()
        emission=mat.node_tree.nodes.new('ShaderNodeEmission');emission.inputs['Color'].default_value=(record['id']/255,0,0,1);emission.inputs['Strength'].default_value=1
        output=mat.node_tree.nodes.new('ShaderNodeOutputMaterial');mat.node_tree.links.new(emission.outputs[0],output.inputs['Surface'])
        for obj in layer.collection.all_objects:
            if obj.type=='MESH':
                obj.data=obj.data.copy();obj.data.materials.clear();obj.data.materials.append(mat)
        materials.append(mat)
    # Material override render contains no lighting; use Raw to retain label codes.
    s.world=s.world.copy()
    for n in s.world.node_tree.nodes:
        if n.type=='BACKGROUND':n.inputs['Color'].default_value=(0,0,0,1);n.inputs['Strength'].default_value=0
    s.view_settings.view_transform='Raw';s.view_settings.exposure=0;s.view_settings.gamma=1;s.render.dither_intensity=0
    s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8';s.render.filepath=str(out/'labels.png')
    bpy.ops.render.render(write_still=True)
    normal=bpy.data.materials.new('EXPORT_VIEW_NORMAL');normal.use_nodes=True;normal.node_tree.nodes.clear()
    geom=normal.node_tree.nodes.new('ShaderNodeNewGeometry');transform=normal.node_tree.nodes.new('ShaderNodeVectorTransform');transform.vector_type='NORMAL';transform.convert_from='WORLD';transform.convert_to='CAMERA'
    normal.node_tree.links.new(geom.outputs['Normal'],transform.inputs['Vector'])
    encoded=normal.node_tree.nodes.new('ShaderNodeVectorMath');encoded.operation='MULTIPLY_ADD';encoded.inputs[1].default_value=(.5,.5,.5);encoded.inputs[2].default_value=(.5,.5,.5);normal.node_tree.links.new(transform.outputs[0],encoded.inputs[0])
    e=normal.node_tree.nodes.new('ShaderNodeEmission');normal.node_tree.links.new(encoded.outputs[0],e.inputs['Color']);o=normal.node_tree.nodes.new('ShaderNodeOutputMaterial');normal.node_tree.links.new(e.outputs[0],o.inputs['Surface'])
    s.view_layers[0].material_override=normal;s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_depth='16';s.render.filepath=str(out/'normals.exr');bpy.ops.render.render(write_still=True)
print('CUSTOM_PAINT_SHOT_READY',str(out),flush=True)
