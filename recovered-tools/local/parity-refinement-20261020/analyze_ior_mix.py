from pathlib import Path
import json
import numpy as np
from PIL import Image,ImageFilter
root=Path(__file__).resolve().parent;rows=json.loads((root/'suite-comparison.json').read_text());out=[]
for r in rows:
    def load(p,blur=False):
        im=Image.open(p).convert('RGB')
        if blur:im=im.filter(ImageFilter.GaussianBlur(24))
        return np.asarray(im,np.float32)
    item={'scene':r['scene'],'frame':r['frame'],'sphere':r['sphere']}
    for blur in [False,True]:
        ref=load(r['reference'],blur);finite=load(r['finite']['path'],blur);anchor=load(r['stable']['path'],blur);delta=anchor-finite;error=finite-ref
        ideal=float(np.clip(-np.sum(error*delta,dtype=np.float64)/max(1e-12,np.sum(delta*delta,dtype=np.float64)),0,1))
        item['broad' if blur else 'pixel']={'optimalAnchorFraction':ideal,'finiteRmse':float(np.sqrt(np.mean(error**2))),'halfMixRmse':float(np.sqrt(np.mean((error+.49*delta)**2))),'optimalMixRmse':float(np.sqrt(np.mean((error+ideal*delta)**2)))}
    out.append(item)
(root/'ior-mix-analysis.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
