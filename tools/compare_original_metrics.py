"""Compare independent native measurements with exported Studio diagnostics."""
import json,sys,numpy as np
from pathlib import Path
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/'public/animation/original.json').read_text())
native=json.loads((root/'local/original-demo/native-attributes.json').read_text())
for shot in manifest['shots']:
 frame=next(f for f in shot['frames'] if f['frame']==(25 if shot['id']=='dance' else 94))
 camera=np.linalg.inv(np.array(frame['camera']['matrixWorld']).reshape(4,4).T)
 data=np.fromfile(root/'public/animation'/frame['geometry'],np.float32).reshape(-1,6)
 depth=-(data[:,:3]@camera[2,:3]+camera[2,3])
 end=next(k['offset'] for k in frame['parts'] if k['role']==2)
 print(shot['id'],'raw environment range',depth[:end].min(),depth[:end].max())
 env=next(v for k,v in native[shot['id']].items() if k.startswith('Layer'))
 pairs=[[-(camera@np.r_[s['attributes']['PositionX'],1])[2],s['attributes']['Flatten Offset']] for s in env['samples']]
 slope,intercept=np.linalg.lstsq(np.c_[np.array(pairs)[:,0],np.ones(len(pairs))],np.array(pairs)[:,1],rcond=None)[0]
 print('native compression: offset =',slope,'* source Z +',intercept)
 print('native source pairs',np.round(pairs[:5],5).tolist())
if len(sys.argv)>1:
 d=json.loads(Path(sys.argv[1]).read_text())
 for name,strokes in d.items():
  if name.startswith('_') or not strokes:continue
  lengths=[np.linalg.norm(np.diff(np.array(s['path'])[:,:2],axis=0),axis=1).sum() for s in strokes]
  widths=[s['shape'][3] for s in strokes]
  print('browser',name,len(strokes),'length quantiles',np.quantile(lengths,[.1,.5,.9]).round(5),'width quantiles',np.quantile(widths,[.1,.5,.9]).round(5))
