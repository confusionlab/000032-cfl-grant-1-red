"""Comparison-only images and metrics; never consumed by the paint renderer."""
from pathlib import Path
import argparse,json
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
p=argparse.ArgumentParser();p.add_argument('--reference',required=True);p.add_argument('--browser',required=True);p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
ref=Image.open(a.reference).convert('RGB');web=Image.open(a.browser).convert('RGB')
if ref.size!=web.size:raise ValueError('Use the native-resolution PNG export for an unscaled comparison.')
box=(1120,160,2120,960) if 'hug' in a.reference else (1070,230,1570,900)
left=ref.crop(box);right=web.crop(box);board=Image.new('RGB',(left.width*2+32,left.height+56),'#202224');d=ImageDraw.Draw(board);d.text((12,17),'BLENDER REFERENCE / native pixels',fill='white');d.text((left.width+44,17),'THREE.JS PAINT / native pixels',fill='white');board.paste(left,(0,56));board.paste(right,(left.width+32,56));board.save(out/'comparison-crop.png')
report={'reference':str(Path(a.reference).resolve()),'browser':str(Path(a.browser).resolve()),'resolution':ref.size,'parityAccepted':False,'regions':{}}
for name,region in [('frame',(0,0,*ref.size)),('detail',box)]:
 row={}
 for radius in [0,8,24]:
  r=np.asarray(ref.filter(ImageFilter.GaussianBlur(radius)).crop(region),np.float32)/255;w=np.asarray(web.filter(ImageFilter.GaussianBlur(radius)).crop(region),np.float32)/255;row[str(radius)]={'rmse':float(np.sqrt(np.mean((r-w)**2))),'mae':float(np.mean(np.abs(r-w)))}
 report['regions'][name]=row
(out/'comparison.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
