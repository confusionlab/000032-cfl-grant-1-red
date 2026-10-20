"""Unscaled, comparison-only shoulder detail; never a renderer input."""
import argparse, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

p=argparse.ArgumentParser()
p.add_argument('--reference',type=Path,required=True)
p.add_argument('--before',type=Path,required=True)
p.add_argument('--after',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
images=[Image.open(path).convert('RGB') for path in [a.reference,a.before,a.after]]
if any(im.size!=images[0].size for im in images):raise ValueError('Comparison requires equal native resolutions')
box=(500,550,1350,1080);tiles=[im.crop(box) for im in images]
w,h=tiles[0].size;board=Image.new('RGB',(w*3+48,h+48),'#202224');draw=ImageDraw.Draw(board)
for i,(tile,label) in enumerate(zip(tiles,['BLENDER REFERENCE','THREE.JS BEFORE PIGMENT FIX','THREE.JS CORRECTED'])):
    x=i*(w+24);draw.text((x+12,16),label+' / native pixels',fill='white');board.paste(tile,(x,48))
board.save(a.out/'shoulder-before-after.png')
values=[np.asarray(tile,np.float32) for tile in tiles]
r,g,b=np.moveaxis(values[0],2,0);red=(r>g*1.35)&(r>b*1.2)&(r>70)
counts=[]
for im in values:
    white=(im.min(axis=2)>180)&(im.max(axis=2)<im.min(axis=2)*1.25)
    counts.append(int(np.count_nonzero(white&red)))
report={'reference':str(a.reference.resolve()),'before':str(a.before.resolve()),'after':str(a.after.resolve()),'nativeResolution':images[0].size,'detailBox':box,'referenceRedPixels':int(red.sum()),'whitePixelsWhereReferenceIsRed':dict(zip(['reference','before','after'],counts)),'parityAccepted':False}
(a.out/'pigment-fix-comparison.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
