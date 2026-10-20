"""Export raw evaluated source triangles for exact continuous GPU queries."""
from pathlib import Path
import numpy as np

def export_source_surfaces(bpy,scene,out):
 dg=bpy.context.evaluated_depsgraph_get();inv=np.array(scene.camera.matrix_world.inverted(),np.float64);proj=np.array(scene.camera.calc_matrix_camera(dg,x=scene.render.resolution_x,y=scene.render.resolution_y),np.float64);aspect=scene.render.resolution_x/scene.render.resolution_y
 result={}
 for layer in scene.paint_filter.layers:
  triangles=[]
  for obj in layer.collection.all_objects:
   if obj.type!='MESH':continue
   evaluated=obj.evaluated_get(dg);mesh=evaluated.to_mesh();mesh.calc_loop_triangles();p=np.empty(len(mesh.vertices)*3,np.float32);mesh.vertices.foreach_get('co',p);p=p.reshape(-1,3)
   transform=inv@np.array(obj.matrix_world);view=p@transform[:3,:3].T+transform[:3,3]
   clip=np.concatenate([view,np.ones((len(view),1))],axis=1)@proj.T
   xy=clip[:,:2]/clip[:,3:4]*.5+.5;xy[:,0]*=aspect
   projected=np.concatenate([xy,1/np.maximum(1e-6,-view[:,2:3])],axis=1)
   ix=np.array([t.vertices[:] for t in mesh.loop_triangles]);triangles.append(projected[ix].reshape(-1,3));evaluated.to_mesh_clear()
  file='surface-'+layer.name.lower()+'.bin';values=np.concatenate(triangles).astype(np.float32);values.tofile(Path(out)/file);result[layer.name]=file;print('SURFACE',layer.name,len(values)//3,flush=True)
 return result

if __name__=='__main__':
 import bpy,json,sys
 root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(Path(__file__).resolve().parent))
 from render_context import use_render_branches
 from bl_ext.user_default.custom_paint import guides,settings,roi
 bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
 s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister();use_render_branches(bpy)
 files=export_source_surfaces(bpy,s,root/'public/shot');p=root/'public/shot/shot.json';x=json.loads(p.read_text(encoding='utf-8'))
 for l in x['layers']:l['sourceSurface']=files[l['name']]
 p.write_text(json.dumps(x,indent=2),encoding='utf-8')
