"""Use the pinned upstream API; preserve video, params, intrinsics and source timing."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import shutil
import numpy as np
import torch
import gvhmr
from export_motion import convert
from gpu_check import check as check_gpu


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--camera', choices=['static', 'simplevo'], default='static')
    parser.add_argument('--f-mm', type=float, help='35mm-equivalent focal length, e.g. 13 for the confirmed ultrawide lens')
    parser.add_argument('--no-render', action='store_true')
    args = parser.parse_args()
    if args.f_mm is not None and not .1 <= args.f_mm <= 1000:
        parser.error('--f-mm must be a finite 35mm-equivalent focal length between 0.1 and 1000 mm')
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output/'motion.npz').exists(): raise ValueError('Use a new run directory; previous recovery is preserved')
    gpu = check_gpu()
    (args.output/'gpu-check.json').write_text(json.dumps(gpu, indent=2))
    from gvhmr.utils.assets import ensure_body_models, BODY_MODEL_ROOT
    ensure_body_models(smpl=False)
    source_dir = args.output/'source'
    source_dir.mkdir(exist_ok=True)
    staged_video = source_dir/args.video.name
    shutil.copy2(args.video, staged_video)
    for suffix in ('.intrinsics.json', '.intrinsics.npz'):
        sidecar = args.video.with_suffix(suffix)
        if sidecar.exists(): shutil.copy2(sidecar, staged_video.with_suffix(suffix))
    started = time.monotonic()
    pipeline = gvhmr.pipeline('human-motion-recovery')
    lens = {'f_mm': args.f_mm} if args.f_mm is not None else {}
    result = pipeline(staged_video, static_camera=args.camera == 'static', camera='simplevo',
                      flip_test=True, render=False, output_dir=args.output/'upstream', **lens)
    result.save(args.output/'hmr4d_results.pt')
    result.save_npz(args.output/'motion.npz')
    # Independent official SMPL-X forward pass checks the portable FK conversion.
    from gvhmr.utils.smplx_utils import make_smplx
    body = make_smplx('supermotion').cpu()
    expected = []
    with torch.no_grad():
        for first in range(0, result.num_frames, 32):
            params = {key: value[first:first+32].cpu() for key, value in result.smpl_params_world.items()}
            expected.append(body(**params).joints[:, :22].numpy())
    conversion = convert(args.output/'motion.npz', BODY_MODEL_ROOT/'smplx/SMPLX_NEUTRAL.npz',
                         args.output/'exports', np.concatenate(expected))
    render_error = None
    if not args.no_render:
        try:
            # Native SMPL-X rendering uses the same required SMPL-X model; no second SMPL login is needed.
            result.render(mesh='smplx')
        except Exception as error:
            render_error = str(error)
            print('Motion saved; overlay rendering pending:', render_error, flush=True)
    digest = hashlib.sha256()
    with args.video.open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''): digest.update(block)
    record = {'status': 'motion-recovered', 'sourceVideo': args.video.name, 'sourceSha256': digest.hexdigest(),
              'sourceBytes': args.video.stat().st_size, 'camera': args.camera,
              'focalMm35Equivalent': args.f_mm,
              'gvhmrCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'elapsedSeconds': time.monotonic()-started, 'conversion': conversion,
              'renderPending': render_error, 'gpu': gpu}
    (args.output/'recovery.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record, indent=2), flush=True)


if __name__ == '__main__': main()
