import bpy, json, sys
from pathlib import Path
root=Path(sys.argv[sys.argv.index('--')+1])
report={}
for rel in ['assets/human/human.blend','assets/crowd/crowd_system.blend','assets/environments/studio_cyclorama.blend','lookdev/palette.blend','animation/idle.blend']:
    with bpy.data.libraries.load(str(root/rel),link=False) as (src,dst):
        report[rel]={k:list(getattr(src,k)) for k in ['collections','objects','node_groups','materials','actions']}
        if 'crowd_system' in rel: dst.node_groups=src.node_groups
for ng in bpy.data.node_groups:
    report[ng.name]={'interface':[(i.name,i.identifier,i.socket_type,str(getattr(i,'default_value',None))) for i in ng.interface.items_tree if i.item_type=='SOCKET'],'nodes':[(n.name,n.bl_idname,[(i.name,str(i.default_value)) for i in n.inputs if i.type in {'OBJECT','COLLECTION'}]) for n in ng.nodes]}
print(json.dumps(report,indent=2),flush=True)
(Path(__file__).parent/'libraries.json').write_text(json.dumps(report,indent=2))
