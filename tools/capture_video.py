"""Loopback-only frame sink and deterministic FFmpeg video encoder.

The browser UI renders real Three.js frames and POSTs lossless RGBA (or PNGs) here. This script
does not automate or control a browser. Outputs stay in local/video/.
"""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import json,re,subprocess,threading,argparse,math
import imageio_ffmpeg
parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]/'local/video');parser.add_argument('--port',type=int,default=5174);parser.add_argument('--encode-only',action='store_true');options=parser.parse_args()
root=options.root.resolve();root.mkdir(parents=True,exist_ok=True)
def encode(meta):
 try:
  ffmpeg=imageio_ffmpeg.get_ffmpeg_exe();videos=[]
  for shot in meta['shots']:
   output=root/(shot['id']+'.mp4')
   raw=meta.get('format')=='rgba';width,height=meta.get('width'),meta.get('height');source=root/('rawframes' if raw else 'frames')/shot['id']/('%04d.rgba' if raw else '%04d.png')
   if raw:
    if not isinstance(width,int) or not isinstance(height,int) or width<=0 or height<=0 or not width*height<=32*1024*1024:raise ValueError('Invalid raw frame dimensions')
    for i in range(shot['frames']):
     if (source.parent/f'{i:04d}.rgba').stat().st_size!=width*height*4:raise ValueError('Raw frame dimensions do not match the capture')
   cmd=[ffmpeg,'-y']+(['-f','image2','-c:v','rawvideo','-pixel_format','rgba','-video_size',f'{width}x{height}'] if raw else [])+['-framerate',str(shot['fps']),'-start_number','0','-i',str(source),'-frames:v',str(shot['frames']),'-vf',('vflip,' if raw else '')+'pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=out_color_matrix=bt709:out_range=tv','-r',str(shot['fps']),'-c:v','libx264','-crf','14','-preset','slow','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-movflags','+faststart',str(output)]
   with (root/(shot['id']+'-encode.log')).open('w',encoding='utf-8') as log:subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
   videos.append(output)
  concat=root/'concat.txt';concat.write_text(''.join("file '"+v.as_posix()+"'\n" for v in videos),encoding='utf-8')
  name=meta.get('name','CustomPaint_Dance_and_Kiss_4K.mp4')
  if not re.fullmatch(r'[A-Za-z0-9_-]+\.mp4',name):raise ValueError('Invalid video name')
  subprocess.run([ffmpeg,'-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(root/name)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  meta['status']='complete';meta['videos']=[v.name for v in videos]+[name];meta['colorMatrix']='BT.709';print('VIDEO_COMPLETE',flush=True)
 except Exception as e:meta['status']='failed';meta['error']=str(e);print('VIDEO_FAILED',str(e),flush=True)
 (root/'manifest.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
class Handler(BaseHTTPRequestHandler):
 def headers_out(self,code=200):
  self.send_response(code);origin=self.headers.get('Origin','http://127.0.0.1:5173');self.send_header('Access-Control-Allow-Origin',origin if origin in ['http://127.0.0.1:5173','http://localhost:5173'] else 'null');self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.end_headers()
 def do_OPTIONS(self):self.headers_out()
 def do_GET(self):
  if self.path=='/status':
   meta=root/'manifest.json';self.headers_out();self.wfile.write(meta.read_bytes() if meta.exists() else b'{"status":"ready"}');return
  if re.fullmatch(r'/videos/[A-Za-z0-9_-]+\.mp4',self.path):
   path=root/self.path.rsplit('/',1)[1]
   if not path.is_file():self.headers_out(404);return
   self.send_response(200);self.send_header('Content-Type','video/mp4');self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Access-Control-Allow-Origin','*');self.end_headers()
   with path.open('rb') as file:
    while chunk:=file.read(1024*1024):self.wfile.write(chunk)
   return
  self.headers_out(404)
 def do_POST(self):
  if self.headers.get('Origin') not in ['http://127.0.0.1:5173','http://localhost:5173']:self.headers_out(403);return
  length=int(self.headers.get('Content-Length',0))
  if not 0<length<100_000_000:self.headers_out(413);return
  if self.path=='/finish':
   meta=json.loads(self.rfile.read(length))
   if not isinstance(meta.get('shots'),list) or not 1<=len(meta['shots'])<=32 or any(not isinstance(s.get('id'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',s['id']) or not isinstance(s.get('fps'),(float,int)) or not math.isfinite(s['fps']) or not 0<s['fps']<=240 or not isinstance(s.get('frames'),int) or not 0<s['frames']<=10000 for s in meta['shots']):self.headers_out(400);return
   meta['status']='encoding';(root/'manifest.json').write_text(json.dumps(meta,indent=2),encoding='utf-8');threading.Thread(target=encode,args=(meta,),daemon=True).start();self.headers_out();return
  raw=bool(re.fullmatch(r'/rawframes/[A-Za-z0-9_-]{1,64}/\d{4}\.rgba',self.path))
  if not raw and not re.fullmatch(r'/(frames/[A-Za-z0-9_-]{1,64}/\d{4}|preview/[A-Za-z0-9_-]{1,64}-\d+)\.png',self.path):self.headers_out(400);return
  path=root/self.path.lstrip('/');path.parent.mkdir(parents=True,exist_ok=True);data=self.rfile.read(length)
  if raw and len(data)%4 or not raw and not data.startswith(b'\x89PNG\r\n\x1a\n'):self.headers_out(400);return
  path.write_bytes(data);print('FRAME_SAVED',self.path,len(data),flush=True);self.headers_out()
 def log_message(self,*args):pass
if __name__=='__main__':
 import sys
 if options.encode_only:encode(json.loads((root/'manifest.json').read_text(encoding='utf-8')))
 else:
  print(f'FRAME_SINK_READY http://127.0.0.1:{options.port}',root,flush=True)
  ThreadingHTTPServer(('127.0.0.1',options.port),Handler).serve_forever()
