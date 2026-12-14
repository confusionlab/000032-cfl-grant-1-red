import bpy
cam=bpy.data.objects['SH020_Movement.Camera']; shake=bpy.data.objects['SH020.Red.CameraShake']
def action_info(o):
 a=o.animation_data
 return {'action':a.action.name,'slot':a.action_slot.identifier,'paths':sorted(set(f.data_path for l in a.action.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves)),'nla':len(a.nla_tracks),'drivers':len(a.drivers)} if a and a.action else None
mod=shake.modifiers[0]
result={'camAnimation':action_info(cam),'offsetAnimation':action_info(cam.parent),'shakeInputs':[(s.name,s.identifier,getattr(mod.properties.inputs,s.identifier).value) for s in mod.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT'],'nodes':[(n.bl_idname,n.label) for n in mod.node_group.nodes],'camTransform':{'rotationMode':cam.rotation_mode,'deltaLocation':list(cam.delta_location),'deltaRotation':list(cam.delta_rotation_euler),'deltaScale':list(cam.delta_scale)},'extraConstraints':[(p.identifier,str(getattr(bpy.data.objects['SH020_Movement.Camera.Render'].constraints[0],p.identifier))) for p in bpy.data.objects['SH020_Movement.Camera.Render'].constraints[0].bl_rna.properties if p.identifier!='rna_type']}
