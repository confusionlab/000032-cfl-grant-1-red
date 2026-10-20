"""Package verified original-demo motion and native comparison artifacts.

This reads completed Studio captures; it never renders with native references.
"""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
work=root/'local/original-demo'
def read(path):return json.loads(path.read_text())
def run(script,*args):subprocess.run([sys.executable,str(root/'tools'/script),*map(str,args)],cwd=root,check=True)
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

if 'built in' not in (work/'build-latest.log').read_text(encoding='utf-8'):raise ValueError('A successful build log is required')
tests=(work/'test-latest.log').read_text(encoding='utf-8')
if 'pass 32' not in tests or 'fail 0' not in tests:raise ValueError('The32-test verification log is required')

capture=read(work/'video/manifest.json')
if capture.get('status')!='complete' or capture['shots'][0]['id']!='hug' or capture['shots'][0]['frames']!=92:
    raise ValueError('Wait for the complete 92-frame Kiss capture')
shutil.copy2(work/'video/manifest.json',work/'kiss-stable-pigment-video-manifest.json')
run('verify_original_video.py','--manifest',work/'video/manifest.json','--out',work/'kiss-stable-pigment-video-qa')
for frame in [67,94,120,137]:
    run('compare_original_frames.py','--reference',work/f'references/hug-{frame:04d}-sphere.png','--browser',work/f'kiss-stable-pigment-video-qa/hug-{frame:04d}-video.png','--output',work/f'kiss-stable-pigment-video-qa/frame{frame}-comparison')

clips={key:read(work/f'{key}-stable-pigment-video-qa/video-verification.json') for key in ['dance','kiss']}
for key,expected in [('dance',80),('kiss',92)]:
    clip=clips[key]
    if clip['frameCount']!=expected or clip['fps']!=6 or clip['size']!=[2770,1080]:raise ValueError('Unexpected encoded motion')
    if not clip['inputProvenance']['actualRenderGeometry'] or not clip['inputProvenance']['transmissionLighting']:raise ValueError('Superseded capture inputs')
    clip['sha256']=digest(Path(clip['video']))
manifest=read(root/'public/animation/original.json')
if manifest.get('geometryEvaluationContext')!='actual-render-depsgraph':raise ValueError('Superseded source cache')
report={
    'status':'ready for artistic review','parityAccepted':False,
    'stillResolution':[2770,1080],'stillSamples':64,'clips':clips,
    'source':{'geometryContext':manifest['geometryEvaluationContext'],'frames':sum(len(s['frames']) for s in manifest['shots']),'manifestSha256':hashlib.sha256((root/'public/animation/original.json').read_bytes()).hexdigest()},
    'sphere':read(work/'sphere-final-verification.json'),
    'batching':read(work/'batch512-regression.json'),
    'shoulderFix':read(work/'pigment-fix-review/pigment-fix-comparison.json'),
    'comparisons':{key:read(work/f'{key}-stable-pigment-comparison/comparison.json') for key in ['dance','kiss']},
    'validation':{'build':'passed','testsPassed':32,'timelineEnterAndPoseReferences':'verified in Chrome'},
    'limitations':['Individual stroke and pigment patches still differ from Blender.','Pigment transport uses the stable high-IOR source-anchor limit, not a complete EEVEE refraction port.'],
    'driveReviewFolder':'https://drive.google.com/drive/folders/1KQ_DFHfOoxBr5JVXJCBCdcGCZ3Z8T7oN'
}
(work/'review-verification.json').write_text(json.dumps(report,indent=2))
extras=[work/'kiss-stable-pigment-native.png',work/'review-verification.json',work/'sphere-final-verification.json',work/'batch512-regression.json',root/'public/animation/original.json',work/'pigment-fix-review/shoulder-before-after.png']
for key in ['dance','kiss']:
    dest=work/f'{key}-native-comparison-crop.png'
    shutil.copy2(work/f'{key}-stable-pigment-comparison/comparison-crop.png',dest)
    extras.extend([dest,Path(clips[key]['video']),work/f'{key}-stable-pigment-video-manifest.json'])
args=['original-demo-motion-review','--note','Original demo motion review: actual render-graph geometry, nearest contour refinement and stable high-IOR pigment mapping. Both complete native-resolution clips decoded and verified. Sphere affects color only; 512-stroke batching is pixel-identical to128. Build and32 checks pass. Individual brush/color differences remain; artistic parity is not automatically accepted.','--render',work/'dance-stable-pigment-native.png','--no-comparison']
for path in extras:args.extend(['--extra',path])
run('snapshot.py',*args)
print('ORIGINAL_MOTION_REVIEW_PACKAGED',flush=True)
