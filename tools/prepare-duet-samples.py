"""Build verified Y-up BVHs and exact paired previews from private DD100 arrays.

No SMPL-X mesh/model download is needed. Joint offsets are inferred from the
publisher's positions and checked against every frame before writing outputs.
"""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from importlib.util import module_from_spec, spec_from_file_location

spec = spec_from_file_location('duet_download', Path(__file__).with_name('download-duet-samples.py'))
download = module_from_spec(spec)
spec.loader.exec_module(download)
retain = download.retain

PARENTS = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14,
           16, 17, 18, 19, 15, 15, 15, 20, 25, 26, 20, 28, 29, 20, 31, 32,
           20, 34, 35, 20, 37, 38, 21, 40, 41, 21, 43, 44, 21, 46, 47,
           21, 49, 50, 21, 52, 53]
NAMES = ['Hips', 'LeftUpLeg', 'RightUpLeg', 'Spine', 'LeftLeg', 'RightLeg',
         'Spine1', 'LeftFoot', 'RightFoot', 'Spine2', 'LeftToeBase',
         'RightToeBase', 'Neck', 'LeftShoulder', 'RightShoulder', 'Head',
         'LeftArm', 'RightArm', 'LeftForeArm', 'RightForeArm', 'LeftHand',
         'RightHand', 'Jaw', 'LeftEye', 'RightEye'] + [
             f'{side}Hand{finger}{joint}' for side in ('Left', 'Right')
             for finger in ('Index', 'Middle', 'Pinky', 'Ring', 'Thumb')
             for joint in (1, 2, 3)]
# Facial joints are not useful for skeleton transfer; keep all body/finger joints.
KEEP = [i for i in range(55) if i not in (22, 23, 24)]
AXIS = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)


def file_record(root, path, data):
    return dict(retain(path, data), path=path.relative_to(root).as_posix())


def euler_zyx(rotations):
    """R = Rz @ Ry @ Rx, returned in BVH channel order Z,Y,X."""
    r = rotations
    y = np.arcsin(np.clip(-r[..., 2, 0], -1, 1))
    x = np.arctan2(r[..., 2, 1], r[..., 2, 2])
    z = np.arctan2(r[..., 1, 0], r[..., 0, 0])
    singular = np.abs(np.cos(y)) < 1e-7
    x = np.where(singular, np.arctan2(-r[..., 1, 2], r[..., 1, 1]), x)
    z = np.where(singular, 0, z)
    angles = np.unwrap(np.stack([z, y, x], axis=-1), axis=0)
    z, y, x = np.moveaxis(angles, -1, 0)
    cz, sz, cy, sy, cx, sx = np.cos(z), np.sin(z), np.cos(y), np.sin(y), np.cos(x), np.sin(x)
    check = np.stack([cz*cy, cz*sy*sx-sz*cx, cz*sy*cx+sz*sx,
                      sz*cy, sz*sy*sx+cz*cx, sz*sy*cx-cz*sx,
                      -sy, cy*sx, cy*cx], axis=-1).reshape(r.shape)
    if np.max(np.abs(check-r)) > 2e-6:
        raise ValueError('Euler conversion changed the source rotations')
    return np.rad2deg(angles)


def bvh(positions, rotations, fps):
    global_rotations = np.empty_like(rotations)
    offsets = np.zeros((55, 3))
    reconstructed = np.empty_like(positions)
    reconstructed[:, 0] = positions[:, 0]
    for joint, parent in enumerate(PARENTS):
        global_rotations[:, joint] = rotations[:, joint] if parent < 0 else global_rotations[:, parent] @ rotations[:, joint]
        if parent >= 0:
            offsets[joint] = global_rotations[0, parent].T @ (positions[0, joint]-positions[0, parent])
            reconstructed[:, joint] = reconstructed[:, parent] + np.einsum('fij,j->fi', global_rotations[:, parent], offsets[joint])
    error = float(np.max(np.linalg.norm(reconstructed-positions, axis=-1)))
    if error > .001:
        raise ValueError(f'Inferred skeleton changed source positions: {error} m')
    local = rotations.copy()
    local[:, 0] = AXIS @ local[:, 0]
    angles = euler_zyx(local)
    world_positions = positions @ AXIS.T
    lines, order = ['HIERARCHY'], []
    vector = lambda value: ' '.join(f'{v:.9f}' for v in value)

    def node(joint, depth=0):
        order.append(joint)
        tab = '  '*depth
        lines.extend([f'{tab}{"ROOT" if joint == 0 else "JOINT"} {NAMES[joint]}', tab+'{',
                      tab+'  OFFSET '+vector(offsets[joint]),
                      tab+'  CHANNELS '+('6 Xposition Yposition Zposition ' if joint == 0 else '3 ')+'Zrotation Yrotation Xrotation'])
        children = [i for i in KEEP if PARENTS[i] == joint]
        for child in children: node(child, depth+1)
        if not children:
            # End sites are display-only extrapolations, not captured markers.
            tip = offsets[joint]*.4
            lines.extend([tab+'  End Site', tab+'  {', tab+'    OFFSET '+vector(tip), tab+'  }'])
        lines.append(tab+'}')

    node(0)
    lines.extend(['MOTION', f'Frames: {len(positions)}', f'Frame Time: {1/fps:.16f}'])
    values = np.concatenate([world_positions[:, 0], angles[:, order].reshape(len(positions), -1)], axis=1)
    lines.extend(vector(row) for row in values)
    return ('\n'.join(lines)+'\n').encode(), error


def prepare(root, license_file, raw_archive=None):
    root = Path(root).resolve()
    catalog = json.loads((root/'catalog.json').read_text(encoding='utf-8'))
    license_bytes = Path(license_file).read_bytes()
    catalog['license'] = file_record(root, root/'LICENSE-DD100.txt', license_bytes)
    catalog['credit'] = 'DD100 / Duolando — Li Siyao and collaborators, ICLR 2024'
    catalog['preview'] = {'joints': 55, 'parents': PARENTS, 'names': NAMES,
                          'format': 'float32-le, frame/actor/joint/xyz', 'upAxis': 'Y', 'units': 'meters'}
    if raw_archive:
        path = Path(raw_archive)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(4*1024*1024), b''): digest.update(block)
        catalog['rawArchiveReceipt'] = {'filename': path.name, 'bytes': path.stat().st_size, 'sha256': digest.hexdigest()}
    for sample in catalog['samples']:
        folder = root/'derived'/sample['id']
        folder.mkdir(parents=True, exist_ok=True)
        preview, paired = [], []
        for actor in sample['actors']:
            for file in actor['files'].values():
                data = (root/file['path']).read_bytes()
                if hashlib.sha256(data).hexdigest() != file['sha256']: raise ValueError('Original hash mismatch')
            positions = np.load(root/actor['files']['pos3d']['path'], allow_pickle=False).reshape(-1, 55, 3).astype(np.float64)
            rotations = np.load(root/actor['files']['rotmat']['path'], allow_pickle=False)[:, 3:].reshape(-1, 55, 3, 3)
            if len(positions) != sample['frames']: raise ValueError('Invalid sample length')
            content, error = bvh(positions, rotations, sample['fps'])
            dest = folder/f"{sample['id']}_{actor['id']}.bvh"
            actor['bvh'] = file_record(root, dest, content)
            actor['maxReconstructionErrorMeters'] = error
            paired.append(dest)
            preview.append(positions @ AXIS.T)
        binary = np.stack(preview, axis=1).astype('<f4').tobytes()
        sample['preview'] = file_record(root, folder/'preview.bin', binary)
        # A bundle always contains both synchronized actors and the source notice.
        import io
        output = io.BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            for dest in paired:
                # Fixed timestamps make re-running the converter deterministic.
                from zipfile import ZipInfo
                info = ZipInfo(dest.name, (2026, 1, 1, 0, 0, 0)); info.compress_type = ZIP_DEFLATED
                archive.writestr(info, dest.read_bytes())
            for name, data in [('LICENSE-DD100.txt', license_bytes), ('README.txt',
                (f"{sample['title']} / {sample['id']}\nSource: {catalog['sourceUrl']}\n"
                 f"{catalog['credit']}\nNon-commercial use only; see license.\n"
                 f"30 fps, {sample['frames']} frames, meters, Y-up. Both files start on the same frame.\n"
                 "Keep original root placement; do not center the dancers separately.\n"
                 "Derived body/finger skeletons. Facial joints omitted; end-site tips inferred.\n").encode())]:
                info = ZipInfo(name, (2026, 1, 1, 0, 0, 0)); info.compress_type = ZIP_DEFLATED
                archive.writestr(info, data)
        sample['bundle'] = file_record(root, folder/f"{sample['id']}-paired-bvh.zip", output.getvalue())
        print(sample['id'], 'ready', [a['maxReconstructionErrorMeters'] for a in sample['actors']], flush=True)
    (root/'catalog.json').write_text(json.dumps(catalog, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--library', required=True)
    parser.add_argument('--license-file', required=True)
    parser.add_argument('--raw-archive')
    args = parser.parse_args()
    prepare(args.library, args.license_file, args.raw_archive)
