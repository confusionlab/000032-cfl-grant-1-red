"""Convert the exact browser selection to native FBX in an empty Blender copy."""
import bpy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mocap_native_request import request


def export(job):
    root = Path(job['output']).resolve()
    if root.name == 'Simple Blender' or job['schema'] != 'dance-library-selection-1':
        raise ValueError('Invalid selection output directory')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = job['fps']
    scene.render.fps_base = 1
    bpy.ops.import_scene.gltf(filepath=str(root / 'selection.glb'))
    rigs = [o for o in scene.objects if o.type == 'ARMATURE']
    if len(rigs) != 1:
        raise ValueError('Expected one Red rig')
    rig = rigs[0]
    if not rig.animation_data or not rig.animation_data.action:
        raise ValueError('The selected motion has no animation')
    # GLB preserves the Mixamo names; refuse an unrecognized skeleton instead
    # of silently opening a native project that cannot match the artist rig.
    if 'mixamorig:Hips' not in rig.data.bones:
        raise ValueError('Red Mixamo bone names were not preserved')
    first,last = rig.animation_data.action.frame_range
    scene.frame_start,scene.frame_end = int(round(first)), int(round(last))
    if scene.frame_end-scene.frame_start+1 != job['frames']:
        raise ValueError(f'GLB timing differs: {scene.frame_start}-{scene.frame_end}, expected {job["frames"]} frames')
    # glTF does not encode Blender bone roll. Rebuild the animation on the
    # original Red rig, retaining its actual Mixamo rest axes for Quick Rig.
    # The imported GLB is only a numerical pose source in this disposable file.
    poses=[]
    for frame in range(scene.frame_start,scene.frame_end+1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        poses.append({bone.name:rig.matrix_world @ bone.matrix for bone in rig.pose.bones})
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    model=root.parents[1]/'model/red-model.blend'
    with bpy.data.libraries.load(str(model),link=False) as (available,loaded):
        loaded.objects=[n for n in available.objects if n in {'Red.Rig','Red.Body'}]
    for obj in loaded.objects:
        scene.collection.objects.link(obj)
        obj.hide_viewport=False;obj.hide_render=False;obj.hide_set(False)
    rig=next(o for o in loaded.objects if o.type=='ARMATURE')
    rig.animation_data_clear()
    rig.data.pose_position='POSE'
    ordered=sorted(rig.pose.bones,key=lambda b:len(b.parent_recursive))
    previous={}
    for i,world in enumerate(poses):
        frame=scene.frame_start+i
        scene.frame_set(frame)
        desired={name:rig.matrix_world.inverted_safe() @ matrix for name,matrix in world.items()}
        for bone in ordered:
            options={'matrix':desired[bone.name],'matrix_local':bone.bone.matrix_local,'invert':True}
            if bone.parent:
                options.update(parent_matrix=desired[bone.parent.name],parent_matrix_local=bone.parent.bone.matrix_local)
            location,rotation,scale=bone.bone.convert_local_to_pose(**options).decompose()
            if bone.name in previous and rotation.dot(previous[bone.name])<0:
                rotation.negate()
            previous[bone.name]=rotation.copy()
            bone.rotation_mode='QUATERNION'
            bone.location=location;bone.rotation_quaternion=rotation;bone.scale=scale
            for prop in ('location','rotation_quaternion','scale'):
                bone.keyframe_insert(prop,frame=frame,group=bone.name)
    scene.frame_set(scene.frame_start)
    for obj in scene.objects:
        obj.select_set(obj.type in {'ARMATURE','MESH'})
    bpy.context.view_layer.objects.active = rig
    options = dict(use_selection=True, object_types={'ARMATURE','MESH'}, add_leaf_bones=False,
        bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0,
        bake_anim_step=1, bake_anim_force_startend_keying=True, axis_forward='-Z', axis_up='Y',
        primary_bone_axis='Y',secondary_bone_axis='X',path_mode='COPY',embed_textures=False)
    bpy.ops.export_scene.fbx(filepath=str(root / 'selection.fbx'),bake_anim=True,**options)
    rig.data.pose_position='REST'
    bpy.ops.export_scene.fbx(filepath=str(root / 'rest.fbx'),bake_anim=False,**options)
    result = {'status':'completed','frames':job['frames'],'fps':job['fps'],'start':job['start'],'end':job['end']}
    if job.get('copyToCascadeur'):
        executable = Path(job['cascadeur']).resolve()
        scripts = executable.parent / 'resources/scripts/python/scripts'
        if not (scripts / 'blender_bridge/commons.py').is_file():
            raise ValueError('The configured Cascadeur needs upstream bridge 1.2.0 installed.')
        native = scripts / 'dance_library.py'
        source = Path(__file__).with_name('dance_library_native.py')
        if native.exists() and native.read_bytes() != source.read_bytes():
            backups = root / 'command-backup';backups.mkdir(exist_ok=True)
            shutil.copy2(native,backups / ('dance_library-' + str(time.time_ns()) + '.py'))
        # Only our independent script is installed. Upstream scripts and the
        # active animation_roundtrip companion are never replaced or patched.
        if not native.exists() or native.read_bytes() != source.read_bytes():
            shutil.copy2(source,native)
        result.update(request(executable,{'operation':'prepare','folder':str(root)}))
    return result


if __name__ == '__main__':
    path=Path(sys.argv[sys.argv.index('--')+1])
    job=json.loads(path.read_text(encoding='utf-8'))
    try:
        result=export(job)
    except Exception:
        result={'status':'error','message':traceback.format_exc()}
    (path.parent/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)
    if result['status']!='completed':raise SystemExit(1)
