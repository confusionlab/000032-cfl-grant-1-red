"""Render ground truth from the untouched demo in an isolated Blender process.
References are comparison-only and never consumed by the browser paint engine.
"""
import bpy, sys, argparse, json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--out',required=True);p.add_argument('--scene',choices=['dance','hug'],required=True);p.add_argument('--frame',type=int,required=True);p.add_argument('--percent',type=int,default=100);p.add_argument('--sphere',action='store_true');p.add_argument('--visibility',action='store_true');p.add_argument('--pigment',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),load_ui=False,use_scripts=False)
# The demo moved since it was authored. Relink the identical original HDRI,
# locally, in memory only; missing-file magenta is not an artistic reference.
for image in bpy.data.images:
 if 'anniversary_lounge' in image.name:
  image.filepath=str(Path(__file__).resolve().parents[1]/'public/animation/original/anniversary_lounge_2k.hdr');image.reload()
s=bpy.data.scenes[a.scene];bpy.context.window.scene=s;s.frame_set(a.frame)
if a.sphere and s.objects.get('Sphere'):s.objects['Sphere'].hide_render=False
if a.visibility:
 changed=0
 for group in bpy.data.node_groups:
  node=group.nodes.get('Mix Shader.016') if group.bl_idname=='ShaderNodeTree' else None
  if node is None:continue
  for link in list(node.inputs[0].links):group.links.remove(link)
  node.inputs[0].default_value=1;changed+=1
  # Keep the actual brush-alpha contrast. The built-in Preview branch fixes
  # this to zero, which would compare different masks rather than overlap.
  source=group.nodes['Group.003'].inputs[1]
  target=group.nodes['Group.005'].inputs[1]
  for link in list(target.links):group.links.remove(link)
  if source.is_linked:group.links.new(source.links[0].from_socket,target)
  else:target.default_value=source.default_value
 if not changed:raise RuntimeError('Original random-color shader branch not found')
 s.compositing_node_group=None;s.render.use_compositing=False
if a.pigment:
 for group in bpy.data.node_groups:
  if group.bl_idname!='ShaderNodeTree' or not group.nodes.get('Mix Shader.016'):continue
  for node in group.nodes:
   if node.type=='BSDF_REFRACTION':
    socket=node.inputs['Color']
    for link in list(socket.links):group.links.remove(link)
    socket.default_value=(1,1,1,1)
   if node.type=='EMISSION':node.inputs['Strength'].default_value=0
 s.compositing_node_group=None;s.render.use_compositing=False
s.render.resolution_percentage=a.percent;s.render.use_border=False;s.render.use_crop_to_border=False
s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGBA';s.render.filepath=str(out/f'{a.scene}-{a.frame:04d}{"-sphere" if a.sphere else ""}{"-visibility" if a.visibility else "-pigment" if a.pigment else ""}.png')
bpy.ops.render.render(write_still=True)
print('ORIGINAL_REFERENCE_RENDERED',s.render.filepath,flush=True)
