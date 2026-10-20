"""Read-only original demo/node inventory. Run with --factory-startup."""
import bpy,json,sys
from pathlib import Path
a=sys.argv[sys.argv.index('--')+1:];source=Path(a[0]);dest=Path(a[1]);dest.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
def value(v):
 if isinstance(v,bpy.types.ID):return {'name':v.name,'type':v.__class__.__name__}
 if isinstance(v,(str,float,int,bool)) or v is None:return v
 try:return [value(x) for x in v]
 except:return str(v)
def socket(s):
 d={'name':s.name,'identifier':s.identifier,'type':getattr(s,'type',getattr(s,'socket_type',''))}
 if hasattr(s,'default_value'):d['value']=value(s.default_value)
 return d
def properties(m):
 try:return {k:value(m[k]) for k in m.keys()}
 except TypeError:
  if m.type!='NODES' or not m.node_group:return {}
  result={}
  for s in m.node_group.interface.items_tree:
   if s.item_type!='SOCKET' or s.in_out!='INPUT':continue
   entry=getattr(m.properties.inputs,s.identifier,None)
   if entry is not None and (s.socket_type=='NodeSocketMenu' or hasattr(entry,'value')):
    result[s.identifier]=value(entry.get('value') if s.socket_type=='NodeSocketMenu' else entry.value)
  return result
def tree(g):
 return {'name':g.name,'type':g.bl_idname,'interface':[socket(x) for x in g.interface.items_tree if x.item_type=='SOCKET'],
 'nodes':[{'name':n.name,'type':n.bl_idname,'label':n.label,'inputs':[socket(s) for s in n.inputs],'outputs':[socket(s) for s in n.outputs],
          **{k:value(getattr(n,k)) for k in ['node_tree','image','operation','blend_type','data_type','mode','interpolation_type','clamp','clamp_result','clamp_factor','use_clamp','vector_type','convert_from','convert_to','distribution','domain','noise_dimensions','noise_type','normalize','attribute_name','uv_map','is_active_output','target'] if hasattr(n,k)}} for n in g.nodes],
 'links':[[l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier] for l in g.links]}
report={'source':str(source),'scenes':[],'groups':[tree(g) for g in bpy.data.node_groups],'materials':[],'images':[]}
for s in bpy.data.scenes:
 if s.name not in ['dance','hug']:continue
 report['scenes'].append({'name':s.name,'frame':s.frame_current,'range':[s.frame_start,s.frame_end],'resolution':[s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage],
 'camera':s.camera.name,'world':s.world.name if s.world else None,'engine':s.render.engine,'view':{k:value(getattr(s.view_settings,k)) for k in ['view_transform','look','exposure','gamma']},
 'post':s.compositing_node_group.name if s.compositing_node_group else None,
 'objects':[{'name':o.name,'type':o.type,'hidden':[o.hide_viewport,o.hide_render,o.hide_get()], 'collections':[c.name for c in o.users_collection],'matrix':value(o.matrix_world),'materials':[m.name for m in o.data.materials if m] if o.type=='MESH' else [],
 'modifiers':[{'name':m.name,'type':m.type,'group':m.node_group.name if m.type=='NODES' and m.node_group else None,'viewport':m.show_viewport,'render':m.show_render,'inputs':properties(m)} for m in o.modifiers]} for o in s.objects]})
for m in bpy.data.materials:
 report['materials'].append({'name':m.name,'diffuse':value(m.diffuse_color),'tree':tree(m.node_tree) if m.use_nodes else None})
for im in bpy.data.images:report['images'].append({'name':im.name,'size':value(im.size),'file':im.filepath,'colorspace':im.colorspace_settings.name,'packed':bool(im.packed_file)})
dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print('ORIGINAL_PAINT_INSPECTED',dest,flush=True)
