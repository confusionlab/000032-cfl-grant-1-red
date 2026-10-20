"""Export original demo settings, raw color-only occluders and unpainted lighting.
Read-only Blender source; no paint ribbons or final paint pixels are exported.
Reuses the already exported evaluated source meshes in animation.json.
"""
import bpy,json,sys,argparse
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
out=Path(a.output).resolve();target=out/'original';target.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),load_ui=False,use_scripts=False)
for image in bpy.data.images:
 if 'anniversary_lounge' in image.name:image.filepath=str(target/'anniversary_lounge_2k.hdr');image.reload()
manifest=json.loads((out/'animation.json').read_text(encoding='utf-8'));manifest['appearance']='original-demo/1';manifest['paintSource']='Evaluated unpainted meshes, original linear lighting, and separate animated color-only occluders. All stroke construction and shading run in Three.js.'
def settings(m):
 result={}
 for socket in m.node_group.interface.items_tree:
  if socket.item_type!='SOCKET' or socket.in_out!='INPUT':continue
  entry=getattr(m.properties.inputs,socket.identifier,None)
  if entry is not None and hasattr(entry,'value'):
   v=entry.value
   if isinstance(v,(float,int,bool,str)):result[socket.name]=v
   elif not isinstance(v,bpy.types.ID):
    try:result[socket.name]=list(v)
    except:pass
 return result
def flat(m):return [float(v) for row in m.transposed() for v in row]
for record in manifest['shots']:
 s=bpy.data.scenes[record['id']];bpy.context.window.scene=s
 record['paintLayers']=[]
 for name,roles in [('Layer_PAINTFILTER_LAYER'+('.003' if s.name=='hug' else ''),[1,3,4]),('Main_PAINTFILTER_LAYER'+('.003' if s.name=='hug' else ''),[2])]:
  obj=bpy.data.objects[name];m=next(m for m in obj.modifiers if m.type=='NODES')
  record['paintLayers'].append({'name':'Environment' if roles[0]==1 else 'Main','roles':roles,'settings':settings(m)})
 record['post']={'embossStrength':0,'embossDirection':0,'aberration':0,'noise':0,'chromaNoise':0}
 frames=record['frames'];folder=target/s.name;folder.mkdir(exist_ok=True)
 # This mesh must remain out of the stroke source, labels, and contour field.
 sphere=s.objects.get('Sphere')
 if sphere:
  mesh=sphere.data;mesh.calc_loop_triangles();pos=np.array([v.co[:] for v in mesh.vertices],np.float32);ix=np.array([t.vertices[:] for t in mesh.loop_triangles]);pos[ix].reshape(-1,3).tofile(target/'pigment-sphere.bin')
  record['colorOccluderMesh']='original/pigment-sphere.bin'
 for f in frames:
  s.frame_set(f['frame']);bpy.context.view_layer.update()
  f['colorOccluders']=([{'name':'Sphere','matrixWorld':flat(sphere.matrix_world),'color':[0,0,0],'enabled':not sphere.hide_viewport,'artistHideRender':sphere.hide_render}] if sphere else [])
  f['originalLighting']=f'original/{s.name}/{f["frame"]:04d}.exr'
 # Publish metadata first; existing files can be reused across resumable runs.
 (out/'original.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 for o in s.objects:
  for m in o.modifiers:
   if m.type=='NODES' and m.node_group and m.node_group.name.startswith('Live Paint Filter'):o.hide_render=True
 s.compositing_node_group=None;s.render.use_compositing=False;s.render.resolution_percentage=100;s.render.use_border=False;s.render.use_crop_to_border=False
 s.render.image_settings.file_format='OPEN_EXR';s.render.image_settings.color_mode='RGBA';s.render.image_settings.color_depth='16';s.render.image_settings.exr_codec='ZIP'
 for f in frames:
  if a.preview and f['frame'] not in ([1,25,80] if s.name=='dance' else [46,70,94,120,137]):continue
  dest=out/f['originalLighting']
  if dest.exists():continue
  s.frame_set(f['frame']);s.render.filepath=str(dest);bpy.ops.render.render(write_still=True)
  print('ORIGINAL_RAW_LIGHTING',s.name,f['frame'],flush=True)
(out/'original.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('ORIGINAL_DEMO_EXPORTED',flush=True)
