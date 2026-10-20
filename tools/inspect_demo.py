"""Read-only inventory of original demo motion."""
import bpy, json, sys
from pathlib import Path
source=Path(sys.argv[sys.argv.index('--')+1]); dest=Path(sys.argv[sys.argv.index('--')+2])
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
report={'source':str(source),'scenes':[]}
for s in bpy.data.scenes:
 report['scenes'].append({'name':s.name,'range':[s.frame_start,s.frame_end],'fps':s.render.fps/s.render.fps_base,'resolution':[s.render.resolution_x,s.render.resolution_y],'camera':s.camera.name if s.camera else None,'objects':[{'name':o.name,'type':o.type,'parent':o.parent.name if o.parent else None,'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'nla':[(t.name,[(st.name,st.frame_start,st.frame_end,st.action.name if st.action else None) for st in t.strips]) for t in o.animation_data.nla_tracks] if o.animation_data else [],'modifiers':[(m.name,m.type,m.node_group.name if m.type=='NODES' and m.node_group else m.object.name if m.type=='ARMATURE' and m.object else None) for m in o.modifiers],'hidden':[o.hide_viewport,o.hide_render],'materials':[m.name for m in o.data.materials if m] if o.type=='MESH' else [],'collections':[c.name for c in o.users_collection]} for o in s.objects]})
report['actions']=[{'name':a.name,'range':list(a.frame_range)} for a in bpy.data.actions]
dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print('DEMO_INSPECTED',str(dest),flush=True)
