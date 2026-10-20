"""Compare browser-generated paths with independent native measurements.

Measurements stay in local/ and are never paint-engine inputs.
"""
import argparse, json
from pathlib import Path
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('--native', type=Path, required=True)
p.add_argument('--browser', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
native = json.loads(a.native.read_text())
browser = json.loads(a.browser.read_text())
report = {}
for group, layers in [('Main', ['Red']), ('Env', ['Background', 'Black', 'Shadow'])]:
    observed = {row['id'] & 0xffffffff: row for name in layers for row in browser.get(name, [])}
    expected = {row['id']: row for row in native[group]}
    rows = []
    for ident in expected.keys() & observed.keys():
        n, b = expected[ident], observed[ident]
        npth = np.array(n['path'])
        bpth = np.array(b['path'])[:, :2]
        error = min(np.linalg.norm(npth - bpth, axis=1).mean(), np.linalg.norm(npth - bpth[::-1], axis=1).mean()) * 1080
        rows.append({'id': ident, 'pathPixels': float(error), 'widthRatio': b['shape'][3] / n['width'],
                     'depthError': b['style'][1] - n['paintDepth'],
                     'nativeCenter': npth.mean(axis=0).tolist(), 'browserCenter': bpth.mean(axis=0).tolist()})
    quantiles = lambda key: np.quantile([r[key] for r in rows], [0, .1, .5, .9, .99, 1]).tolist()
    report[group] = {'expected': len(expected), 'observed': len(observed), 'matched': len(rows),
                     'missingIds': list(expected.keys() - observed.keys()), 'extraIds': list(observed.keys() - expected.keys()),
                     'quantiles': {key: quantiles(key) for key in ['pathPixels', 'widthRatio', 'depthError']},
                     'worst': sorted(rows, key=lambda r: -r['pathPixels'])[:24]}
a.output.write_text(json.dumps(report, indent=2))
print(json.dumps({k: {x: y for x, y in v.items() if x not in ['worst', 'missingIds', 'extraIds']} for k, v in report.items()}, indent=2))
