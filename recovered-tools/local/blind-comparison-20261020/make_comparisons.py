from pathlib import Path
import secrets,json,subprocess,hashlib
from PIL import Image
root=Path(__file__).resolve().parent;repo=root.parent.parent
ffmpeg='/opt/homebrew/bin/ffmpeg';ffprobe='/opt/homebrew/bin/ffprobe'
source=repo/'local/parity-refinement-20261020/video'
manifest=json.loads((root/'drive-render-manifest.json').read_text())
assert manifest['status']=='complete' and len(manifest['frames'])==112
expected=[('dance',f) for f in range(1,81,4)]+[('hug',f) for f in range(46,138)]
assert [(f['scene'],f['frame']) for f in manifest['frames']]==expected
for frame in manifest['frames']:
    assert frame.get('existingDriveRender') is True
    p=Path(frame['path']);assert hashlib.sha256(p.read_bytes()).hexdigest()==frame['sha256']
    with Image.open(p) as image:assert image.size==(2770,1080)
# Match the Three.js movie's first-generation delivery settings before stacking.
for scene,first,count in [('dance',1,80),('hug',46,92)]:
    movie=root/f'blender-comparison-{scene}.mp4'
    nativeInput=(['-framerate','3/2','-pattern_type','glob','-i',str(root/'drive-blender-frames'/scene/'*.png')] if scene=='dance' else ['-framerate','6','-start_number',str(first),'-i',str(root/'drive-blender-frames'/scene/'%04d.png')])
    subprocess.run([ffmpeg,'-v','error','-y',*nativeInput,'-frames:v',str(count),'-vf','fps=6,tpad=stop_mode=clone:stop_duration=1,scale=out_color_matrix=bt709:out_range=tv','-r','6','-c:v','libx264','-crf','14','-preset','slow','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-movflags','+faststart',str(movie)],check=True)
    print('NATIVE_COMPARISON_ENCODED',scene,count,flush=True)
keypath=root/'answer-key.json'
if keypath.exists():key=json.loads(keypath.read_text())
else:
    bit=secrets.randbits(1)
    key={'dance':{'top':'Blender' if bit else 'Three.js','bottom':'Three.js' if bit else 'Blender'},'hug':{'top':'Three.js' if bit else 'Blender','bottom':'Blender' if bit else 'Three.js'}}
    keypath.write_text(json.dumps(key,indent=2))
inputs=[]
for scene in ['dance','hug']:
    inputs += ['-i',str(source/f'{scene}.mp4'),'-i',str(root/f'blender-comparison-{scene}.mp4')]
filters=[];font='/System/Library/Fonts/Supplemental/Arial.ttf'
for i,scene in enumerate(['dance','hug']):
    first=i*2;js=f'{first}:v';native=f'{first+1}:v'
    if scene=='dance':
        filters.append(f'[{js}]select=not(mod(n\\,4)),setpts=N*4/(6*TB),fps=6,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=80[jsDance]')
        js='jsDance'
    top=native if key[scene]['top']=='Blender' else js;bottom=js if key[scene]['top']=='Blender' else native
    filters += [f'[{top}]setpts=PTS-STARTPTS,pad=iw:ih+4:0:0:color=0x242424[t{i}]',f'[{bottom}]setpts=PTS-STARTPTS[b{i}]',f'[t{i}][b{i}]vstack=inputs=2,split=2[blind{i}][label{i}]']
    tags=','.join(f"drawtext=fontfile={font}:text='{key[scene][place]}':fontcolor=white:fontsize=46:box=1:boxcolor=black@0.72:boxborderw=12:x=32:y={24 if place=='top' else 1108}" for place in ['top','bottom'])
    filters.append(f'[label{i}]{tags}[labeled{i}]')
filters += ['[blind0][blind1]concat=n=2:v=1:a=0[outBlind]','[labeled0][labeled1]concat=n=2:v=1:a=0[outLabeled]']
outputs=[]
for name,mapname in [('Comparison_Blind.mp4','outBlind'),('Comparison_Labeled.mp4','outLabeled')]:
    outputs += ['-map',f'[{mapname}]','-an','-frames:v','172','-r','6','-c:v','libx264','-preset','slow','-crf','14','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-map_metadata','-1','-metadata','title=Top and bottom comparison','-movflags','+faststart',str(root/name)]
subprocess.run([ffmpeg,'-v','error','-y',*inputs,'-filter_complex',';'.join(filters),*outputs],check=True)
print('COMPARISON_VIDEOS_ENCODED',flush=True)
