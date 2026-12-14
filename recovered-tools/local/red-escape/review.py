import bpy,json
from pathlib import Path
from bpy_extras.object_utils import world_to_camera_view
base=Path('local/red-escape').resolve()
bpy.ops.wm.open_mainfile(filepath=str(base/'escape-v1.blend'),use_scripts=False)
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
body=next(o for o in s.objects if o.get('sb_source_id')=='red.mesh')
s.render.engine='CYCLES';s.cycles.samples=12
s.render.resolution_x=960;s.render.resolution_y=540;s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG';s.render.use_sequencer=False
report=[]
for f in [1,9,18,48,60,1000]:
 s.frame_set(f);dg=bpy.context.evaluated_depsgraph_get();obj=body.evaluated_get(dg);mesh=obj.to_mesh()
 pts=[obj.matrix_world@v.co for v in mesh.vertices];uv=[world_to_camera_view(s,s.camera,p) for p in pts];obj.to_mesh_clear()
 report.append({'frame':f,'minZ':min(p.z for p in pts),'bounds':[min(p.x for p in uv),max(p.x for p in uv),min(p.y for p in uv),max(p.y for p in uv)]})
 s.render.filepath=str(base/f'frame-{f:04}.png');bpy.ops.render.render(write_still=True)
(base/'review.json').write_text(json.dumps(report,indent=2))
print('REVIEW',json.dumps(report),flush=True)
