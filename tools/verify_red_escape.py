"""Read-only isolated checks for the Red escape staging."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
from bpy_extras.object_utils import world_to_camera_view

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def matrix(m):return [round(float(v),5) for row in m for v in row]
def state(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),use_scripts=False)
 actions={a.name:digest([(f.data_path,f.array_index,[(list(k.co),k.interpolation) for k in f.keyframe_points]) for l in a.layers for s in l.strips for bag in s.channelbags for f in bag.fcurves]) for a in bpy.data.actions}
 meshes={m.name:digest(([list(v.co) for v in m.vertices],[[ (g.group,g.weight) for g in v.groups] for v in m.vertices])) for m in bpy.data.meshes}
 bones={a.name:digest([(b.name,b.parent.name if b.parent else None,matrix(b.matrix_local)) for b in a.bones]) for a in bpy.data.armatures}
 edit=[(s.name,s.type,s.frame_start,s.frame_final_start,s.frame_final_end,s.scene.name if s.type=='SCENE' else None) for s in bpy.data.scenes['00_EDIT'].sequence_editor.strips]
 poses={}
 for scene in bpy.data.scenes:
  if not scene.get('sb_shot'):continue
  bpy.context.window.scene=scene
  for f in [1,18,48,120,700,1000]:
   scene.frame_set(f);bpy.context.view_layer.update()
   for o in scene.objects:
    if scene.name=='SH020_Movement' and (o.get('sb_source_id') in {'red.armature','red.mesh','ground.mesh'} or o==scene.camera):continue
    poses[f'{scene.name}:{f}:{o.name}']=digest((matrix(o.matrix_world),[(b.name,matrix(b.matrix)) for b in o.pose.bones] if o.type=='ARMATURE' else None,o.animation_data.action.name if o.animation_data and o.animation_data.action else None))
 return {'actions':actions,'meshes':meshes,'bones':bones,'edit':edit,'poses':poses}

def main():
 p=argparse.ArgumentParser();p.add_argument('--before',required=True);p.add_argument('--after',required=True);p.add_argument('--report',required=True);args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
 hashes={x:hashlib.sha256(Path(x).read_bytes()).hexdigest() for x in [args.before,args.after]}
 before=state(args.before);after=state(args.after)
 for key in ['meshes','bones','edit','poses']:assert before[key]==after[key],key+' changed outside the allowed shot staging'
 for name,h in before['actions'].items():assert after['actions'][name]==h,'Original action changed: '+name
 scene=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=scene
 rig=next(o for o in scene.objects if o.get('sb_source_id')=='red.armature');body=next(o for o in scene.objects if o.get('sb_source_id')=='red.mesh')
 assert len(rig.data.bones)==65 and not any(b.constraints for b in rig.pose.bones)
 ground=next(o for o in scene.objects if o.get('sb_source_id')=='ground.mesh');assert ground.get('sb_local_transform')
 minz=1e9;uv_bounds=[1.,0.,1.,0.];hips=[];cropped=[]
 for f in range(scene.frame_start,scene.frame_end+1):
  scene.frame_set(f);dg=bpy.context.evaluated_depsgraph_get();obj=body.evaluated_get(dg);mesh=obj.to_mesh()
  points=[obj.matrix_world@v.co for v in mesh.vertices];obj.to_mesh_clear()
  minz=min(minz,min(p.z for p in points))
  # Sample the full mesh silhouette at intervals across the whole shot.
  if (f-1)%12==0 or f==scene.frame_end:
   uv=[world_to_camera_view(scene,scene.camera,p) for p in points]
   bounds=[min(p.x for p in uv),max(p.x for p in uv),min(p.y for p in uv),max(p.y for p in uv)]
   if bounds[0]<.02 or bounds[1]>.98 or bounds[2]<.02 or bounds[3]>.98:cropped.append((f,bounds))
   uv_bounds=[min(uv_bounds[0],min(p.x for p in uv)),max(uv_bounds[1],max(p.x for p in uv)),min(uv_bounds[2],min(p.y for p in uv)),max(uv_bounds[3],max(p.y for p in uv))]
  hips.append(tuple(rig.matrix_world@rig.pose.bones['mixamorig:Hips'].head))
 print('ESCAPE_METRICS',json.dumps({'minZ':minz,'bounds':uv_bounds,'cropped':cropped}),flush=True)
 assert minz>-.001,'Boot penetrates the ground'
 assert uv_bounds[0]>.02 and uv_bounds[1]<.98 and uv_bounds[2]>.02 and uv_bounds[3]<.98,'Camera crops Red'
 assert abs(hips[-1][1]-hips[0][1])>190,'Run is not translating'
 for path,h in hashes.items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
 report={'originalActionsPreserved':len(before['actions']),'geometryWeightsAndSkeletonPreserved':True,'otherShotObjectsAndPosesPreserved':True,'masterEditPreserved':True,'sampledFrames':len(hips),'minimumSoleZ':minz,'cameraBounds':uv_bounds,'travelMeters':abs(hips[-1][1]-hips[0][1]),'standardMixamoBones':65}
 Path(args.report).write_text(json.dumps(report,indent=2));print('ESCAPE_VERIFIED',json.dumps(report),flush=True)
if __name__=='__main__':main()
