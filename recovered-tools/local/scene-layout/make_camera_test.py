from pathlib import Path
import json
p=Path(__file__).resolve().parent;b=json.loads((p/'backup.json').read_text())['structuredContent']['result']
code=(p/'camera_crowd.py').read_text()+'''
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
source=next(o for o in s.objects if o.get('sb_source_id')=='crowd.scatter')
obj,mod=camera_crowd(s,source);crowd_inputs(mod)['Points Only'].value=True
samples=[]
for f in [1,100,250,500,750,1000]:
 s.frame_set(f);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();e=obj.evaluated_get(dg);mesh=e.to_mesh()
 samples.append({'frame':f,'count':len(mesh.vertices),'zRange':[min((v.co.z for v in mesh.vertices),default=0),max((v.co.z for v in mesh.vertices),default=0)],'attributes':[(a.name,a.data_type) for a in mesh.attributes]});e.to_mesh_clear()
assert min(x['count'] for x in samples)>30,samples
result={'samples':samples,'drivers':[(d.data_path,d.driver.is_valid) for d in obj.animation_data.drivers],'group':mod.node_group.name}
crowd_inputs(mod)['Points Only'].value=False
bpy.ops.wm.save_as_mainfile(filepath='/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-layout/camera-prototype.blend',compress=True,check_existing=False)
'''
(p/'camera-test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':b['liveBackup'],'code':code}}))
