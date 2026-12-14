"""Parent SH020's camera to Red while retaining its world-space framing.

CameraFollow inherits Red's object transform and follows the hips in XY only.
CameraOffset is the unkeyed, editable camera control. The camera retains only
the old shot's local residual motion. Work on copies with the CLI.
"""
import argparse,json,sys
from pathlib import Path
import bpy
from mathutils import Matrix
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage_red_escape import curve,new_action

def parent_camera():
 scene=bpy.data.scenes['SH020_Movement'];camera=scene.camera
 rig=next(o for o in scene.objects if o.get('sb_source_id')=='red.armature')
 assert camera.parent is None,'Camera is already parented; inspect before changing its hierarchy'
 assert not camera.constraints,'Preserve and inspect existing camera constraints first'
 previous=bpy.context.window.scene;original_frame=scene.frame_current
 bpy.context.window.scene=scene
 frames=list(range(scene.frame_start,scene.frame_end+1))
 world=[]
 for f in frames:
  scene.frame_set(f);world.append(camera.matrix_world.copy())
 old_action=camera.animation_data.action
 if old_action:old_action.use_fake_user=True
 collection=next(iter(camera.users_collection))
 follow=bpy.data.objects.new('SH020.Red.CameraFollow',None);collection.objects.link(follow)
 follow.empty_display_type='PLAIN_AXES';follow.empty_display_size=.35
 follow.parent=rig;follow.matrix_parent_inverse=Matrix.Identity(4);follow.matrix_basis=Matrix.Identity(4)
 track=follow.constraints.new('COPY_LOCATION');track.name='Follow Red hips on ground'
 track.target=rig;track.subtarget='mixamorig:Hips';track.use_x=True;track.use_y=True;track.use_z=False
 track.target_space='WORLD';track.owner_space='WORLD'
 offset=bpy.data.objects.new('SH020.Red.CameraOffset',None);collection.objects.link(offset)
 offset.empty_display_type='CUBE';offset.empty_display_size=.22
 offset.parent=follow;offset.matrix_parent_inverse=Matrix.Identity(4);offset.rotation_mode='XYZ'
 scene.frame_set(frames[0]);bpy.context.view_layer.update()
 offset.matrix_basis=follow.matrix_world.inverted()@world[0]
 camera.parent=offset;camera.matrix_parent_inverse=Matrix.Identity(4)
 action=new_action(camera,'SH020 · Camera · Local motion')
 camera.rotation_mode='QUATERNION'
 locations=[];rotations=[];scales=[];last_q=None
 for f,matrix in zip(frames,world):
  scene.frame_set(f);bpy.context.view_layer.update()
  local=offset.matrix_world.inverted()@matrix
  loc,q,scale=local.decompose()
  if last_q and last_q.dot(q)<0:q.negate()
  last_q=q.copy();locations.append(list(loc));rotations.append(list(q));scales.append(list(scale))
 for path,values,size in [('location',locations,3),('rotation_quaternion',rotations,4),('scale',scales,3)]:
  for component in range(size):curve(action,camera,path,[v[component] for v in values],frames[0],component)
 camera.animation_data.action_slot=action.slots[0]
 follow['purpose']='Follows only Red: ground-plane hips travel plus Red object transform. No camera keys.'
 offset['purpose']='Animate this control for camera pans, tilt, dolly and framing on top of the Red follow.'
 camera['sb_camera_parent_revision']='red-camera-parent/1'
 note=bpy.data.texts.get('SH020 · Camera controls') or bpy.data.texts.new('SH020 · Camera controls')
 note.clear();note.write('Hierarchy: Red.Rig > SH020.Red.CameraFollow > SH020.Red.CameraOffset > Camera\n'
  'CameraFollow follows Red hips X/Y and inherits Red object transforms. It does not inherit the running hip bounce or twist.\n'
  'Animate CameraOffset for camera position/rotation on top. Its starting transform preserves the current framing.\n'
  'The camera Local motion Action contains the small residual handheld motion. The former world-space Action is retained.\n')
 max_error=0.
 for f,matrix in zip(frames,world):
  scene.frame_set(f);bpy.context.view_layer.update()
  max_error=max(max_error,max(abs(camera.matrix_world[r][c]-matrix[r][c]) for r in range(4) for c in range(4)))
 assert max_error<.0001,('Framing changed',max_error)
 # Verify that the hierarchy reacts to an edit to Red, not just the old keys.
 scene.frame_set(frames[len(frames)//2]);bpy.context.view_layer.update()
 original=rig.location.copy();start=camera.matrix_world.translation.copy()
 rig.location.x+=2;bpy.context.view_layer.update()
 follow_delta=camera.matrix_world.translation-start
 rig.location=original;bpy.context.view_layer.update()
 assert abs(follow_delta.x-2)<1e-4 and abs(follow_delta.y)<1e-4,'Camera does not follow Red edits'
 start=camera.matrix_world.copy();offset.location.x+=.5;bpy.context.view_layer.update()
 assert (camera.matrix_world.translation-start.translation).length>.49,'Camera offset is not editable'
 offset.location.x-=.5
 scene.frame_set(original_frame);bpy.context.window.scene=previous;bpy.context.view_layer.update()
 return {'camera':camera.name,'red':rig.name,'follow':follow.name,'offset':offset.name,'oldAction':old_action.name if old_action else None,'localAction':action.name,'framesVerified':len(frames),'maximumWorldMatrixError':max_error,'redEditFollowsCamera':True,'offsetIsIndependent':True}

def main():
 p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
 output=Path(a.output).resolve();assert not output.exists()
 bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),use_scripts=False)
 report=parent_camera();bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)
 output.with_suffix('.json').write_text(json.dumps(report,indent=2));print('CAMERA_PARENT_VERIFIED',json.dumps(report),flush=True)
if __name__=='__main__':main()
