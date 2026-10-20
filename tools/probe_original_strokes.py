"""Independent native numerical fixtures, for validation only (not app assets)."""
import bpy,sys,json
from pathlib import Path
import numpy as np
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:];root=Path(__file__).resolve().parents[1]
bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False)
sys.path.insert(0,str(Path(__file__).parent));from render_context import use_render_branches
use_render_branches(bpy)
report={}
for scene,frame in [('dance',25),('hug',94)]:
 s=bpy.data.scenes[scene];bpy.context.window.scene=s;s.frame_set(frame)
 for obj in s.objects:
  if 'PAINTFILTER_LAYER' not in obj.name:continue
  m=next(m for m in obj.modifiers if m.type=='NODES');m.show_viewport=True
 bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();cam=np.array(s.camera.matrix_world.inverted());pr=np.array(s.camera.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y));report[scene]={}
 for obj in s.objects:
  if 'PAINTFILTER_LAYER' not in obj.name:continue
  ev=obj.evaluated_get(dg);mesh=ev.to_mesh();pos=np.array([v.co[:] for v in mesh.vertices]);ids=mesh.attributes.get('Stroke ID');
  if not len(pos) or not ids:continue
  # Attribute on curve becomes point IDs in the generated ribbon.
  ix=np.array([d.value for d in ids.data]);uv=mesh.attributes.get('UVMap');anchors=mesh.attributes.get('PositionX')
  view=np.c_[pos,np.ones(len(pos))]@cam.T;clip=view@pr.T;xy=clip[:,:2]/clip[:,3:4]
  unique,starts,counts=np.unique(ix,return_index=True,return_counts=True)
  rows=[]
  for i,start,count in zip(unique,starts,counts):
   points=xy[ix==i];rows.append({'id':int(i),'count':int(count),'center':points.mean(axis=0).tolist(),'size':np.ptp(points,axis=0).tolist(),'path':points.tolist() if len(rows)<2 else []})
  report[scene][obj.name]={'vertices':len(pos),'attributes':[(a.name,a.domain,a.data_type,len(a.data)) for a in mesh.attributes],'strokes':len(rows),'rows':rows}
  ev.to_mesh_clear()
(root/'local/original-demo/native-stroke-fixture.json').write_text(json.dumps(report),encoding='utf-8');print('NATIVE_STROKE_FIXTURE',flush=True)
