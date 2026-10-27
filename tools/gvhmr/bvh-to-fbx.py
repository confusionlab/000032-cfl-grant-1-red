"""Convert only newly generated mocap in a factory-empty background Blender."""
import bpy
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np

root = Path(sys.argv[sys.argv.index('--')+1]).resolve()
for name in ('motion.fbx', 'motion.blend', 'fbx-verification.json'):
    if (root/name).exists(): raise ValueError(f'Preserving existing {name}; choose a new output folder')
with np.load(root/'motion-joints.npz', allow_pickle=False) as data:
    positions, names, fps = data['joints'], data['names'].tolist(), float(data['fps'])
axis = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
expected = positions @ axis.T
frames = len(positions)


def verify(rig):
    error = 0.
    for frame in range(frames):
        bpy.context.scene.frame_set(frame+1)
        bpy.context.view_layer.update()
        actual = np.array([tuple(rig.matrix_world @ rig.pose.bones[name].head) for name in names])
        error = max(error, float(np.max(np.linalg.norm(actual-expected[frame], axis=-1))))
    if not math.isfinite(error) or error > .001: raise ValueError(f'Export changed source joints: {error} m')
    return error


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = round(fps)
scene.render.fps_base = round(fps)/fps
scene.frame_start, scene.frame_end = 1, frames
bpy.ops.import_anim.bvh(filepath=str(root/'motion.bvh'), frame_start=1, global_scale=1,
                        axis_forward='-Z', axis_up='Y', use_fps_scale=False,
                        update_scene_fps=False, rotate_mode='NATIVE')
rig = bpy.context.object
rig.name = 'GVHMR_Body'
bvh_error = verify(rig)
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'motion.blend'))
bpy.ops.export_scene.fbx(filepath=str(root/'motion.fbx'), use_selection=True,
    object_types={'ARMATURE'}, add_leaf_bones=False, bake_anim=True,
    bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
    bake_anim_force_startend_keying=True, bake_anim_step=1, bake_anim_simplify_factor=0,
    axis_forward='-Z', axis_up='Y')
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = round(fps)
bpy.context.scene.render.fps_base = round(fps)/fps
bpy.ops.import_scene.fbx(filepath=str(root/'motion.fbx'), use_anim=True, anim_offset=0,
                          automatic_bone_orientation=False)
rigs = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
if len(rigs) != 1: raise ValueError('Expected one animated body in the exported FBX')
fbx_error = verify(rigs[0])
first, last = rigs[0].animation_data.action.frame_range
if round(last-first)+1 != frames: raise ValueError('FBX changed the animation length')
record = {'frames': frames, 'fps': fps, 'firstBlenderFrame': 1, 'jointsChecked': len(names),
          'maxBvhImportErrorMeters': bvh_error, 'maxFbxRoundtripErrorMeters': fbx_error,
          'fbxSha256': hashlib.sha256((root/'motion.fbx').read_bytes()).hexdigest(),
          'scope': 'skeleton transfer only; character retargeting and native Cascadeur edits are separate'}
(root/'fbx-verification.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print('GVHMR_FBX_VERIFIED', json.dumps(record), flush=True)
