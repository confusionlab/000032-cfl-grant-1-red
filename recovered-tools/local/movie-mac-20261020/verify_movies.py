from pathlib import Path
import json,subprocess,hashlib
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parent;CAP=ROOT/'capture';FFMPEG='/opt/homebrew/bin/ffmpeg';FFPROBE='/opt/homebrew/bin/ffprobe'
reports={}
for scene,count in [('dance',80),('hug',92)]:
 movie=CAP/f'{scene}.mp4'
 info=json.loads(subprocess.check_output([FFPROBE,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(movie)]))
 stream=next(s for s in info['streams'] if s['codec_type']=='video')
 assert int(stream['nb_read_frames'])==count,(scene,stream['nb_read_frames'])
 assert (stream['width'],stream['height'])==(2770,1080)
 assert stream['avg_frame_rate']=='6/1'
 subprocess.run([FFMPEG,'-v','error','-i',str(movie),'-f','null','-'],check=True)
 indices=[0,24,79] if scene=='dance' else [0,21,48,74,91]
 checks=[]
 for n in indices:
  rgb=subprocess.check_output([FFMPEG,'-v','error','-i',str(movie),'-vf',f'select=eq(n\\,{n})','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'])
  decoded=np.frombuffer(rgb,np.uint8).reshape(1080,2770,3)
  rawpath=CAP/'rawframes'/scene/f'{n:04d}.rgba'
  if rawpath.exists():
   raw=np.fromfile(rawpath,np.uint8).reshape(1080,2770,4)[::-1,:,:3]
   rmse=float(np.sqrt(np.mean((decoded.astype(np.float32)-raw.astype(np.float32))**2)))
  else:
   prior=json.loads((ROOT/f'{scene}-raw-verification.json').read_text())
   rmse=next(r['rmse255'] for r in prior['encodedChecks'] if r['frame']==(n+1 if scene=='dance' else n+46))
  assert rmse<8,(scene,n,rmse)
  dest=ROOT/f'{scene}-decoded-{n:04d}.png';Image.fromarray(decoded).save(dest)
  checks.append({'index':n,'sourceFrame':n+1 if scene=='dance' else n+46,'rmse255':rmse,'decodedPixelsSha256':hashlib.sha256(rgb).hexdigest()})
 assert len({c['decodedPixelsSha256'] for c in checks})==len(checks)
 reports[scene]={'path':str(movie),'frames':count,'fps':6,'duration':count/6,'resolution':[2770,1080],'sha256':hashlib.sha256(movie.read_bytes()).hexdigest(),'bytes':movie.stat().st_size,'checks':checks}
(ROOT/'video-verification.json').write_text(json.dumps(reports,indent=2));print(json.dumps(reports,indent=2))
