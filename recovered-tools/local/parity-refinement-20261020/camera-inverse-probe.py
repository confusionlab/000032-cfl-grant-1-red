import sys,json
from pathlib import Path
from mathutils import Matrix
m=json.loads(Path('public/animation/original.json').read_text());r=[]
for s in m['shots']:
 for f in s['frames']:
  a=f['camera']['matrixWorld'];mat=Matrix([[a[c*4+i] for c in range(4)] for i in range(4)]);inv=mat.inverted();r.append({'scene':s['id'],'frame':f['frame'],'matrixWorld':a,'matrixWorldInverse':[inv[i][c] for c in range(4) for i in range(4)]})
Path('local/parity-refinement-20261020/camera-native-inverse.json').write_text(json.dumps(r,indent=2));print('CAMERA_INVERSES',len(r))
