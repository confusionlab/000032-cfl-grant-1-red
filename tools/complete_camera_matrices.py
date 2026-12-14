"""Preserve Blender's float inverse for a previously exported source cache.

Run in an isolated Blender process. Reads recorded camera matrices only; opens
no artist scene. Writes a separate generated manifest, never its original input.
"""
import argparse
import json
import sys
from pathlib import Path
from mathutils import Matrix

p = argparse.ArgumentParser()
p.add_argument('--manifest', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
if a.manifest.resolve() == a.output.resolve():
    raise ValueError('Choose a separate output to preserve the input manifest.')
m = json.loads(a.manifest.read_text())
count = 0
for shot in m['shots']:
    for frame in shot['frames']:
        values = frame['camera']['matrixWorld']
        matrix = Matrix([[values[column * 4 + row] for column in range(4)] for row in range(4)])
        inverse = matrix.inverted()
        frame['camera']['matrixWorldInverse'] = [inverse[row][column] for column in range(4) for row in range(4)]
        count += 1
m['cameraPrecision'] = 'Blender mathutils float matrix inverse'
a.output.parent.mkdir(parents=True, exist_ok=True)
temp = a.output.with_suffix(a.output.suffix + '.tmp')
temp.write_text(json.dumps(m, indent=2))
temp.replace(a.output)
print('CAMERA_INVERSES_EXPORTED', count, a.output, flush=True)
