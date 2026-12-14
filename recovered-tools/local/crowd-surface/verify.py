import bpy,sys,time,json,statistics,hashlib
from pathlib import Path
from mathutils import Matrix,Euler
sys.path.insert(0,str(Path('tools').resolve()))
import export_simple_bridge as bridge
import simple_blender_tools as helpers
base=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender/Simple Blender.blend')
new=Path('local/crowd-surface/Surface Crowd.blend').resolve()
def snapshot():
 return {'objects':{o.name:{'matrix':[list(r) for r in o.matrix_basis],'data':o.data.name if o.data else None,'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None} for o in bpy.data.objects if o.get('sb_source_id',o.get('sb_id'))!='crowd.state'}, 'meshes':{m.name:hashlib.sha256(b''.join(__import__('struct').pack('fff',*v.co) for v in m.vertices)).hexdigest() for m in bpy.data.meshes if not m.name.startswith('Crowd.AgentState')},'strips':[(s.name,s.frame_final_start,s.frame_final_end) for s in bpy.data.scenes['00_EDIT'].sequence_editor.strips]}
def bench(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),use_scripts=False)
 bpy.context.window.scene=bpy.data.scenes['SH020_Movement']
 scatter=next(o for o in bpy.context.scene.objects if o.get('sb_source_id')=='crowd.scatter');mod=scatter.modifiers['Crowd Controls'];seed=bridge.inputs(mod)['Seed'];initial=seed.value
 times=[]
 for n in range(15):
  t=time.perf_counter();seed.value=initial+n;scatter.update_tag();bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();obj=scatter.evaluated_get(dg);mesh=obj.to_mesh();verts=len(mesh.vertices);obj.to_mesh_clear();instances=[i for i in dg.object_instances if i.is_instance and i.parent and i.parent.original==scatter];times.append((time.perf_counter()-t)*1000)
 seed.value=initial;scatter.update_tag();bpy.context.view_layer.update()
 return {'medianUpdateMs':statistics.median(times[2:]),'vertices':verts,'instances':len(instances)},snapshot()
before,old=bench(base);after,newshot=bench(new)
Path('local/crowd-surface/snapshots.json').write_text(json.dumps([old,newshot],indent=2))
assert old==newshot,'Artist objects, transforms, meshes, actions or strips changed'
assert after['vertices']==0 and after['instances']>0
assert not any(n.bl_idname=='GeometryNodeRealizeInstances' for o in bpy.data.objects if o.get('sb_source_id',o.get('sb_id'))=='crowd.scatter' for m in o.modifiers if m.type=='NODES' for n in m.node_group.nodes)
counts={}
for scene in [s for s in bpy.data.scenes if s.get('sb_shot')]:
 bpy.context.window.scene=scene;scene.frame_set(1);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
 scatter=next(o for o in scene.objects if o.get('sb_source_id')=='crowd.scatter')
 native=[i.matrix_world.copy() for i in dg.object_instances if i.is_instance and i.parent and i.parent.original==scatter and i.object.type=='MESH']
 crowd=bridge.prepare_crowd(scene,scatter);bridge.sample_crowd(crowd,1,bpy.context.evaluated_depsgraph_get());agents=crowd['frames'][0]['agents'];counts[scene.name]=len(agents)
 proto=crowd['prototype'];body=next(o for o in proto.all_objects if o.type=='MESH');offset=Matrix.Translation(-proto.instance_offset)@body.matrix_world
 for agent in agents:
  from mathutils import Quaternion,Vector
  root=bridge.CONVERT.inverted()@Matrix.LocRotScale(Vector(agent['position']),Quaternion((agent['rotation'][3],*agent['rotation'][:3])),Vector(agent['scale']))@bridge.CONVERT
  matrix=root@offset
  assert any(max(abs(matrix[r][c]-m[r][c]) for r in range(4) for c in range(4))<1e-4 for m in native),'Export placement differs from native instance'
 assert len(native)==len(agents),(len(native),len(agents))
 bpy.data.objects.remove(crowd['probe'],do_unlink=True)
 scatter.modifiers['Crowd Controls'].show_viewport=True;scatter.modifiers['Crowd Controls'].show_render=True
# Shared prototype and shot controls survive refresh.
settings={o.name:{k:str(v.value) for k,v in bridge.inputs(o.modifiers['Crowd Controls']).items()} for o in bpy.data.objects if o.get('sb_source_id')=='crowd.scatter'}
helpers.sync_instances()
assert settings=={o.name:{k:str(v.value) for k,v in bridge.inputs(o.modifiers['Crowd Controls']).items()} for o in bpy.data.objects if o.get('sb_source_id')=='crowd.scatter'}
r={'before':before,'after':after,'counts':counts,'artistEditsPreserved':True,'exportTransformsMatchNativeInstances':True,'refreshPreservesOverrides':True}
Path('local/crowd-surface/verification.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
