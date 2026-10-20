"""Local-only artifact sink for the actual WebGL oil research demos."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import re,json
root=Path(__file__).resolve().parents[1]/'local/oil-research';root.mkdir(parents=True,exist_ok=True)
class Handler(BaseHTTPRequestHandler):
 def headers_out(self,code=200):
  self.send_response(code);self.send_header('Access-Control-Allow-Origin','http://127.0.0.1:5173');self.send_header('Access-Control-Allow-Methods','POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.end_headers()
 def do_OPTIONS(self):self.headers_out()
 def do_POST(self):
  if self.headers.get('Origin')!='http://127.0.0.1:5173':self.headers_out(403);return
  m=re.fullmatch(r'/(png|json)/([a-zA-Z0-9_.-]+\.(png|json))',self.path)
  if not m:self.headers_out(400);return
  length=int(self.headers.get('Content-Length',0))
  if not 0<length<100_000_000:self.headers_out(413);return
  data=self.rfile.read(length)
  if m[1]=='png' and not data.startswith(b'\x89PNG\r\n\x1a\n'):self.headers_out(400);return
  if m[1]=='json':json.loads(data)
  (root/m[2]).write_bytes(data);print('OIL_ARTIFACT',m[2],len(data),flush=True);self.headers_out()
 def log_message(self,*args):pass
print('OIL_RESEARCH_SINK_READY',root,flush=True);ThreadingHTTPServer(('127.0.0.1',5175),Handler).serve_forever()
