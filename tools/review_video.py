"""Decode and check the actual encoded animation, then make a review sheet."""
from pathlib import Path
import json,re,subprocess
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import imageio_ffmpeg
root=Path(__file__).resolve().parents[1];folder=root/'local/video';ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
meta=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));assert meta['status']=='complete'
video=folder/'CustomPaint_Dance_and_Kiss_4K.mp4'
proc=subprocess.run([ffmpeg,'-v','error','-i',str(video),'-map','0:v:0','-f','null','-','-progress','pipe:1','-nostats'],capture_output=True,text=True,check=True)
count=int(re.findall(r'^frame=(\d+)',proc.stdout,re.M)[-1]);expected=sum(s['frames']*4 for s in meta['shots']);assert count==expected,(count,expected)
selections=[(0,'dance',0),(39,'dance',39),(79,'dance',79),(80,'hug',0),(128,'hug',48),(171,'hug',91)]
decoded=folder/'decoded';decoded.mkdir(exist_ok=True)
expression='+'.join(f'eq(n\\,{n*4})' for n,_,_ in selections)
subprocess.run([ffmpeg,'-y','-v','error','-i',str(video),'-vf','select='+expression,'-fps_mode','vfr',str(decoded/'%02d.png')],check=True)
files=sorted(decoded.glob('*.png'));assert len(files)==len(selections),(len(files),len(selections))
sheet=Image.new('RGB',(1920,1260),(24,27,30));draw=ImageDraw.Draw(sheet);report={'decodedFrames':count,'expectedFrames':expected,'dimensions':[4096,1598],'encodedFps':24,'authoredFps':6,'durationSeconds':count/24,'checks':[]}
try:font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',22)
except OSError:font=ImageFont.load_default()
for i,((n,shot,local),file) in enumerate(zip(selections,files)):
 image=Image.open(file).convert('RGB');assert image.size==(4096,1598)
 original=Image.open(folder/'frames'/shot/f'{local:04d}.png').convert('RGB');a=np.array(image.crop((0,0,original.width,original.height)),np.float32);b=np.array(original,np.float32)
 rmse=float(np.sqrt(np.mean((a-b)**2)));assert rmse<8,(shot,local,rmse)
 x=(i%2)*960;y=(i//2)*420;image.thumbnail((950,370));sheet.paste(image,(x,y+40));draw.text((x+12,y+5),f'{"Dance" if shot=="dance" else "Kiss"} · {n/6:.2f} s',font=font,fill=(232,228,219))
 report['checks'].append({'timelineFrame':n,'shot':shot,'localFrame':local,'rmse8bit':rmse})
sheet.save(folder/'review-contact-sheet.jpg',quality=95)
Image.open(files[4]).crop((1300,200,2900,1200)).save(folder/'encoded-stroke-detail.png')
(folder/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
