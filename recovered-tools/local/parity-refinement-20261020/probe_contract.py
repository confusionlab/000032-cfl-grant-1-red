import bpy,json,sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
for gn in ['.Curve Interpolation','Live Paint Filter','.Pixelsize Resample Curve','.Paint Filter_After']:
 g=bpy.data.node_groups[gn]
 for n in g.nodes:
  if n.type in ['PROXIMITY','SAMPLE_NEAREST','VALTORGB','NORMAL','VALUE'] or n.bl_idname in ['GeometryNodeProximity','GeometryNodeSampleNearest']:
   print('CONTRACT',gn,n.name,{k:str(getattr(n,k)) for k in ['target_element','domain','axis','pivot_axis','invert','space','transform_space'] if hasattr(n,k)},[(s.name,str(s.default_value)) for s in n.outputs if hasattr(s,'default_value')])
   if n.type=='VALTORGB':print('RAMP',n.name,n.color_ramp.interpolation,[(e.position,list(e.color)) for e in n.color_ramp.elements])
