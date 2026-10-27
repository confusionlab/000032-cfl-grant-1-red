"""Portable GVHMR world-parameter NPZ -> body-only Y-up BVH, without pickle.

The licensed neutral model is read locally for the predicted subject's rest
skeleton. Neither the model nor a substitute skeleton is bundled here.
"""
import argparse
import json
from pathlib import Path
import numpy as np

PARENTS = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19]
NAMES = ['Hips', 'LeftUpLeg', 'RightUpLeg', 'Spine', 'LeftLeg', 'RightLeg', 'Spine1',
         'LeftFoot', 'RightFoot', 'Spine2', 'LeftToeBase', 'RightToeBase', 'Neck',
         'LeftShoulder', 'RightShoulder', 'Head', 'LeftArm', 'RightArm',
         'LeftForeArm', 'RightForeArm', 'LeftHand', 'RightHand']


def axis_angle_matrices(values):
    values = np.asarray(values, dtype=np.float64)
    angle = np.linalg.norm(values, axis=-1)
    skew = np.zeros(values.shape[:-1]+(3, 3))
    x, y, z = np.moveaxis(values, -1, 0)
    skew[..., 0, 1], skew[..., 0, 2] = -z, y
    skew[..., 1, 0], skew[..., 1, 2] = z, -x
    skew[..., 2, 0], skew[..., 2, 1] = -y, x
    return np.eye(3) + np.sinc(angle/np.pi)[..., None, None]*skew + \
        (.5*np.sinc(angle/(2*np.pi))**2)[..., None, None]*(skew @ skew)


def euler_zyx(rotations):
    r = rotations
    y = np.arcsin(np.clip(-r[..., 2, 0], -1, 1))
    x, z = np.arctan2(r[..., 2, 1], r[..., 2, 2]), np.arctan2(r[..., 1, 0], r[..., 0, 0])
    singular = np.abs(np.cos(y)) < 1e-7
    x = np.where(singular, np.arctan2(-r[..., 1, 2], r[..., 1, 1]), x)
    z = np.where(singular, 0, z)
    result = np.unwrap(np.stack([z, y, x], axis=-1), axis=0)
    z, y, x = np.moveaxis(result, -1, 0)
    cz, sz, cy, sy, cx, sx = np.cos(z), np.sin(z), np.cos(y), np.sin(y), np.cos(x), np.sin(x)
    decoded = np.stack([cz*cy, cz*sy*sx-sz*cx, cz*sy*cx+sz*sx,
                        sz*cy, sz*sy*sx+cz*cx, sz*sy*cx-cz*sx,
                        -sy, cy*sx, cy*cx], axis=-1).reshape(r.shape)
    if np.max(np.abs(decoded-r)) > 2e-6: raise ValueError('Rotation conversion mismatch')
    return np.rad2deg(result)


def convert(npz_file, body_model, output, expected_joints=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any((output/name).exists() for name in ('motion.bvh', 'motion-joints.npz', 'conversion.json')):
        raise ValueError('Preserving existing exports; use a new output directory')
    with np.load(npz_file, allow_pickle=False) as source:
        params = {key: np.asarray(source['world_'+key], dtype=np.float64)
                  for key in ('body_pose', 'global_orient', 'transl', 'betas')}
        fps = float(source['fps'])
    frames = len(params['transl'])
    if frames < 2 or not np.isfinite(fps) or not 1 <= fps <= 240: raise ValueError('Invalid motion timing')
    for key, width in [('body_pose', 63), ('global_orient', 3), ('transl', 3), ('betas', 10)]:
        value = params[key]
        if value.shape != (frames, width) or not np.isfinite(value).all(): raise ValueError(f'Invalid {key}')
    if not np.allclose(params['betas'], params['betas'][0], atol=1e-6, rtol=0):
        raise ValueError('Frame-varying body proportions are not supported; preserve the original NPZ')
    with np.load(body_model, allow_pickle=False) as model:
        parents = model['kintree_table'][0, :22].astype(np.int64)
        parents[0] = -1
        if list(parents) != PARENTS: raise ValueError('Expected the standard SMPL-X body hierarchy')
        template = np.asarray(model['v_template'], dtype=np.float64)
        shapedirs = np.asarray(model['shapedirs'][:, :, :10], dtype=np.float64)
        regressor = np.asarray(model['J_regressor'][:22], dtype=np.float64)
        rest = regressor @ (template + np.einsum('vck,k->vc', shapedirs, params['betas'][0]))
    if rest.shape != (22, 3) or not np.isfinite(rest).all(): raise ValueError('Invalid rest skeleton')
    rotations = axis_angle_matrices(np.concatenate([params['global_orient'][:, None], params['body_pose'].reshape(frames, 21, 3)], axis=1))
    offsets = np.zeros((22, 3))
    global_rotations = np.empty_like(rotations)
    joints = np.empty((frames, 22, 3))
    joints[:, 0] = rest[0] + params['transl']
    for joint, parent in enumerate(PARENTS):
        global_rotations[:, joint] = rotations[:, joint] if parent < 0 else global_rotations[:, parent] @ rotations[:, joint]
        if parent >= 0:
            offsets[joint] = rest[joint]-rest[parent]
            joints[:, joint] = joints[:, parent] + np.einsum('fij,j->fi', global_rotations[:, parent], offsets[joint])
    error = None
    if expected_joints is not None:
        if expected_joints.shape != joints.shape: raise ValueError('Source reference length differs')
        error = float(np.max(np.linalg.norm(joints-expected_joints, axis=-1)))
        if not np.isfinite(error) or error > .001: raise ValueError(f'SMPL-X joint mismatch: {error} m')
    lines, order = ['HIERARCHY'], []
    vector = lambda value: ' '.join(f'{v:.9f}' for v in value)

    def node(joint, level=0):
        tab = '  '*level
        order.append(joint)
        lines.extend([f'{tab}{"ROOT" if joint == 0 else "JOINT"} {NAMES[joint]}', tab+'{',
                      tab+'  OFFSET '+vector(offsets[joint]),
                      tab+'  CHANNELS '+('6 Xposition Yposition Zposition ' if joint == 0 else '3 ')+'Zrotation Yrotation Xrotation'])
        children = [j for j, parent in enumerate(PARENTS) if parent == joint]
        for child in children: node(child, level+1)
        if not children:
            lines.extend([tab+'  End Site', tab+'  {', tab+'    OFFSET '+vector(offsets[joint]*.3), tab+'  }'])
        lines.append(tab+'}')

    node(0)
    angles = euler_zyx(rotations)
    rows = np.concatenate([joints[:, 0], angles[:, order].reshape(frames, -1)], axis=1)
    lines.extend(['MOTION', f'Frames: {frames}', f'Frame Time: {1/fps:.16f}'])
    lines.extend(vector(row) for row in rows)
    (output/'motion.bvh').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    np.savez_compressed(output/'motion-joints.npz', joints=joints, names=np.array(NAMES), fps=fps)
    record = {'frames': frames, 'fps': fps, 'units': 'meters', 'upAxis': 'Y',
              'joints': NAMES, 'source': 'GVHMR world SMPL-X parameters',
              'maxSourceJointErrorMeters': error, 'endSites': 'inferred display tips',
              'scope': '22 body joints; no recovered finger or face animation'}
    (output/'conversion.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--npz', required=True)
    parser.add_argument('--body-model', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(convert(args.npz, args.body_model, args.output), indent=2))
