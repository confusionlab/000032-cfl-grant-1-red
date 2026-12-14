from pathlib import Path
import json,hashlib
import numpy as np
from PIL import Image,ImageFilter
ROOT=Path(__file__).resolve().parent;captures=ROOT/'captures';prior=json.loads((ROOT.parent/'parity-mac-20261020/comparison-results.json').read_text());rows=[]
for base in prior:
 scene=base['scene'];frame=base['frame'];sphere=base['sphere'];ref=Image.open(base['reference']).convert('RGB');row={'scene':scene,'frame':frame,'sphere':sphere,'reference':base['reference'],'baseline':base['browser'],'before':{'rmse255':base['regions']['frame']['rmse255'],'mae255':base['regions']['frame']['mae255'],'blur24Rmse255':base['blur24Rmse255']}}
 for mode in ['stable','finite']:
  path=captures/f'suite-{mode}-{scene}-{frame}-{"sphere" if sphere else "base"}.png'
  if not path.exists():continue
  web=Image.open(path).convert('RGB');assert web.size==ref.size;d=np.asarray(ref,np.float32)-np.asarray(web,np.float32);blur=np.asarray(ref.filter(ImageFilter.GaussianBlur(24)),np.float32)-np.asarray(web.filter(ImageFilter.GaussianBlur(24)),np.float32);row[mode]={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'rmse255':float(np.sqrt(np.mean(d*d))),'mae255':float(np.mean(np.abs(d))),'blur24Rmse255':float(np.sqrt(np.mean(blur*blur)))}
 if 'stable' in row or 'finite' in row:rows.append(row)
(ROOT/'suite-comparison.json').write_text(json.dumps(rows,indent=2))
for r in rows:print(r['scene'],r['frame'],r['sphere'], 'before',round(r['before']['rmse255'],3),round(r['before']['blur24Rmse255'],3), 'after',[(m,round(r[m]['rmse255'],3),round(r[m]['blur24Rmse255'],3)) for m in ['stable','finite'] if m in r])
