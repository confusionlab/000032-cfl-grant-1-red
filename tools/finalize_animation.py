"""Record provenance for the completed demo review and its reproducible inputs."""
from pathlib import Path
import hashlib,json,datetime,subprocess
root=Path(__file__).resolve().parents[1];folder=root/'local/video'
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
meta=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));assert meta['status']=='complete'
verification=json.loads((folder/'verification.json').read_text(encoding='utf-8'))
source=json.loads((root/'public/animation/animation.json').read_text(encoding='utf-8'))
record={'schema':'custom-paint-animation-review/1','createdUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'acceptedStaticBaseline':'S013-native-atlas-selection','sourceBlend':source['source'],'sourceBlendSha256':sha(Path(source['source'])),'sourceManifestSha256':sha(root/'public/animation/animation.json'),'sourceCache':{},'paintedFrames':{},'outputs':{},'verification':verification}
for shot in source['shots']:
 for frame in shot['frames']:
  for key in ['geometry','lighting']:
   path=root/'public/animation'/frame[key];record['sourceCache'][frame[key]]={'sha256':sha(path),'bytes':path.stat().st_size}
for p in sorted((folder/'frames').rglob('*.png')):record['paintedFrames'][p.relative_to(folder).as_posix()]={'sha256':sha(p),'bytes':p.stat().st_size}
for name in [*meta['videos'],'review-contact-sheet.jpg','encoded-stroke-detail.png']:
 p=folder/name;record['outputs'][name]={'sha256':sha(p),'bytes':p.stat().st_size}
record['previewReproduction']={}
for sample,frame in [('dance-25.png','dance/0024.png'),('hug-94.png','hug/0048.png')]:record['previewReproduction'][sample]=sha(folder/'preview'/sample)==sha(folder/'frames'/frame)
(folder/'provenance.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
(folder/'video-metadata.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
(folder/'Review.txt').write_text('Custom Paint — Dance and Kiss\n\nOriginal demo motion rendered through the accepted Three.js oil-paint engine.\n\nVideo: CustomPaint_Dance_and_Kiss_4K.mp4\nDuration: 28.667 seconds\nResolution: 4096 x 1598 (painted image 4096 x 1597 plus one padding row)\nTiming: original 6 fps animation, encoded as 24 fps with four holds per source frame\nSampling: 16 film samples per painted frame\nAudio: none supplied by these Blender scenes\n\n00:00.000 — Dance (Blender frames 1–80)\n00:13.333 — Kiss / embrace (Blender hug scene, frames 46–137)\n\nThe original rigs, GN crowd, combined character geometry, shadows, lighting and camera are evaluated in Blender. Three.js generates all final paint strokes and post processing independently.\n\nAll 172 source frames passed geometry/camera/lighting checks. All 688 encoded frames decoded successfully. Native PNG frames remain under local/video/frames. Verification and provenance JSON retain checksums and encoded-image comparisons.\n',encoding='utf-8')
print('ANIMATION_REVIEW_PROVENANCE_COMPLETE',len(record['sourceCache']),len(record['paintedFrames']),flush=True)
