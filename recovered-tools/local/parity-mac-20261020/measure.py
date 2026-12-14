from pathlib import Path
from PIL import Image,ImageFilter,ImageDraw
import numpy as np,json,hashlib
ROOT=Path('/Users/kihaahn/code/000032-cfl-grant-1-red');OUT=ROOT/'local/parity-mac-20261020';REF=ROOT/'public/animation/original/references'
rows=[]
for q in sorted(OUT.glob('CustomPaint_*_native.png')):
 bits=q.stem.split('_');scene=bits[1];frame=int(bits[2]);sphere='_sphere_' in q.name
 r=REF/f'{scene}-{frame:04d}{"-sphere" if sphere else ""}.png'
 if not r.exists():continue
 a=Image.open(r).convert('RGB');b=Image.open(q).convert('RGB')
 if a.size!=b.size:raise ValueError('Native size mismatch')
 box=(1120,160,2120,960) if scene=='hug' else (1070,230,1570,900)
 row={'scene':scene,'frame':frame,'sphere':sphere,'size':a.size,'reference':str(r),'browser':str(q),'referenceSha256':hashlib.sha256(r.read_bytes()).hexdigest(),'browserSha256':hashlib.sha256(q.read_bytes()).hexdigest(),'regions':{}}
 for region,bbox in [('frame',(0,0,*a.size)),('detail',box)]:
  x=np.asarray(a.crop(bbox)).astype(np.float32);y=np.asarray(b.crop(bbox)).astype(np.float32);d=x-y
  row['regions'][region]={'mae255':float(np.abs(d).mean()),'rmse255':float(np.sqrt((d*d).mean())),'max255':float(np.abs(d).max()),'identicalPixels':int((d==0).all(axis=2).sum()),'pixels':int(d.shape[0]*d.shape[1])}
 x=np.asarray(a.filter(ImageFilter.GaussianBlur(24))).astype(np.float32);y=np.asarray(b.filter(ImageFilter.GaussianBlur(24))).astype(np.float32);row['blur24Rmse255']=float(np.sqrt(((x-y)**2).mean()))
 diff=np.abs(np.asarray(a).astype(np.int16)-np.asarray(b).astype(np.int16));Image.fromarray(np.minimum(diff*3,255).astype(np.uint8)).save(OUT/f'{scene}-{frame:04d}-difference-x3.png')
 for kind,img in [('blender',a),('threejs',b)]:img.crop(box).save(OUT/f'{scene}-{frame:04d}-{kind}-crop.png')
 row['key']=f'{scene}-{frame:04d}'+('-sphere' if sphere else '-base' if scene=='hug' else '');
 row['cropBox']=box
 rows.append(row)
(OUT/'comparison-results.json').write_text(json.dumps(rows,indent=2))
print(json.dumps([{k:v for k,v in r.items() if k in ['scene','frame','sphere','regions','blur24Rmse255']} for r in rows],indent=2))
