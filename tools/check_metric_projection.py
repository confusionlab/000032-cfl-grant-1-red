import bpy,numpy as np,json
from pathlib import Path
r=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(r/'local/blender-source.blend'),load_ui=False)
from bl_ext.user_default.custom_paint import guides,settings,roi
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister()
import sys;sys.path.insert(0,str(r/'tools'));from render_context import use_render_branches
use_render_branches(bpy);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();mvp=np.array(s.camera.calc_matrix_camera(dg,x=4096,y=2160))@np.array(s.camera.matrix_world.inverted())
records={}
for l in s.paint_filter.layers:
 m=l.effect_object.evaluated_get(dg).data
 def attr(name):
  a=m.attributes[name];v=np.empty(len(a.data)*3,np.float32);a.data.foreach_get('vector',v);return v.reshape(-1,3)
 p=attr('position');clip=np.c_[p,np.ones(len(p))]@mvp.T;project=(clip[:,:2]/clip[:,3:4]*.5+.5)*[4096/2160,1];metric=attr('cfl_screen_metric')[:,:2];d=np.linalg.norm(project-metric,axis=1)*2160
 print('PROJECTION_ERROR',l.name,np.quantile(d,[.5,.9,1]).tolist(),flush=True)
 ids=np.empty(len(m.attributes['Stroke ID'].data),np.int32);m.attributes['Stroke ID'].data.foreach_get('value',ids);unique,first=np.unique(ids,return_index=True);view=np.c_[p,np.ones(len(p))]@np.array(s.camera.matrix_world.inverted()).T
 def scalar(name):
  v=np.empty(len(m.attributes[name].data),np.float32);m.attributes[name].data.foreach_get('value',v);return v
 distances=scalar('cfl_source_distance');ranks=scalar('cfl_depth_rank');passes=scalar('cfl_coverage_pass')
 records[l.name]=[{'id':int(ids[i])&0xffffffff,'depth':float(-view[i+2,2]),'distance':float(distances[i]),'rank':float(ranks[i]),'pass':int(passes[i])} for i in first]
 np.c_[metric,project].astype(np.float32).tofile(r/'local'/('projection-'+l.name.lower()+'.bin'))

(r/'local/native-depths.json').write_text(json.dumps(records),encoding='utf-8')
