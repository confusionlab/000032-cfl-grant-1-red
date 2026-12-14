import bpy,json,time
from pathlib import Path
p=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender/Simple Blender.blend')
bpy.ops.wm.open_mainfile(filepath=str(p),use_scripts=False)
r={'file':str(p),'scenes':[]}
for s in bpy.data.scenes:
 bpy.context.window.scene=s
 t=time.perf_counter();bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
 a=[]
 for o in s.objects:
  if o.get('sb_source_id',o.get('sb_id'))!='crowd.scatter':continue
  m=next(m for m in o.modifiers if m.type=='NODES')
  vals={i.name:str(getattr(m.properties.inputs,i.identifier).value) for i in m.node_group.interface.items_tree if i.item_type=='SOCKET' and i.in_out=='INPUT' and i.socket_type!='NodeSocketGeometry'}
  a.append({'name':o.name,'mesh':o.data.name,'vertices':len(o.data.vertices),'settings':vals,'nodes':len(m.node_group.nodes),'group':m.node_group.name,'mods':[(x.name,x.type) for x in o.modifiers]})
 r['scenes'].append({'name':s.name,'crowds':a,'updateMs':(time.perf_counter()-t)*1000})
r['groups']=[{'name':g.name,'nodes':[(n.name,n.bl_idname) for n in g.nodes]} for g in bpy.data.node_groups if 'Crowd' in g.name]
Path('local/crowd-surface/before.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r['scenes'],indent=2),flush=True)
