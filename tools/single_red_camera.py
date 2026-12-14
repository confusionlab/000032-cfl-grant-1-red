"""Simplify the Red shot to one animated camera with native GN shake.

CLI always writes a new copy. The live application makes separate disk/live
backups before calling simplify_camera().
"""
import argparse
import json
import sys
from pathlib import Path
import bpy
from mathutils import Matrix


def simplify_camera():
    scene = bpy.data.scenes['SH020_Movement']
    camera = bpy.data.objects['SH020_Movement.Camera']
    extra = bpy.data.objects['SH020_Movement.Camera.Render']
    shake = bpy.data.objects['SH020.Red.CameraShake']
    offset = bpy.data.objects['SH020.Red.CameraOffset']
    assert camera.parent == offset and extra.parent == camera and shake.parent == camera
    assert camera.data == extra.data
    assert not extra.children, 'Extra camera has new children; inspect before conversion'
    assert len(extra.constraints) == 1 and extra.constraints[0].type == 'GEOMETRY_ATTRIBUTE'
    assert not any(c.type == 'GEOMETRY_ATTRIBUTE' for c in camera.constraints)
    previous, frame = bpy.context.window.scene, scene.frame_current
    bpy.context.window.scene = scene
    before = []
    identity_error = 0.
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        before.append(extra.matrix_world.copy())
        identity_error = max(identity_error, max(abs(extra.matrix_basis[r][c] - (r == c))
                                              for r in range(4) for c in range(4)))
    assert identity_error < 1e-7, ('Extra camera has non-identity animated offsets; preserve them explicitly', identity_error)
    # The node signal is camera-local; its Empty needs no camera parenting.
    # Moving it beside the camera avoids a dependency cycle when that camera
    # reads the procedural transform itself.
    shake.parent = offset
    shake.matrix_parent_inverse = Matrix.Identity(4)
    shake.matrix_basis = Matrix.Identity(4)
    old = extra.constraints[0]
    constraint = camera.constraints.new('GEOMETRY_ATTRIBUTE')
    for name in ['name','target','attribute_name','domain','apply_target_transform',
                 'data_type','sample_index','mix_loc','mix_rot','mix_scl','mix_mode',
                 'influence','mute','owner_space','target_space']:
        setattr(constraint, name, getattr(old, name))
    # Retain harmless zero-transform keys in the datablock library for recovery.
    if extra.animation_data and extra.animation_data.action:
        extra.animation_data.action.use_fake_user = True
    extra.user_remap(camera)
    bpy.data.objects.remove(extra, do_unlink=True)
    scene.camera = camera
    camera['purpose'] = 'The single Red shot camera. Animate this camera or CameraOffset; Geometry Nodes adds procedural shake.'
    shake['purpose'] = 'Camera Shake Geometry Nodes modifier. Adjust Shake Amount here; the camera reads the signal directly.'
    errors = []
    for f, expected in zip(range(scene.frame_start, scene.frame_end + 1), before):
        scene.frame_set(f)
        errors.append(max(abs(camera.matrix_world[r][c] - expected[r][c])
                          for r in range(4) for c in range(4)))
    assert max(errors) < .0001, ('Single-camera result changed framing', max(errors))
    assert constraint.is_valid
    assert [o for o in scene.objects if o.type == 'CAMERA'] == [camera]
    note = bpy.data.texts.get('SH020 · Camera controls') or bpy.data.texts.new('SH020 · Camera controls')
    note.clear()
    note.write('One Red shot camera: SH020_Movement.Camera. Animate its existing keyframes or CameraOffset.\n'
               'CameraFollow tracks Red. CameraOffset adds editable framing.\n'
               'Select SH020.Red.CameraShake > Modifiers > Camera Shake: Shake Amount 0 off, 1 default, 2 double. Speed, Translation, Rotation and Seed are exposed.\n'
               'The camera reads the Geometry Nodes matrix through its native Geometry Attribute constraint. No second camera or shake drivers.\n')
    scene.frame_set(frame)
    bpy.context.window.scene = previous
    bpy.context.view_layer.update()
    return {'camera': camera.name, 'shotCameraCount': 1, 'framesVerified': len(errors),
            'maximumWorldMatrixError': max(errors), 'removedCameraLocalIdentityError': identity_error,
            'originalCameraAction': camera.animation_data.action.name if camera.animation_data and camera.animation_data.action else None,
            'shakeController': shake.name}


def main():
    p = argparse.ArgumentParser();p.add_argument('--source', required=True);p.add_argument('--output', required=True)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    output = Path(args.output).resolve();assert not output.exists()
    bpy.ops.wm.open_mainfile(filepath=str(Path(args.source).resolve()), use_scripts=False)
    report = simplify_camera()
    bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=False, compress=True)
    output.with_suffix('.json').write_text(json.dumps(report, indent=2))
    print('SINGLE_CAMERA_VERIFIED', json.dumps(report), flush=True)
if __name__ == '__main__': main()
