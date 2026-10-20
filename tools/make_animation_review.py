"""Publish the completed local video into the local app's private review page."""
from pathlib import Path
import argparse,shutil,json,html
from PIL import Image
root=Path(__file__).resolve().parents[1];source=root/'local/video';dest=root/'public/review';dest.mkdir(exist_ok=True)
p=argparse.ArgumentParser();p.add_argument('--drive-video',required=True);p.add_argument('--drive-folder',required=True);a=p.parse_args()
meta=json.loads((source/'manifest.json').read_text(encoding='utf-8'));assert meta['status']=='complete'
for name in meta['videos']+['encoded-stroke-detail.png','review-contact-sheet.jpg']:shutil.copy2(source/name,dest/name)
Image.open(source/'frames/hug/0048.png').convert('RGB').save(dest/'poster.jpg',quality=95)
page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Custom Paint — Dance and Kiss review</title><style>
*{box-sizing:border-box}body{margin:0;background:#15181b;color:#eae5dc;font:16px system-ui,sans-serif}main{max-width:1440px;margin:auto;padding:30px}header{display:flex;align-items:center;gap:18px;flex-wrap:wrap;margin-bottom:22px}h1{font-size:23px;margin:0;font-weight:600}.badge{font-size:13px;color:#c5b18a;border:1px solid #5c5344;padding:5px 9px;border-radius:5px}a{color:#dbc39c;text-decoration:none}a:hover{text-decoration:underline}.links{display:flex;gap:24px;margin:20px 0;flex-wrap:wrap}video{display:block;width:100%;background:#090b0c;aspect-ratio:4096/1598;border:1px solid #353a3e;border-radius:8px}p{color:#aeb5bb;line-height:1.6}.detail{display:block;max-width:100%;height:auto;border-radius:6px;margin-top:20px}summary{cursor:pointer;color:#dbc39c}details{margin-top:30px}</style></head><body><main><header><h1>Custom Paint · Dance and Kiss</h1><span class="badge">4K · 28.67 seconds</span><span style="margin-left:auto"><a href="/">Open paint studio</a></span></header>
<video controls preload="metadata" poster="poster.jpg" src="CustomPaint_Dance_and_Kiss_4K.mp4" aria-label="Dance and Kiss painted animation"></video>
<p>Original Blender demo motion · Three.js oil-paint rendering · 4096 × 1598<br>Dance 00:00–00:13.33 · Kiss / embrace 00:13.33–00:28.67. The original 6 fps timing is preserved in the 24 fps video.</p>
<nav class="links"><a href="DRIVE_VIDEO" target="_blank" rel="noreferrer">Watch on Google Drive ↗</a><a href="DRIVE_FOLDER" target="_blank" rel="noreferrer">Review snapshots ↗</a><a href="CustomPaint_Dance_and_Kiss_4K.mp4" download>Download 4K MP4</a><a href="dance.mp4">Dance clip</a><a href="hug.mp4">Kiss clip</a></nav>
<details><summary>Inspect encoded video strokes at native pixels</summary><img class="detail" src="encoded-stroke-detail.png" alt="Native-pixel crop decoded from the final video showing Red and Black oil-paint texture"></details>
</main></body></html>'''
page=page.replace('DRIVE_VIDEO',html.escape(a.drive_video,quote=True)).replace('DRIVE_FOLDER',html.escape(a.drive_folder,quote=True));(dest/'index.html').write_text(page,encoding='utf-8');print('LOCAL_REVIEW_READY http://127.0.0.1:5173/review/index.html')
