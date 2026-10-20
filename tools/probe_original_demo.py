import bpy,sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
bpy.ops.wm.open_mainfile(filepath=r'G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Custom Paint\Demo\Migrated Test System\reference\confusion_grant_03.blend',load_ui=False,use_scripts=False)
for sn,f in [('dance',25),('hug',94)]:
 s=bpy.data.scenes[sn];bpy.context.window.scene=s;s.frame_set(f)
 for o in s.objects:
  for m in o.modifiers:
   if m.type!='NODES':continue
   print('MODIFIER',sn,o.name,[p.identifier for p in m.bl_rna.properties],flush=True)
   print('PROPERTIES',type(m.properties),[p.identifier for p in m.properties.bl_rna.properties],flush=True)
   for p in m.properties.bl_rna.properties:
    if p.identifier!='rna_type':print('PROP',p.identifier,str(getattr(m.properties,p.identifier)),flush=True)
   if hasattr(m,'inputs'):
    for i in m.inputs:
     print('INPUT_RNA',[p.identifier for p in i.bl_rna.properties],flush=True)
     print('INPUT',str(i),getattr(i,'identifier',None),getattr(i,'value',None),flush=True)
   if 'PAINTFILTER' in o.name:
    dg=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(dg)
    print('PAINT_MESH',o.name,len(ev.data.vertices),flush=True)
