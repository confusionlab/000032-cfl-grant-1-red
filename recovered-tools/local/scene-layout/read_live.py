import bpy,json
from mathutils import Vector

def props(o):return {k:repr(v) for k,v in o.items() if k.startswith('sb_')}
def obj(o):
 result={'name':o.name,'type':o.type,'parent':o.parent.name if o.parent else None,'data':o.data.name if o.data else None,'hiddenRender':o.hide_render,'hiddenViewport':o.hide_viewport,'localHidden':o.hide_get() if o.name in bpy.context.view_layer.objects else None,'location':list(o.location),'scale':list(o.scale),'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'collections':[c.name for c in o.users_collection],'constraints':[(c.type,getattr(c,'target',None).name if getattr(c,'target',None) else None) for c in o.constraints],'props':props(o)}
 result['modifiers']=[]
 for m in o.modifiers:
  entry={'name':m.name,'type':m.type}
  if m.type=='NODES' and m.node_group:
   entry.update(group=m.node_group.name,inputs=[(p.name,p.identifier,repr(getattr(m.properties.inputs,p.identifier).value)) for p in m.node_group.interface.items_tree if p.item_type=='SOCKET' and p.in_out=='INPUT'])
  result['modifiers'].append(entry)
 return result
scenes=[]
for s in bpy.data.scenes:
 entry={'name':s.name,'camera':s.camera.name if s.camera else None,'frame':s.frame_current,'range':[s.frame_start,s.frame_end],'props':props(s),'collections':[(c.name,props(c),[o.name for o in c.objects]) for c in s.collection.children],'objects':[obj(o) for o in s.objects]}
 if s.sequence_editor:entry['strips']=[{'name':st.name,'type':st.type,'scene':st.scene.name if st.type=='SCENE' and st.scene else None,'start':st.frame_start,'visibleRange':[st.frame_final_start,st.frame_final_end],'channel':st.channel} for st in s.sequence_editor.strips]
 scenes.append(entry)
groups={m.node_group for o in bpy.data.objects for m in o.modifiers if m.type=='NODES' and m.node_group and 'crowd' in (o.name+m.node_group.name).lower()}
result={'file':bpy.data.filepath,'currentScene':bpy.context.scene.name,'selected':[o.name for o in bpy.context.selected_objects],'scenes':scenes,'crowdGroups':[{'name':g.name,'nodes':[{'name':n.name,'type':n.bl_idname,'inputs':[(p.name,repr(p.default_value)) for p in n.inputs if hasattr(p,'default_value') and not p.is_linked]} for n in g.nodes],'links':[(l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name) for l in g.links]} for g in groups]}
