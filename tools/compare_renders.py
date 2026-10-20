"""Create honest, unscaled native-pixel comparison crops from real renders."""
import argparse,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--reference',default='public/shot/reference.png');p.add_argument('--browser',default='artifacts/threejs-4k.png');p.add_argument('--output',default='artifacts')
a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
ref=Image.open(a.reference).convert('RGB');web=Image.open(a.browser).convert('RGB')
if ref.size!=web.size:raise ValueError('Compare renders at the same native resolution')
# The reference shot's Red character. No resampling, sharpening or denoising.
box=(1130,420,1580,1600);left=ref.crop(box);right=web.crop(box)
board=Image.new('RGB',(left.width*2+36,left.height+70),'#202224');board.paste(left,(0,70));board.paste(right,(left.width+36,70));d=ImageDraw.Draw(board)
d.text((14,20),'BLENDER - ORIGINAL',(230,230,230));d.text((left.width+50,20),'THREE.JS - GPU PAINT',(230,230,230));board.save(out/'stroke-comparison.png')
labels=np.array(Image.open('public/shot/labels.png'))[:,:,0]
report={'resolution':ref.size,'parity':False,'note':'Independent procedural stroke positions differ. Low-pass differences also include material/lighting/shape errors. This is diagnostic, not an almost-perfect-match certification.','layers':{}}
for name,role in [('Background',1),('Red',2),('Black',3),('Shadow',4)]:
 mask=labels==role;row={}
 for radius in [0,8,24]:
  r=np.array(ref.filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)/255;w=np.array(web.filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)/255
  row['rgb_rmse_blur_'+str(radius)]=float(np.sqrt(np.mean((r[mask]-w[mask])**2)))
 report['layers'][name]=row
(out/'visual-comparison.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
