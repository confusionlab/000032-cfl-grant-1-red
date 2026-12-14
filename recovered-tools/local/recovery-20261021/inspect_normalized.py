import bpy,json,hashlib,sys
from pathlib import Path
out=Path(__file__).parent
root=Path.home()/'Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender'
paths=[root/'Simple Blender.blend',out/'quit-preserved-20261021-090429.blend',root/'Simple Blender.blend1',out.parent/'single-camera/prototype.blend',out.parent/'geometry-camera-shake/live-after.blend']
def val(v):
 if isinstance(v,(str,int,float,bool)) or v is None:return v
 if isinstance(v,bpy.types.ID):return v.name
 if isinstance(v,bpy.types.bpy_struct):return getattr(v,'name',v.bl_rna.identifier)
 try:return list(v)
 except:return str(v)
def props(x):
 d={}
 for p in x.bl_rna.properties:
  if p.identifier in {'rna_type'} or p.type=='COLLECTION':continue
  try:d[p.identifier]=val(getattr(x,p.identifier))
  except:pass
 return d
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,default=str).encode()).hexdigest()
paths=paths[:2]
for i,p in enumerate(paths):
 bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
 for scene in bpy.data.scenes:
  bpy.context.window.scene=scene
  scene.frame_set(101)
  scene.frame_set(100)
  bpy.context.view_layer.update()
 d={'path':str(p),'scenes':{},'objects':{},'actions':{},'meshes':{},'nodes':{}}
 for s in bpy.data.scenes:
  seq=s.sequence_editor
  strips=getattr(seq,'strips',[]) if seq else []
  d['scenes'][s.name]={'start':s.frame_start,'end':s.frame_end,'current':s.frame_current,'fps':s.render.fps,'camera':s.camera.name if s.camera else None,'strips':[{k:val(getattr(t,k,None)) for k in ['name','type','frame_start','frame_final_start','frame_final_end','channel','scene','filepath']} for t in strips]}
 for o in bpy.data.objects:
  d['objects'][o.name]={'type':o.type,'data':o.data.name if o.data else None,'parent':o.parent.name if o.parent else None,'location':list(o.location),'rotation':list(o.rotation_euler),'scale':list(o.scale),'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'modifiers':[props(m) for m in o.modifiers],'constraints':[props(c) for c in o.constraints],'custom':{k:val(v) for k,v in o.items()},'pose':digest([(b.name,list(b.location),list(b.rotation_quaternion),list(b.scale)) for b in o.pose.bones]) if o.pose else None,'camera':props(o.data) if o.type=='CAMERA' else None}
 for a in bpy.data.actions:
  curves=[]
  for l in a.layers:
   for st in l.strips:
    for slot in a.slots:
     cb=st.channelbag(slot)
     if cb:
      for f in cb.fcurves:curves.append([f.data_path,f.array_index,[(list(k.co),list(k.handle_left),list(k.handle_right),k.interpolation) for k in f.keyframe_points]])
  d['actions'][a.name]={'range':list(a.frame_range),'curves':len(curves),'keys':sum(len(c[2]) for c in curves),'hash':digest(curves)}
 for m in bpy.data.meshes:d['meshes'][m.name]={'verts':len(m.vertices),'hash':digest([list(v.co) for v in m.vertices])}
 for n in bpy.data.node_groups:d['nodes'][n.name]=digest([[node.name,node.bl_idname,[(x.name,val(x.default_value)) for x in node.inputs if hasattr(x,'default_value')]] for node in n.nodes])
 (out/f'normalized-{i}.json').write_text(json.dumps(d,indent=2,default=str))
 print('INSPECTED',i,str(p),'scenes',list(d['scenes']),flush=True)
