import bpy, json, sys, collections
from pathlib import Path
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=str(Path('local/rig-fix/live-before.blend').resolve()), use_scripts=False)
bpy.context.window.scene=bpy.data.scenes['01_ASSETS']
bpy.context.view_layer.update()
report={'objects':[],'bones':[],'weights':{},'collections':[]}
for obj in bpy.data.objects:
    if obj.type in {'ARMATURE','MESH'}:
        report['objects'].append({'name':obj.name,'data':obj.data.name,'parent':obj.parent.name if obj.parent else None,'matrix':[list(r) for r in obj.matrix_basis], 'world':[list(r) for r in obj.matrix_world], 'groups':[g.name for g in obj.vertex_groups] if obj.type=='MESH' else None,'modifiers':[(m.name,m.type, m.object.name if m.type=='ARMATURE' and m.object else None) for m in obj.modifiers],'action':obj.animation_data.action.name if obj.animation_data and obj.animation_data.action else None,'props':{k:str(v) for k,v in obj.items()}})
for c in bpy.data.collections:
    if c.get('sb_asset_master'):
        report['collections'].append({'name':c.name,'objects':[o.name for o in c.all_objects],'props':{k:str(v) for k,v in c.items()}})
rig=bpy.data.objects['Human.Rig']; body=bpy.data.objects['Human.Body']
for b in rig.data.bones:
    report['bones'].append({'name':b.name,'head':list(b.head_local),'tail':list(b.tail_local),'parent':b.parent.name if b.parent else None,'connected':b.use_connect,'deform':b.use_deform})
for group in body.vertex_groups:
    vs=[(v, next((g.weight for g in v.groups if g.group==group.index),0)) for v in body.data.vertices]
    vs=[(v,w) for v,w in vs if w>0.001]
    if vs:
        report['weights'][group.name]={'count':len(vs),'total':sum(w for _,w in vs),'centroid':[sum(v.co[i]*w for v,w in vs)/sum(w for _,w in vs) for i in range(3)],'bounds':[[min(v.co[i] for v,w in vs) for i in range(3)],[max(v.co[i] for v,w in vs) for i in range(3)]]}
report['mesh']={'vertices':len(body.data.vertices),'bounds':[[min(v.co[i] for v in body.data.vertices) for i in range(3)],[max(v.co[i] for v in body.data.vertices) for i in range(3)]]}
Path('local/rig-fix/inspection.json').write_text(json.dumps(report,indent=2))
print('MESH',report['mesh'])
for o in report['objects']:
    if o['name'] in ['Human.Body','Human.Rig','Red.Body','Red.Rig','Black.Body','Black.Rig']:
        print('OBJECT',json.dumps(o))
for b in report['bones']:
    if any(s in b['name'] for s in ['Leg','Foot','Toe','Hips']): print('BONE',b,'WEIGHT',report['weights'].get(b['name']))
