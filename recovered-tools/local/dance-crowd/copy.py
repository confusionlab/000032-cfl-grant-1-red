import bpy,json

def add_exit_crowd_to_dance():
 exit_scene=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH030');dance=next(s for s in bpy.data.scenes if s.get('sb_shot_id')=='SH040')
 sources=[o for o in exit_scene.objects if o.get('sb_source_id')=='crowd.scatter' and not o.hide_render and not o.hide_viewport]
 assert len(sources)==1,('Expected one visible authored Exit crowd',len(sources));source=sources[0]
 assert not any(o.get('sb_source_id')=='crowd.scatter' for o in dance.objects),'Dance already contains a crowd; inspect before adding another.'
 collection=bpy.data.collections.new('SH040_Dance · Authored Crowd');collection['sb_crowd_layout']=True;dance.collection.children.link(collection)
 chain=[];obj=source
 while obj:chain.append(obj);obj=obj.parent
 mapping={}
 for original in reversed(chain):
  copy=original.copy();copy.name='SH040_Dance.Crowd.AuthoredLayout' if original==source else 'SH040_Dance.Crowd.Control'
  if original==source and original.data:copy.data=original.data.copy()
  if copy.animation_data:
   slot=copy.animation_data.action_slot_handle
   if copy.animation_data.action:copy.animation_data.action=copy.animation_data.action.copy();copy.animation_data.action_slot_handle=slot
   for track in copy.animation_data.nla_tracks:
    for strip in track.strips:
     if strip.action:strip.action=strip.action.copy()
  collection.objects.link(copy);mapping[original]=copy
 for original,copy in mapping.items():
  copy.parent=mapping.get(original.parent);copy.hide_render=False;copy.hide_viewport=False
  for constraint in copy.constraints:
   if hasattr(constraint,'target'):constraint.target=mapping.get(constraint.target,constraint.target)
  if copy.animation_data:
   for fc in copy.animation_data.drivers:
    for variable in fc.driver.variables:
     for target in variable.targets:
      if target.id in mapping:target.id=mapping[target.id]
 dest=mapping[source]
 for original,mod in zip(source.modifiers,dest.modifiers):
  if mod.type=='NODES' and original.node_group:
   settings={i.identifier:getattr(original.properties.inputs,i.identifier).value for i in original.node_group.interface.items_tree if i.item_type=='SOCKET' and i.in_out=='INPUT' and i.socket_type!='NodeSocketGeometry'}
   mod.node_group=original.node_group.copy();mod.node_group.name='SH040_Dance · Authored Crowd Layout';mod.name='Shot.Dance Crowd'
   old_path='modifiers['+json.dumps(original.name)+']';new_path='modifiers['+json.dumps(mod.name)+']'
   if dest.animation_data:
    actions=([dest.animation_data.action] if dest.animation_data.action else [])+[st.action for track in dest.animation_data.nla_tracks for st in track.strips if st.action]
    for action in set(actions):
     for layer in action.layers:
      for strip in layer.strips:
       for bag in strip.channelbags:
        for fc in bag.fcurves:fc.data_path=fc.data_path.replace(old_path,new_path)
    for fc in dest.animation_data.drivers:
     fc.data_path=fc.data_path.replace(old_path,new_path)
     for variable in fc.driver.variables:
      for target in variable.targets:
       if target.id==dest:target.data_path=target.data_path.replace(old_path,new_path)

   for identifier,value in settings.items():getattr(mod.properties.inputs,identifier).value=mapping.get(value,value) if isinstance(value,bpy.types.Object) else value
   if mod.node_group.animation_data and mod.node_group.animation_data.action:mod.node_group.animation_data.action=mod.node_group.animation_data.action.copy()
 dest['purpose']='Dance crowd copied from the current Exit authored layout. Edit Shot.Dance Crowd inputs or its local Geometry Nodes group; Exit remains independent.'
 dance['sb_crowd_mode']='authored';dance['sb_description']='Dance: Red and Black with an independent copy of Exit authored crowd layout.'
 note=bpy.data.texts.get('SCENES · Running Exit Dance')
 if note:
  text=note.as_string().replace('Independent Red and Black rigs/camera, shared original meshes/materials, no crowd collection.','Independent Red and Black rigs/camera, shared original meshes/materials, with an independent copy of Exit authored crowd layout.')
  note.clear();note.write(text)
 bpy.context.view_layer.update()
 return {'sourceScene':exit_scene.name,'destinationScene':dance.name,'source':source.name,'crowd':dest.name,'control':dest.parent.name if dest.parent else None,'group':next(m.node_group.name for m in dest.modifiers if m.type=='NODES'),'objectsCopied':len(mapping),'independentNodeGroup':all(a.node_group!=b.node_group for a,b in zip(source.modifiers,dest.modifiers) if a.type=='NODES')}

def sample_crowd(scene,obj):
 previous=bpy.context.window.scene;bpy.context.window.scene=scene;bpy.context.view_layer.update();mod=next(m for m in obj.modifiers if m.type=='NODES')
 socket=next(i for i in mod.node_group.interface.items_tree if i.item_type=='SOCKET' and i.in_out=='INPUT' and i.name=='Points Only');knob=getattr(mod.properties.inputs,socket.identifier);value=knob.value
 try:
  knob.value=True;obj.update_tag();bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();e=obj.evaluated_get(dg);mesh=e.to_mesh()
  points=[tuple(obj.matrix_world@v.co) for v in mesh.vertices]
  attrs={a.name:[tuple(d.vector) if a.data_type=='FLOAT_VECTOR' else d.value for d in a.data] for a in mesh.attributes if a.name in ['cfl_agent_variant','cfl_agent_rotation','cfl_agent_scale']};e.to_mesh_clear()
 finally:knob.value=value;obj.update_tag();bpy.context.view_layer.update();bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return points,attrs
