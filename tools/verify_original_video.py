"""Decode Studio's actual encoded video and save full-resolution spot checks."""
import argparse, hashlib, json
from pathlib import Path
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
a=p.parse_args();capture=json.loads(a.manifest.read_text());a.out.mkdir(parents=True,exist_ok=True)
if capture.get('status')!='complete':raise ValueError('The clip is not complete')
shot=capture['shots'][0];movie=a.manifest.parent/capture['name']
inputs=capture.get('inputs',[])
if inputs:
    if len(inputs)!=shot['frames']:raise ValueError('Capture input provenance is incomplete')
    if any(row['frame']!=shot['frameRange'][0]+i for i,row in enumerate(inputs)):raise ValueError('Captured input poses are out of order')
    if any(not row['geometry'].startswith('render-sources/') or not row['topology'].startswith('render-topology/') for row in inputs):raise ValueError('Clip used superseded viewport source geometry')
    if any(not row['lighting'].startswith('original-transmission/') for row in inputs):raise ValueError('Clip used camera-only lighting for pigment')
indices=([0,24,79] if shot['id']=='dance' else [0,21,48,74,91])
frames=imageio_ffmpeg.read_frames(str(movie),pix_fmt='rgb24');meta=next(frames)
width,height=meta['size'];expected=(capture['width'],capture['height'])
if (width,height)!=expected:raise ValueError('Encoded dimensions differ from the captured dimensions')
if abs(meta['fps']-shot['fps'])>1e-6:raise ValueError('Encoded frame rate differs from source timing')
checks=[];red_counts=[];count=0
for index,raw in enumerate(frames):
    pixels=np.frombuffer(raw,np.uint8).reshape(height,width,3)
    if shot['id']=='dance':
        rgb=pixels.astype(np.float32);red_counts.append(int(np.count_nonzero((rgb[:,:,0]>rgb[:,:,1]*1.35)&(rgb[:,:,0]>rgb[:,:,2]*1.2)&(rgb[:,:,0]>40))))
    if index in indices:
        source_frame=shot['frameRange'][0]+index
        dest=a.out/f'{shot["id"]}-{source_frame:04d}-video.png';Image.fromarray(pixels).save(dest)
        checks.append({'sourceFrame':source_frame,'path':str(dest.resolve()),'sha256':hashlib.sha256(raw).hexdigest(),'standardDeviation':float(pixels.std())})
    count+=1
if count!=shot['frames']:raise ValueError(f'Expected {shot["frames"]} frames, decoded {count}')
if len({c['sha256'] for c in checks})!=len(checks):raise ValueError('Representative poses are unexpectedly identical')
report={'video':str(movie.resolve()),'size':[width,height],'fps':meta['fps'],'frameCount':count,'duration':count/meta['fps'],'captureSamples':capture['samples'],'transport':capture.get('format','png'),'sphereEnabled':capture.get('pigmentEnabled'),'checks':checks}
report['inputProvenance']={'appearance':capture.get('appearance'),'frames':len(inputs),'actualRenderGeometry':bool(inputs),'transmissionLighting':bool(inputs)}
if red_counts:report['danceRedCoverage']={'min':min(red_counts),'max':max(red_counts),'frame2':red_counts[1],'frame56':red_counts[55]}
(a.out/'video-verification.json').write_text(json.dumps(report,indent=2))
thumb_width=960;thumb_height=round(thumb_width*height/width)
board=Image.new('RGB',(thumb_width, len(checks)*(thumb_height+32)), '#202224');draw=ImageDraw.Draw(board)
for i,c in enumerate(checks):
    draw.text((12,i*(thumb_height+32)+9),f'{shot["label"]} / source frame {c["sourceFrame"]}',fill='white')
    board.paste(Image.open(c['path']).resize((thumb_width,thumb_height),Image.Resampling.LANCZOS),(0,i*(thumb_height+32)+32))
board.save(a.out/'motion-contact-sheet.png');print(json.dumps(report,indent=2))
