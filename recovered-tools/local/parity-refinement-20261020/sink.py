from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'captures';ROOT.mkdir(exist_ok=True)
class H(BaseHTTPRequestHandler):
 def do_OPTIONS(self):
  self.send_response(204);self.send_header('Access-Control-Allow-Origin','http://127.0.0.1:5173');self.send_header('Access-Control-Allow-Methods','POST,OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.end_headers()
 def do_POST(self):
  name=Path(self.path).name
  if not name.endswith(('.png','.json','.bin')):self.send_error(400);return
  data=self.rfile.read(int(self.headers['Content-Length']));(ROOT/name).write_bytes(data);self.send_response(200);self.send_header('Access-Control-Allow-Origin','http://127.0.0.1:5173');self.end_headers();print('SAVED',name,len(data),flush=True)
 def log_message(self,*args):pass
ThreadingHTTPServer(('127.0.0.1',5178),H).serve_forever()
