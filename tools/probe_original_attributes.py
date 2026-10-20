"""Independent native stroke measurements, validation only. Never saves a blend."""
import bpy,sys,json,numpy as np
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.open_mainfile(filepath=args[0],load_ui=False,use_scripts=False)
sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy)
report={}
for name,frame in [('dance',25),('hug',94)]:
 s=bpy.data.scenes[name];bpy.context.window.scene=s;s.frame_set(frame)
 for o in s.objects:
  if 'PAINTFILTER_LAYER' in o.name:
   for modifier in o.modifiers:modifier.show_viewport=True
 bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
 camera=np.array(s.camera.matrix_world.inverted());projection=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y))
 report[name]={}
 for o in s.objects:
  if 'PAINTFILTER_LAYER' not in o.name:continue
  ev=o.evaluated_get(dg);mesh=ev.to_mesh();count=len(mesh.vertices)
  if not count:continue
  ids=np.empty(count,np.int32);mesh.attributes['Stroke ID'].data.foreach_get('value',ids)
  positions=np.empty(count*3,np.float32);mesh.vertices.foreach_get('co',positions);positions=positions.reshape(-1,3)
  attrs={}
  for attr_name in ['PositionX','Window Space','Min/Max Threshold','Distance','Direction','Flatten Offset','Opacity']:
   attr=mesh.attributes.get(attr_name)
   if not attr:continue
   vector=attr.data_type=='FLOAT_VECTOR';values=np.empty(count*(3 if vector else 1),np.float32);attr.data.foreach_get('vector' if vector else 'value',values)
   attrs[attr_name]=values.reshape(-1,3) if vector else values
  unique,starts,counts=np.unique(ids,return_index=True,return_counts=True)
  samples=[]
  for row in np.linspace(0,len(unique)-1,24,dtype=int):
   ident,start,amount=unique[row],starts[row],counts[row]
   if amount!=60:continue
   points=positions[ids==ident];view=np.c_[points,np.ones(len(points))]@camera.T;clip=view@projection.T
   uv=(clip[:,:2]/clip[:,3:4]+1)*.5;uv[:,0]*=s.render.resolution_x/s.render.resolution_y
   curve=uv.reshape(12,5,2).mean(axis=1);width=np.linalg.norm(uv.reshape(12,5,2)[:,0]-uv.reshape(12,5,2)[:,-1],axis=1)
   samples.append({'id':int(ident),'attributes':{k:np.asarray(v[start]).tolist() for k,v in attrs.items()},'projectedLength':float(np.linalg.norm(np.diff(curve,axis=0),axis=1).sum()),'projectedWidth':float(np.median(width)),'path':curve.tolist()})
  valid=starts[counts==60]; blocks=positions[valid[:,None]+np.arange(60)[None,:]]
  view=np.concatenate([blocks,np.ones((*blocks.shape[:2],1))],axis=2)@camera.T; clip=view@projection.T; uv=(clip[:,:,:2]/clip[:,:,3:4]+1)*.5;uv[:,:,0]*=s.render.resolution_x/s.render.resolution_y
  ribbons=uv.reshape(-1,12,5,2); centers=ribbons.mean(axis=2)
  lengths=np.linalg.norm(np.diff(centers,axis=1),axis=2).sum(axis=1); widths=np.median(np.linalg.norm(ribbons[:,:,0]-ribbons[:,:,-1],axis=2),axis=1)
  quantiles=lambda v:dict(zip(['min','p10','median','p90','max'],np.quantile(v,[0,.1,.5,.9,1]).tolist()))
  extras=[]
  for ident,start,amount in zip(unique[counts!=60],starts[counts!=60],counts[counts!=60]):
   points=positions[ids==ident];view=np.c_[points,np.ones(len(points))]@camera.T;extras.append({'id':int(ident),'vertices':int(amount),'paintDepth':quantiles(-view[:,2]),'flattenOffset':quantiles(attrs['Flatten Offset'][ids==ident])})
  report[name][o.name]={'projectionY':float(projection[1,1]),'strokeCount':len(valid),'lengths':quantiles(lengths),'widths':quantiles(widths),'rawThreshold':quantiles(attrs['Min/Max Threshold'][valid]),'extraGeometry':extras,'samples':samples}
  ev.to_mesh_clear()
Path(args[1]).write_text(json.dumps(report,indent=2),encoding='utf-8')
print('NATIVE_ATTRIBUTE_MEASUREMENTS',flush=True)
