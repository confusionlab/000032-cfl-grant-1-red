import bpy,json,sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
print('LIBRARIES',[(x.name,x.filepath,x.users) for x in bpy.data.libraries],flush=True)
for name in ['collections','objects','meshes','armatures','materials','node_groups','worlds','actions','images']:
    print('LINKED',name,[(x.name,x.library.filepath,x.users) for x in getattr(bpy.data,name) if x.library],flush=True)
for s in bpy.data.scenes:
 print('SCENE',s.name,len(s.objects),flush=True)
 for o in s.objects:
  if o.type in {'ARMATURE','MESH'}:print('OBJECT',o.name,o.type,o.data.name,'modifiers',[(m.name,m.type) for m in o.modifiers],flush=True)
