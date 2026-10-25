"""Run the documented Windows hardware-browser workflow without a UI session.

Uses an isolated Chrome profile and the app's automatic still-capture entrypoint.
Never changes the user's browser settings, Blender file, or installed add-ons.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:5186/camera-review.html')
    parser.add_argument('--chrome', default=r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    parser.add_argument('--timeout', type=int, default=1800)
    parser.add_argument('--require-renderer', default='RTX 5090')
    parser.add_argument('--reverse', action='store_true', help='Verify that cut rendering does not depend on the previous camera')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    origin = urlsplit(args.url)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1' or origin.query:
        raise ValueError('Capture URL must be a loopback HTTP page without query parameters.')
    expected_origin = f'{origin.scheme}://{origin.netloc}'
    source = json.loads((repo / 'public/camera-review/review.json').read_text(encoding='utf-8'))
    expected = {shot['id']: shot for shot in source['shots']}
    run_id = time.strftime('%Y%m%d-%H%M%S') + '-' + str(os.getpid())
    root = repo / 'public/camera-review/runs' / run_id
    root.mkdir(parents=True)
    profile = repo / 'local/camera-review/chrome' / run_id
    profile.mkdir(parents=True)
    finished = threading.Event()
    manifest = {'run': run_id, 'state': 'starting', 'images': {}, 'source': source['source'],
                'samples': 16, 'requiredRenderer': args.require_renderer}
    (root / 'shots.json').write_text(json.dumps(source, indent=2), encoding='utf-8')
    lock = threading.Lock()

    def save():
        (root / 'render.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code=200):
            self.send_response(code)
            self.send_header('Access-Control-Allow-Origin', expected_origin)
            self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()

        def do_OPTIONS(self):
            self.reply(200 if self.headers.get('Origin') == expected_origin else 403)

        def do_POST(self):
            if self.headers.get('Origin') != expected_origin:
                self.reply(403)
                return
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 100_000_000:
                self.reply(413)
                return
            data = self.rfile.read(length)
            with lock:
                if self.path == '/status':
                    status = json.loads(data)
                    if status['state'] not in ('initializing', 'rendering', 'complete', 'error'):
                        self.reply(400)
                        return
                    manifest.update(status)
                    if status.get('gpu'):
                        print('GPU', status['gpu']['renderer'], flush=True)
                    if status['state'] == 'complete':
                        gpu = status.get('gpu', {})
                        matches = args.require_renderer.lower() in gpu.get('renderer', '').lower()
                        if set(manifest['images']) != set(expected) or not gpu.get('hardware') or not matches:
                            manifest.update(state='error', error='Missing stills or verified hardware GPU')
                        else:
                            (repo / 'public/camera-review/latest.json').write_text(json.dumps({'run': run_id}), encoding='utf-8')
                    save()
                    self.reply()
                    if manifest['state'] in ('complete', 'error'):
                        finished.set()
                    return
                name = self.path.removeprefix('/stills/').removesuffix('.png')
                if self.path != f'/stills/{name}.png' or name not in expected:
                    self.reply(404)
                    return
                if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR':
                    self.reply(400)
                    return
                width, height = struct.unpack('>II', data[16:24])
                resolution = expected[name]['resolution']
                if width != 3840 or height != round(3840 * resolution[1] / resolution[0]):
                    self.reply(400)
                    return
                dest = root / f'{name}.png'
                dest.write_bytes(data)
                manifest['images'][name] = {'width': width, 'height': height, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
                save()
                print('STILL_SAVED', name, width, height, flush=True)
                self.reply()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 5177), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    from urllib.parse import quote
    command = [args.chrome, '--headless=new', '--use-angle=d3d11', '--force-high-performance-gpu', '--disable-software-rasterizer',
               '--no-first-run', '--no-default-browser-check', '--disable-background-timer-throttling',
               f'--user-data-dir={profile}', args.url + '?capture=hardware&gpu=' + quote(args.require_renderer) + ('&order=reverse' if args.reverse else '')]
    save()
    print('HARDWARE_CAPTURE', root, flush=True)
    started = time.monotonic()
    with (root / 'chrome.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            while not finished.wait(1):
                if process.poll() is not None:
                    raise RuntimeError(f'Chrome exited early: {process.returncode}; inspect {root / "chrome.log"}')
                if time.monotonic() - started > args.timeout:
                    raise TimeoutError('Hardware still capture timed out')
            if manifest['state'] != 'complete':
                raise RuntimeError(manifest.get('error', 'Capture failed'))
        except Exception as error:
            with lock:
                manifest.update(state='error', error=str(error))
                save()
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
            server.shutdown()
    print('HARDWARE_CAPTURE_COMPLETE', len(manifest['images']), round(time.monotonic() - started, 1), 'seconds', flush=True)


if __name__ == '__main__':
    main()
