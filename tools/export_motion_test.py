"""Export an explicitly synthetic motion fixture from an isolated source copy.
Original Blender files/actions are never saved or changed. This is QA, not a
replacement animation for the project. Uses real exported rigs and source mesh.
"""
import bpy,sys,argparse,math,json,struct
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);source=Path(a.source).resolve();output=Path(a.output).resolve()
from bl_ext.user_default.custom_paint import guides
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False);guides.unregister();s=bpy.context.scene
for layer in s.paint_filter.layers:layer.get_modifier().show_viewport=False
s.frame_start=1;s.frame_end=49
for name,sign in [('Red.Root',1),('Black.Root',-1)]:
 obj=bpy.data.objects[name];origin=obj.location.copy();rotation=obj.rotation_euler.copy()
 obj.animation_data_clear()
 for frame,amount in [(1,0),(13,1),(25,0),(37,-1),(49,0)]:
  obj.location=origin;obj.location.x+=amount*.23*sign;obj.rotation_euler=rotation;obj.rotation_euler.z+=amount*.24*sign
  obj.keyframe_insert(data_path='location',frame=frame);obj.keyframe_insert(data_path='rotation_euler',frame=frame)
 obj.animation_data.action.name='Motion test'
 # Raise/lower one actual pose bone to exercise skinned, rather than rigid, motion.
 rig=bpy.data.objects[name.replace('Root','Rig')]
 bone=next((b for b in rig.pose.bones if 'forearm' in b.name.lower() or 'lowerarm' in b.name.lower()),None)
 if bone:
  rig.animation_data_clear();bone.rotation_mode='XYZ';base=bone.rotation_euler.copy()
  for frame,amount in [(1,0),(13,1),(25,0),(37,-1),(49,0)]:
   bone.rotation_euler=base;bone.rotation_euler.x+=amount*.45;bone.keyframe_insert(data_path='rotation_euler',frame=frame)
  rig.animation_data.action.name='Motion test'
selected=set()
for layer in s.paint_filter.layers:
 for obj in layer.collection.all_objects:
  if obj.type in {'MESH','ARMATURE','EMPTY'}:
   obj['custom_paint_layer']=list(s.paint_filter.layers).index(layer)+1;selected.add(obj)
   for mod in obj.modifiers:
    if mod.type=='ARMATURE' and mod.object:selected.add(mod.object)
   parent=obj.parent
   while parent:selected.add(parent);parent=parent.parent
selected.add(s.camera)
for obj in s.objects:obj.select_set(obj in selected)
s.frame_set(1);bpy.context.view_layer.objects.active=s.camera
bpy.ops.export_scene.gltf(filepath=str(output),export_format='GLB',use_selection=True,export_cameras=True,export_animations=True,export_animation_mode='SCENE',export_frame_range=True,export_force_sampling=True,export_extras=True,export_yup=True,export_apply=True)
# Blender can emit one scene animation per animated object. These four actions
# are one simultaneous QA performance, not four alternative clips.
blob=output.read_bytes();size=struct.unpack_from('<I',blob,12)[0];document=json.loads(blob[20:20+size]);remainder=blob[20+size:]
merged={'name':'Motion test','channels':[],'samplers':[]}
for animation in document.get('animations',[]):
 offset=len(merged['samplers']);merged['samplers'].extend(animation['samplers'])
 for channel in animation['channels']:merged['channels'].append({**channel,'sampler':channel['sampler']+offset})
document['animations']=[merged];encoded=json.dumps(document,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
output.write_bytes(struct.pack('<III',0x46546c67,2,20+len(encoded)+len(remainder))+struct.pack('<II',len(encoded),0x4e4f534a)+encoded+remainder)
print('CUSTOM_PAINT_MOTION_TEST_READY',output,flush=True)
