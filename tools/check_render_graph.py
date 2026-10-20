"""Capture the actual RENDER depsgraph to validate exported calibration geometry."""
import bpy,sys,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
from bl_ext.user_default.custom_paint import guides,settings,roi
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister()
captured=[]
def capture(scene,dg):
 if dg.mode!='RENDER':return
 print('RENDER_DG',dg.mode,flush=True)
 for l in scene.paint_filter.layers:
  mesh=l.effect_object.evaluated_get(dg).data
  print('RENDER_MESH',l.name,len(mesh.vertices),flush=True)
  if not len(mesh.vertices):continue
  a=mesh.attributes['position'];v=np.empty(len(a.data)*3,np.float32);a.data.foreach_get('vector',v)
  v.tofile(root/'local'/('render-'+l.name.lower()+'-positions.bin'))
 captured.append(True)
bpy.app.handlers.frame_change_post.append(capture);bpy.app.handlers.depsgraph_update_post.append(capture)
s.compositing_node_group=None;s.render.use_compositing=False;s.render.image_settings.file_format='PNG';s.render.image_settings.color_depth='8';s.render.resolution_percentage=100;s.render.filepath=str(root/'local/native-current-prepost.png');bpy.ops.render.render(write_still=True)
print('CAPTURED',len(captured),flush=True)
