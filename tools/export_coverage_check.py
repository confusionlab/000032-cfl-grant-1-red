"""Independent native coverage probe fixture; never saves source files."""
import bpy,sys,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from render_context import use_render_branches
from bl_ext.user_default.custom_paint import guides,settings,roi
bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister();use_render_branches(bpy)
w=bpy.data.node_groups['Custom Paint Screen Strokes'];f=bpy.data.node_groups['Custom Paint Coverage Strokes']
wo=next(n for n in w.nodes if n.type=='GROUP_OUTPUT');first=w.nodes['Uncovered-area pass 1'];w.links.new(first.outputs[0],wo.inputs[0])
fo=next(n for n in f.nodes if n.type=='GROUP_OUTPUT');geo=f.nodes['cfl_existing_coverage'].outputs[0]
fields=[]
for n in f.nodes:
 if n.bl_idname=='GeometryNodeRaycast' and n.label.startswith('Decorative coverage'):
  name=n.label+('_id' if n.data_type=='FLOAT' else '_packed')
  fields.append((name,n.outputs['Attribute'],'FLOAT' if n.data_type=='FLOAT' else 'FLOAT_VECTOR'))
for name,value,kind in fields:
 node=f.nodes.new('GeometryNodeStoreNamedAttribute');node.domain='POINT';node.data_type=kind;node.inputs['Name'].default_value=name;f.links.new(geo,node.inputs['Geometry']);f.links.new(value,node.inputs['Value']);geo=node.outputs[0]
verts=f.nodes.new('GeometryNodePointsToVertices');f.links.new(geo,verts.inputs['Points']);f.links.new(verts.outputs[0],fo.inputs[0]);f.update_tag();w.update_tag()
records={}
for l in s.paint_filter.layers:
 m=l.get_modifier();m.show_viewport=True;l.effect_object.update_tag()
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
for l in s.paint_filter.layers:
 mesh=l.effect_object.evaluated_get(dg).data
 vals={}
 for name in ['position','cfl_existing_coverage']+[x[0] for x in fields]:
  a=mesh.attributes.get(name)
  if not a:continue
  k=3 if a.data_type=='FLOAT_VECTOR' else 1;v=np.empty(len(a.data)*k,np.float32);a.data.foreach_get('vector' if k==3 else 'value',v);vals[name]=v.reshape(-1,k).tolist()
 records[l.name]=vals;print('PROBES',l.name,len(mesh.vertices),list(vals),flush=True)
(root/'local/native-coverage.json').write_text(json.dumps(records),encoding='utf-8')
