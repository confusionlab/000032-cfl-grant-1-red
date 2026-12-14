import bpy,json
from mathutils import Matrix
bpy.ops.wm.open_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/single-camera/live-before.blend',use_scripts=False)
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
for name in ['SH020_Movement.Camera','SH020_Movement.Camera.Render','SH020.Red.CameraOffset','SH020.Red.CameraShake']:
 o=bpy.data.objects[name];print('OBJECT',name,'parent',o.parent.name if o.parent else None,'basis',list(o.matrix_basis),'action',o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'constraints',[(c.name,c.type) for c in o.constraints])
 if o.animation_data and o.animation_data.action:
  print('KEYS',[(f.data_path,f.array_index,[(tuple(k.co),k.interpolation) for k in f.keyframe_points]) for l in o.animation_data.action.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves])
r=bpy.data.objects['SH020_Movement.Camera.Render'];error=0.
for f in range(s.frame_start,s.frame_end+1):
 s.frame_set(f);error=max(error,max(abs(r.matrix_basis[i][j]-(1 if i==j else 0)) for i in range(4) for j in range(4)))
print('RENDER_LOCAL_IDENTITY_ERROR',error)
print('CAMERAS',[(s.name,[o.name for o in s.objects if o.type=='CAMERA']) for s in bpy.data.scenes])
