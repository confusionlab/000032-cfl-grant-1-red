"""Independent native ribbon winding and material-attribute measurements."""
import bpy,sys,json
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];bpy.ops.wm.open_mainfile(filepath=a[0],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);s=bpy.data.scenes['hug'];bpy.context.window.scene=s;s.frame_set(94);o=bpy.data.objects['Main_PAINTFILTER_LAYER.003'];o.hide_viewport=False
for mod in o.modifiers:mod.show_viewport=True
bpy.context.view_layer.update();ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh();ids=mesh.attributes['Stroke ID'];rows=[]
for poly in list(mesh.polygons)[:16]:
 row={'id':ids.data[poly.vertices[0]].value,'front':poly.normal.dot(s.camera.location-poly.center)>0,'normal':list(poly.normal)}
 for name in ['Random','HSV','Canvas Texture']:
  attr=mesh.attributes[name];value=attr.data[poly.index if attr.domain=='FACE' else poly.vertices[0]];row[name]=list(value.vector if hasattr(value,'vector') else value.color)
 rows.append(row)
print('NATIVE_RIBBON_SHADING',json.dumps(rows[:5]),flush=True)
for group in bpy.data.node_groups:
 if group.bl_idname!='ShaderNodeTree':continue
 for node in group.nodes:
  if node.type=='NORMAL':print('NATIVE_LIGHT_NORMAL',group.name,node.name,list(node.outputs[0].default_value),flush=True)
