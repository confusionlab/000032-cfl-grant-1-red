import bpy,sys
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False);sys.path.insert(0,str(Path(__file__).parent))
from render_context import use_render_branches
use_render_branches(bpy);scene=bpy.data.scenes['dance'];bpy.context.window.scene=scene;obj=bpy.data.objects['Main_PAINTFILTER_LAYER'];m=next(m for m in obj.modifiers if m.type=='NODES');group=m.node_group.copy();m.node_group=group;output=next(n for n in group.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output);socket=next(i for i in output.inputs if i.type=='GEOMETRY')
for link in list(socket.links):group.links.remove(link)
group.links.new(group.nodes['Separate Geometry.005'].outputs['Inverted'],socket);obj.hide_viewport=False;m.show_viewport=True
for frame in [2,56]:
 scene.frame_set(frame);bpy.context.view_layer.update()
 def count():
  ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh();n=len(mesh.vertices);ev.to_mesh_clear();return n
 original=count()
 for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:group.nodes[name].inputs['B'].default_value=.0001
 group.update_tag();obj.update_tag();bpy.context.view_layer.update();fixed=count();print('MEMBERSHIP_PRECISION',frame,original,fixed,flush=True)
 for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:group.nodes[name].inputs['B'].default_value=.00001
 group.update_tag();obj.update_tag()
