"""Independent image-texture transfer check in an isolated EEVEE scene."""
import bpy, sys, numpy as np
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1], load_ui=False, use_scripts=False)
image=bpy.data.images['Tradigital_Oil Paint']
values=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(values);values=values.reshape(-1,4)
index=int(np.flatnonzero((values[:,1]>.3)&(values[:,1]<.6)&(values[:,0]>.2))[0]);raw=values[index,:3]
uv=((index%image.size[0]+.5)/image.size[0],(index//image.size[0]+.5)/image.size[1],0)
scene=bpy.data.scenes.new('Independent brush transfer fixture');bpy.context.window.scene=scene;scene.render.engine='BLENDER_EEVEE';scene.eevee.taa_render_samples=1
mesh=bpy.data.meshes.new('Quad');mesh.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[],[(0,1,2,3)])
quad=bpy.data.objects.new('Fixture',mesh);scene.collection.objects.link(quad)
mat=bpy.data.materials.new('Fixture emission');mat.use_nodes=True;mat.node_tree.nodes.clear();tex=mat.node_tree.nodes.new('ShaderNodeTexImage');tex.image=image;tex.interpolation='Closest';vector=mat.node_tree.nodes.new('ShaderNodeCombineXYZ')
for i in range(3):vector.inputs[i].default_value=uv[i]
mat.node_tree.links.new(vector.outputs[0],tex.inputs['Vector'])
emission=mat.node_tree.nodes.new('ShaderNodeEmission');out=mat.node_tree.nodes.new('ShaderNodeOutputMaterial');mat.node_tree.links.new(tex.outputs['Color'],emission.inputs['Color']);mat.node_tree.links.new(emission.outputs[0],out.inputs['Surface']);mesh.materials.append(mat)
cam=bpy.data.cameras.new('Fixture camera');cam.type='ORTHO';cam.ortho_scale=2;obj=bpy.data.objects.new('Camera',cam);obj.location=(0,0,2);scene.collection.objects.link(obj);scene.camera=obj
scene.render.resolution_x=8;scene.render.resolution_y=8;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_depth='32';scene.render.filepath=str(Path(__file__).resolve().parents[1]/'local/original-demo/brush-gpu.exr')
bpy.ops.render.render(write_still=True);result=bpy.data.images.load(scene.render.filepath,check_existing=False)
gpu=np.array(result.pixels[:4])[:3];linear=np.where(raw<=.04045,raw/12.92,((raw+.055)/1.055)**2.4)
print('BRUSH_TRANSFER', 'uv',uv,'buffer',raw.tolist(),'sRGBDecoded',linear.tolist(),'nativeGPU',gpu.tolist(),flush=True)
