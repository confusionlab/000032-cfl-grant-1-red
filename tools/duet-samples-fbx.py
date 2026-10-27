"""Background-only paired BVH -> FBX, with all-frame source position checks."""
import bpy
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

root = Path(sys.argv[sys.argv.index('--')+1]).resolve()
catalog = json.loads((root/'catalog.json').read_text(encoding='utf-8'))
keep = [j for j in range(55) if j not in (22, 23, 24)]
names = catalog['preview']['names']


def verify(rigs, expected, frames):
    error = 0.0
    scene = bpy.context.scene
    if len(rigs) != 2: raise ValueError('The duet must have two armatures')
    for frame in range(frames):
        scene.frame_set(frame+1)
        bpy.context.view_layer.update()
        for rig, positions in zip(rigs, expected):
            actual = np.array([tuple(rig.matrix_world @ rig.pose.bones[names[j]].head) for j in keep])
            error = max(error, float(np.max(np.linalg.norm(actual-positions[frame, keep], axis=-1))))
    if error > .001: raise ValueError(f'Animation differs from source by {error} m')
    return error


for sample in catalog['samples']:
    dest = root/'derived'/sample['id']/f"{sample['id']}-paired.fbx"
    if dest.exists():
        raise ValueError(f'Refusing to overwrite {dest}; use a new output folder or verify the retained export')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = sample['fps']
    scene.frame_start, scene.frame_end = 1, sample['frames']
    rigs, expected = [], []
    for actor in sample['actors']:
        bpy.ops.import_anim.bvh(filepath=str(root/actor['bvh']['path']), frame_start=1,
                                global_scale=1, axis_forward='-Z', axis_up='Y',
                                use_fps_scale=False, update_scene_fps=False, rotate_mode='NATIVE')
        rig = bpy.context.object
        rig.name = 'DD100_'+actor['role']
        rigs.append(rig)
        expected.append(np.load(root/actor['files']['pos3d']['path'], allow_pickle=False).reshape(-1, 55, 3))
    imported_error = verify(rigs, expected, sample['frames'])
    bpy.ops.object.select_all(action='DESELECT')
    for rig in rigs: rig.select_set(True)
    bpy.context.view_layer.objects.active = rigs[0]
    bpy.ops.export_scene.fbx(filepath=str(dest), use_selection=True, object_types={'ARMATURE'},
        add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
        bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
        bake_anim_step=1, bake_anim_simplify_factor=0, axis_forward='-Z', axis_up='Y')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = sample['fps']
    bpy.ops.import_scene.fbx(filepath=str(dest), use_anim=True, anim_offset=0, automatic_bone_orientation=False)
    restored = [bpy.data.objects['DD100_'+actor['role']] for actor in sample['actors']]
    exported_error = verify(restored, expected, sample['frames'])
    sample['fbx'] = {'filename': dest.name, 'path': dest.relative_to(root).as_posix(),
                     'bytes': dest.stat().st_size, 'sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
                     'maxRoundtripErrorMeters': exported_error, 'maxBvhImportErrorMeters': imported_error,
                     'framesChecked': sample['frames'], 'jointsPerActorChecked': len(keep)}
    # Preserve a completed receipt even if a later sample fails.
    (root/'catalog.json').write_text(json.dumps(catalog, indent=2), encoding='utf-8')
    print('DUET_FBX_VERIFIED', sample['id'], imported_error, exported_error, flush=True)
