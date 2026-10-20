"""Read missing original material controls; does not save the source file."""
import bpy,sys,json
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
out={}
for group in bpy.data.node_groups:
 if group.bl_idname!='ShaderNodeTree':continue
 for node in group.nodes:
  if node.type=='VALTORGB':out[group.name+'/'+node.name]={'interpolation':node.color_ramp.interpolation,'elements':[(e.position,list(e.color)) for e in node.color_ramp.elements]}
print('NATIVE_SHADER_PROPERTIES '+json.dumps(out),flush=True)
g=bpy.data.node_groups['.Curve Interpolation'];n=g.nodes['Align Rotation to Vector'];print('SPIRAL_ALIGNMENT',n.axis,n.pivot_axis,flush=True)
for s in bpy.data.scenes:
 if s.name not in ['dance','hug']:continue
 print('CAMERA_DOF',s.name,s.camera.data.dof.use_dof,s.camera.data.dof.focus_distance,s.camera.data.dof.aperture_fstop,flush=True)
 for node in s.world.node_tree.nodes:
  print('WORLD_NODE',s.name,node.name,node.bl_idname,[(i.name,[(l.from_node.name,l.from_socket.name) for l in i.links] if i.is_linked else getattr(i,'default_value',None).__str__()) for i in node.inputs],flush=True)
