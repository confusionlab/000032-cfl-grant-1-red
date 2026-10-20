import bpy,json
from pathlib import Path
r=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(r/'local/blender-source.blend'),load_ui=False)
g=bpy.data.node_groups['.Texture Atlas']
for n in g.nodes:
 if n.type not in ['MATH','MAP_RANGE','MAPPING']:continue
 print('ATLAS_NODE',n.name,getattr(n,'operation',getattr(n,'interpolation_type','')),{i:[(l.from_node.name,l.from_socket.name) for l in v.links] if v.links else str(getattr(v,'default_value','')) for i,v in enumerate(n.inputs)},flush=True)
