from pathlib import Path
import json,datetime
root=Path(__file__).resolve().parents[1];p=root/'local/snapshots/S013-native-atlas-selection/manifest.json'
d=json.loads(p.read_text(encoding='utf-8'))
d['userVisualAcceptance']={'accepted':True,'scope':'Static Three.js visual fidelity','statement':'They look virtually identical to me now. Good job.','recordedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
p.write_text(json.dumps(d,indent=2),encoding='utf-8')
with (root/'local/snapshots/INDEX.md').open('a',encoding='utf-8') as f:f.write('\nS013 static visual fidelity accepted by the user. Numerical comparisons remain recorded separately.\n')
