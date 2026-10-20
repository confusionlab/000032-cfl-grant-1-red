import bpy,json,numpy as np
from pathlib import Path
r=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(r/'local/blender-source.blend'),load_ui=False)
g=bpy.data.node_groups['Custom Paint Oil Surface']
print('ATLAS_MAP',bpy.data.node_groups['.Texture Atlas'].nodes['Map Range.003'].interpolation_type,flush=True)
for name in ['Separate Color.009','Combine Color.001','Mix.010','Map Range.003','Map Range.005','Map Range.008']:n=g.nodes[name];print('NODE',name,'mode',getattr(n,'mode',None),'clamp',getattr(n,'clamp_result',None),'interp',getattr(n,'interpolation_type',None),flush=True)
for l in bpy.context.scene.paint_filter.layers:
 print('FILTER_MATRIX',l.name,[list(row) for row in l.effect_object.matrix_world],flush=True)
 m=l.effect_object.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
 for name in ['Min/Max Threshold','Canvas Texture','Canvas','HSV','Back Plane','Random','Opacity']:
  a=m.attributes.get(name)
  print('FIELD',l.name,name,a.data[0] if a else None,tuple(a.data[0].color) if a and a.data_type=='FLOAT_COLOR' else tuple(a.data[0].vector) if a and a.data_type=='FLOAT_VECTOR' else a.data[0].value if a else None,flush=True)
