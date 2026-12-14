"""Retarget the project's existing Mixamo run to Red in SH020 only.

The captured clip is adapted into a faster, anxious escape performance. Source
FBX and input blends are never saved. CLI requires a new output path.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

REVISION = 'red-escape/1'


def smooth(a,b,x):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)


def new_action(obj,name):
    obj.animation_data_create()
    if obj.animation_data.action:
        obj.animation_data.action.use_fake_user=True
    action=bpy.data.actions.new(name)
    obj.animation_data.action=action
    return action


def curve(action,obj,path,values,first,index):
    f=action.fcurve_ensure_for_datablock(obj,path,index=index)
    count=len(values)
    xy=np.empty(count*2,dtype=np.float32)
    xy[0::2]=np.arange(first,first+count);xy[1::2]=values
    f.keyframe_points.add(count)
    f.keyframe_points.foreach_set('co',xy)
    for key in f.keyframe_points:key.interpolation='LINEAR'
    f.update()


def stage(motion_path):
    motion_path=Path(motion_path).resolve()
    scene=bpy.data.scenes['SH020_Movement']
    rig=next(o for o in scene.objects if o.get('sb_source_id')=='red.armature')
    body=next(o for o in scene.objects if o.get('sb_source_id')=='red.mesh')
    if rig.data.get('sb_rig_revision')!='simple-character-legs/1':
        raise ValueError('Apply and verify the shared leg-rig repair before staging this run')
    if rig.get('sb_escape_revision')==REVISION:
        raise ValueError('Escape run already exists; edit its independent shot action')
    previous_scene=bpy.context.window.scene
    first,last=scene.frame_start,scene.frame_end
    frames=list(range(first,last+1));count=len(frames)
    fps=scene.render.fps/scene.render.fps_base
    speed=1.22
    temporary=bpy.data.scenes.new('_Escape.SourceCapture')
    temporary.render.fps=30
    bpy.context.window.scene=temporary
    before_objects=set(bpy.data.objects);before_actions=set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=str(motion_path),use_anim=True,automatic_bone_orientation=False)
    imported=set(bpy.data.objects)-before_objects
    source=next(o for o in imported if o.type=='ARMATURE')
    source_action=source.animation_data.action
    source_first,source_last=source_action.frame_range
    period=source_last-source_first
    source_fps=temporary.render.fps/temporary.render.fps_base
    names=[b.name for b in rig.data.bones]
    if set(names)!={b.name for b in source.data.bones}:
        raise ValueError('Source and target must use the matching standard Mixamo bone names')
    parents={b.name:b.parent.name if b.parent else None for b in rig.data.bones}
    source_rotation=source.matrix_world.to_quaternion()
    source_rest={name:source_rotation @ source.data.bones[name].matrix_local.to_quaternion() for name in names}
    target_rest={name:rig.data.bones[name].matrix_local.to_quaternion() for name in names}
    rest_local={name:(target_rest[parents[name]].inverted() @ target_rest[name]) if parents[name] else target_rest[name] for name in names}
    root_name='mixamorig:Hips'
    source_rest_hip=source.matrix_world @ source.data.bones[root_name].head_local
    target_hip=rig.data.bones[root_name].head_local.copy()
    ratio=target_hip.z/source_rest_hip.z
    def sample(frame):
        integer=math.floor(frame);temporary.frame_set(integer,subframe=frame-integer)
        bpy.context.view_layer.update()
        rotations=[source_rotation @ source.pose.bones[name].matrix.to_quaternion() for name in names]
        root=source.matrix_world @ source.pose.bones[root_name].head
        low=min((source.matrix_world @ source.pose.bones['mixamorig:'+side+'ToeBase'].head).z for side in ['Left','Right'])
        return rotations,root,low
    _,start,_=sample(source_first);_,end,_=sample(source_last)
    stride=end-start
    samples=[]
    for index,frame in enumerate(frames):
        t=(frame-first)/fps
        progress=t*source_fps*speed
        cycle=math.floor(progress/period)
        rotations,root,low=sample(source_first+progress%period)
        # Root translation is unwrapped across the capture's repeating strides.
        root_xy=(root-start+stride*cycle)*ratio
        root_xy.x += .30*math.sin(1.1*t)+.12*math.sin(2.3*t)
        yaw=math.atan2(.33*math.cos(1.1*t)+.276*math.cos(2.3*t),max(.1,-stride.y*ratio*source_fps*speed/period))
        samples.append((t,rotations,root_xy,root.z*ratio,low*ratio,yaw))
        if index%240==0:print('ESCAPE_CAPTURE_SAMPLE',frame,flush=True)
    contact=float(np.percentile([s[4] for s in samples],12))
    bpy.context.window.scene=scene
    scene.frame_set(first)
    bpy.context.view_layer.update()
    old_action=rig.animation_data.action
    action=new_action(rig,'SH020 · Red · Frantic escape (Mixamo run)')
    # Temporarily leave the new action empty while evaluating ground clearance.
    for bone in rig.pose.bones:
        bone.rotation_mode='QUATERNION';bone.matrix_basis.identity()
    rotations_out=np.empty((count,len(names),4),dtype=np.float32)
    roots=np.empty((count,3),dtype=np.float32)
    cameras=np.empty((count,3),dtype=np.float32)
    camera_rotations=np.empty((count,4),dtype=np.float32)
    foot_indices=[v.index for v in body.data.vertices if v.co.z<.15]
    source_object_translation=rig.matrix_world.translation.copy()
    previous_quaternions={}
    previous_camera=None
    floor_errors=[]
    for index,(t,source_pose,root_xy,height,low,yaw) in enumerate(samples):
        facing=Quaternion((0,0,1),yaw)
        desired={name:facing @ source_pose[i] @ source_rest[name].inverted() @ target_rest[name] for i,name in enumerate(names)}
        # The underlying limb timing is captured motion. These restrained pose
        # offsets add forward urgency and periodic over-the-shoulder checks.
        phase=t%3.6
        look=smooth(1.5,1.85,phase)*(1-smooth(2.25,2.65,phase))
        for i,name in enumerate(names):
            parent=parents[name]
            local=desired[parent].inverted() @ desired[name] if parent else desired[name]
            q=rest_local[name].inverted() @ local
            short=name.removeprefix('mixamorig:')
            if short in {'Spine','Spine1','Spine2'}:
                q=q @ Quaternion((1,0,0),math.radians(3.5))
            if short in {'Spine2','Neck','Head'}:
                q=q @ Quaternion((0,1,0),math.radians({'Spine2':12,'Neck':22,'Head':48}[short])*look)
            if short in {'LeftShoulder','RightShoulder'}:
                q=q @ Quaternion((0,0,1),math.radians(5 if short.startswith('Left') else -5))
            if name in previous_quaternions and previous_quaternions[name].dot(q)<0:q.negate()
            previous_quaternions[name]=q.copy()
            rig.pose.bones[name].rotation_quaternion=q
            rotations_out[index,i]=list(q)
        displacement=Vector((root_xy.x,root_xy.y,height-target_hip.z))
        rig.pose.bones[root_name].location=target_rest[root_name].inverted() @ displacement
        bpy.context.view_layer.update()
        dg=bpy.context.evaluated_depsgraph_get()
        evaluated=body.evaluated_get(dg)
        mesh=evaluated.to_mesh()
        try:
            minimum=min((evaluated.matrix_world @ mesh.vertices[i].co).z for i in foot_indices)
        finally:evaluated.to_mesh_clear()
        # Preserve the source run's flight phase; land the actual boots on the
        # floor when the captured toes are planted.
        clearance=max(0.,low-contact)
        correction=clearance-minimum
        displacement.z+=correction
        roots[index]=list(target_rest[root_name].inverted() @ displacement)
        floor_errors.append(correction)
        root_world=source_object_translation+Vector((root_xy.x,root_xy.y,0))
        eye=root_world+Vector((3.5+.018*math.sin(t*12),-5,2+.012*math.sin(t*15)))
        aim=root_world+Vector((0,-.25,.98))
        camera_q=(aim-eye).to_track_quat('-Z','Y')
        if previous_camera and previous_camera.dot(camera_q)<0:camera_q.negate()
        previous_camera=camera_q.copy()
        cameras[index]=list(eye);camera_rotations[index]=list(camera_q)
        if index%240==0:print('ESCAPE_RETARGET_FRAME',frames[index],flush=True)
    for i,name in enumerate(names):
        path='pose.bones['+json.dumps(name)+'].rotation_quaternion'
        for component in range(4):curve(action,rig,path,rotations_out[:,i,component],first,component)
    path='pose.bones['+json.dumps(root_name)+'].location'
    for component in range(3):curve(action,rig,path,roots[:,component],first,component)
    rig.animation_data.action_slot=action.slots[0]
    action['sb_motion_source']=str(motion_path)
    action['sb_motion_source_sha256']=hashlib.sha256(motion_path.read_bytes()).hexdigest()
    action['sb_motion_adaptation']='1.22x captured run, forward lean, shoulder tension, periodic look back; unwrapped travel and ground-fitted boots'
    rig['sb_escape_revision']=REVISION
    camera=scene.camera
    if camera.parent:
        raise ValueError('Escape camera requires an unparented shot camera')
    camera_action=new_action(camera,'SH020 · Escape tracking camera')
    camera.rotation_mode='QUATERNION'
    for component in range(3):curve(camera_action,camera,'location',cameras[:,component],first,component)
    for component in range(4):curve(camera_action,camera,'rotation_quaternion',camera_rotations[:,component],first,component)
    camera.animation_data.action_slot=camera_action.slots[0]
    camera.data.lens=42
    ground=next(o for o in scene.objects if o.get('sb_source_id')=='ground.mesh')
    distance=abs(samples[-1][2].y)
    depth=max(v.co.y for v in ground.data.vertices)-min(v.co.y for v in ground.data.vertices)
    ground.scale.y=max(ground.scale.y,(distance+60)/depth)
    ground.location.y=-distance/2
    ground['sb_local_transform']=True
    note=bpy.data.texts.get('SH020 · Red Escape') or bpy.data.texts.new('SH020 · Red Escape')
    note.clear();note.write('Red runs away in SH020_Movement.\n'
        'Source: project-owned Run Forward.fbx (Mixamo animation), original file unchanged.\n'
        'Adaptation: 1.22x speed, forward drive, tense shoulders and anxious looks back.\n'
        'Only SH020 Red, its camera, and the shot-local ground placement/scale change.\n'
        'The previous Red Action is retained with a fake user. Master strips and music are unchanged.\n')
    for obj in imported:bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.scenes.remove(temporary)
    for imported_action in set(bpy.data.actions)-before_actions:
        if imported_action not in {action,camera_action} and imported_action.users==0:
            bpy.data.actions.remove(imported_action)
    bpy.context.window.scene=previous_scene
    scene.frame_set(first)
    bpy.context.view_layer.update()
    report={'revision':REVISION,'scene':scene.name,'redRig':rig.name,'action':action.name,'previousAction':old_action.name,'frameRange':frames[::max(1,count-1)],'fps':fps,'source':str(motion_path),'sourceSha256':action['sb_motion_source_sha256'],'sourceFps':source_fps,'speedMultiplier':speed,'travelMeters':distance,'camera':camera.name,'cameraLens':camera.data.lens,'floorCorrectionRange':[min(floor_errors),max(floor_errors)]}
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--motion',required=True);p.add_argument('--output',required=True)
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    source,output=Path(args.source).resolve(),Path(args.output).resolve()
    if output.exists() or source==output:raise ValueError('A new output path is required')
    checksum=hashlib.sha256(source.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(source),use_scripts=False)
    report=stage(args.motion)
    bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==checksum
    output.with_suffix('.escape.json').write_text(json.dumps(report,indent=2))
    print('RED_ESCAPE_STAGED',json.dumps(report),flush=True)


if __name__=='__main__':main()
