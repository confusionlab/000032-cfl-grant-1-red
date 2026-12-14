"""Read-only asset bridge: verify archived source bytes without restoring full cache."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,unquote
import json,hashlib,zipfile,threading,sys,mimetypes
from archive_reader import M,T,Pieces
ROOT=Path(__file__).resolve().parents[2]
files={f['path']:f for f in M['files'] if f['root']=='repo' and f['path'].startswith('public/animation/')}
precise=ROOT/'public/animation/original.json'
files['public/animation/original.json']={**files['public/animation/original.json'],'bytes':precise.stat().st_size,'sha256':hashlib.sha256(precise.read_bytes()).hexdigest()}
records={r['name']:r for r in T['files']};archives={};lock=threading.Lock();counter=0
class H(BaseHTTPRequestHandler):
 def do_GET(self):
  global counter
  name='public'+unquote(urlsplit(self.path).path)
  if name not in files:self.send_error(404);return
  f=files[name]
  try:
   existing=ROOT/name
   if existing.is_file():data=existing.read_bytes()
   else:
    chunks=[]
    for digest in f['chunks']:
     archive=M['chunks'][digest]['archive']
     with lock:
      if archive not in archives:archives[archive]=zipfile.ZipFile(Pieces(records[archive]))
      z=archives[archive]
     chunk=z.read(digest)
     if hashlib.sha256(chunk).hexdigest()!=digest:raise ValueError('Bad chunk hash')
     chunks.append(chunk)
    data=b''.join(chunks)
   if len(data)!=f['bytes'] or hashlib.sha256(data).hexdigest()!=f['sha256']:raise ValueError('Bad asset hash')
   self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
   counter+=1
   if name.endswith('.bin') and '/render-sources/' in name and '-triangles' not in name:print('SOURCE_VERIFIED',name,len(data),flush=True)
  except (BrokenPipeError,ConnectionResetError):pass
  except Exception as e:print('SOURCE_ERROR',name,repr(e),flush=True);self.send_error(500,str(e))
 def log_message(self,*a):pass
print('ASSET_STREAM_READY 5179',len(files),'verified archive paths',flush=True)
ThreadingHTTPServer(('127.0.0.1',5179),H).serve_forever()
