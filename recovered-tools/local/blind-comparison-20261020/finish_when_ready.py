from pathlib import Path
import json,subprocess,time,sys
root=Path(__file__).resolve().parent;deadline=time.monotonic()+10800;last=-1
while time.monotonic()<deadline:
    try:m=json.loads((root/'native-render-manifest.json').read_text())
    except (FileNotFoundError,json.JSONDecodeError):time.sleep(3);continue
    count=len(m.get('frames',[]))
    if count//10!=last:print('MATCHING_RENDER_PROGRESS',count,'of 172',flush=True);last=count//10
    if m['status']=='complete':break
    time.sleep(5)
else:raise TimeoutError('Native rendering did not finish within three hours')
for script in ['make_comparisons.py','verify_comparisons.py']:
    subprocess.run([sys.executable,str(root/script)],check=True)
print('BOTH_COMPARISONS_READY',flush=True)
