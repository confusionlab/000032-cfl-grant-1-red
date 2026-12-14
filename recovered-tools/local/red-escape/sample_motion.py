import bpy,json
from pathlib import Path
bpy.ops.import_scene.fbx(filepath='/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Blender/Human/Run Forward.fbx',use_anim=True)
rig=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
print('FPS',bpy.context.scene.render.fps)
for f in [1,6,12,18,24,30,36]:
 bpy.context.scene.frame_set(f);bpy.context.view_layer.update()
 print('FRAME',f,'hips',list(rig.matrix_world @ rig.pose.bones['mixamorig:Hips'].head),'feet',[list(rig.matrix_world @ rig.pose.bones['mixamorig:'+side+'Foot'].head) for side in ['Left','Right']])
