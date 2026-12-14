from pathlib import Path
import hashlib, json, subprocess

ROOT = Path(__file__).resolve().parent
CAP = ROOT / 'capture'
report = json.loads((ROOT / 'video-verification.json').read_text())
raws = []
for path in sorted((CAP / 'rawframes' / 'hug').glob('*.rgba')):
    raws.append({'path': str(path), 'bytes': path.stat().st_size,
                 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
assert len(raws) == 92
(ROOT / 'hug-raw-verification.json').write_text(json.dumps({
    'frames': raws,
    'encodedChecks': [{'frame': row['sourceFrame'], 'rmse255': row['rmse255']}
                      for row in report['hug']['checks']]
}, indent=2))
playlist = ROOT / 'concat.txt'
playlist.write_text(''.join(f"file '{CAP / (scene + '.mp4')}'\n" for scene in ['dance', 'hug']))
movie = ROOT / 'CFL_Red_Dance_and_Hug_ThreeJS.mp4'
subprocess.run(['/opt/homebrew/bin/ffmpeg', '-hide_banner', '-loglevel', 'error',
                '-y', '-f', 'concat', '-safe', '0', '-i', str(playlist),
                '-c', 'copy', '-movflags', '+faststart', str(movie)], check=True)
info = json.loads(subprocess.check_output([
    '/opt/homebrew/bin/ffprobe', '-v', 'error', '-count_frames',
    '-show_streams', '-show_format', '-of', 'json', str(movie)]))
stream = next(s for s in info['streams'] if s['codec_type'] == 'video')
assert int(stream['nb_read_frames']) == 172
assert (stream['width'], stream['height']) == (2770, 1080)
assert stream['avg_frame_rate'] == '6/1'
assert abs(float(info['format']['duration']) - 172 / 6) < .01
subprocess.run(['/opt/homebrew/bin/ffmpeg', '-v', 'error', '-i', str(movie),
                '-f', 'null', '-'], check=True)
report['combined'] = {
    'path': str(movie), 'frames': 172, 'fps': 6, 'duration': 172 / 6,
    'resolution': [2770, 1080], 'audio': False,
    'bytes': movie.stat().st_size,
    'sha256': hashlib.sha256(movie.read_bytes()).hexdigest(),
    'sourceCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'captureSamples': 16, 'renderer': 'Three.js',
    'sources': ['Original Dance frames 1-80', 'Original Hug frames 46-137'],
    'verification': 'Complete decode; 172 frames; original timing; individual decoded frames checked against captured raw pixels.',
}
(ROOT / 'video-verification.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report['combined'], indent=2))
