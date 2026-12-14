from pathlib import Path
import argparse,hashlib,json,subprocess
import numpy as np
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('scene',choices=['dance','hug']);p.add_argument('--prune-verified-raw',action='store_true');a=p.parse_args()
root=Path(__file__).resolve().parent;cap=root/'video';scene=a.scene
count=80 if scene=='dance' else 92
manifest=cap/f'{scene}-manifest.json';meta=json.loads(manifest.read_text())
assert meta['status']=='complete' and meta['shots'][0]['id']==scene
movie=cap/f'{scene}.mp4';ffmpeg='/opt/homebrew/bin/ffmpeg';ffprobe='/opt/homebrew/bin/ffprobe'
info=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(movie)]))
s=next(x for x in info['streams'] if x['codec_type']=='video')
assert int(s['nb_read_frames'])==count and (s['width'],s['height'])==(2770,1080) and s['avg_frame_rate']=='6/1'
subprocess.run([ffmpeg,'-v','error','-i',str(movie),'-f','null','-'],check=True)
indices=[0,24,79] if scene=='dance' else [0,21,48,74,91];checks=[]
for n in indices:
    rgb=subprocess.check_output([ffmpeg,'-v','error','-i',str(movie),'-vf',f'select=eq(n\\,{n})','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'])
    decoded=np.frombuffer(rgb,np.uint8).reshape(1080,2770,3)
    rawpath=cap/'rawframes'/scene/f'{n:04d}.rgba';raw=np.fromfile(rawpath,np.uint8).reshape(1080,2770,4)[::-1,:,:3]
    rmse=float(np.sqrt(np.mean((decoded.astype(np.float32)-raw.astype(np.float32))**2)))
    assert rmse<8,(scene,n,rmse)
    dest=root/f'{scene}-decoded-{n:04d}.png';Image.fromarray(decoded).save(dest)
    checks.append({'index':n,'sourceFrame':n+(1 if scene=='dance' else 46),'rmse255':rmse,'decodedPixelsSha256':hashlib.sha256(rgb).hexdigest(),'image':str(dest)})
assert len({c['decodedPixelsSha256'] for c in checks})==len(checks)
rawfiles=sorted((cap/'rawframes'/scene).glob('*.rgba'));assert len(rawfiles)==count
rawhashes=[{'file':f.name,'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in rawfiles]
assert all(x['bytes']==2770*1080*4 for x in rawhashes)
report={'scene':scene,'path':str(movie),'frames':count,'fps':6,'duration':count/6,'resolution':[2770,1080],'sha256':hashlib.sha256(movie.read_bytes()).hexdigest(),'bytes':movie.stat().st_size,'encodedChecks':checks,'rawFrames':rawhashes,'prunedVerifiedTemporaryRaw':a.prune_verified_raw}
(root/f'{scene}-raw-verification.json').write_text(json.dumps(report,indent=2))
if a.prune_verified_raw:
    for f in rawfiles:f.unlink()
print(json.dumps({k:v for k,v in report.items() if k!='rawFrames'},indent=2))
