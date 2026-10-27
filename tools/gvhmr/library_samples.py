"""Read verified source joints in a factory-empty Blender; never load an artist scene."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

run, output = map(Path, sys.argv[sys.argv.index('--')+1:])
source = run/'recovery/exports/motion-joints.npz'
with np.load(source, allow_pickle=False) as data:
    joints, names, fps = data['joints'], data['names'].tolist(), float(data['fps'])
if joints.shape != (len(joints), len(names), 3) or len(joints) < 2 or not np.isfinite(joints).all():
    raise ValueError('Invalid recovered source joints')
if len(names) != 22 or len(set(names)) != 22 or not np.isfinite(fps) or fps != 30:
    raise ValueError('Expected the verified 22-joint 30fps GVHMR export')
record = {'sourceJointSha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'fps': fps,
          'samples': [{name: joints[frame, i].tolist() for i, name in enumerate(names)} for frame in range(len(joints))]}
with output.open('x', encoding='utf-8') as stream:
    json.dump(record, stream)
