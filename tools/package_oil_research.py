"""Package actual WebGL research renders. No synthetic/reference paint pixels.

Run after Export research set / Export interaction video in oil-lab.html.
Pillow only lays out the renderer's outputs and makes explicitly labeled crops.
"""
from pathlib import Path
import json, shutil, hashlib, subprocess
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'local/oil-research'
OUT=ROOT/'public/oil-research'
OUT.mkdir(exist_ok=True)
FONT='C:/Windows/Fonts/segoeui.ttf'
labels=['Control — independent color','A — spectral pigment mixing','B — brush pickup / drag','C — viscous impasto']
descriptions=['No pickup; later strokes overwrite the color below.',
              'Mixes pigment concentrations where strokes meet.',
              'Carries underlying wet colors along the new stroke.',
              'Also transports paint volume under pressure.']
data=json.loads((WORK/'comparison.json').read_text())
checks=json.loads((WORK/'material-checks.json').read_text())
for item in data['results']:
    src=WORK/item['name'];shutil.copy2(src,OUT/src.name)
for name in ['comparison.json','material-checks.json']:
    shutil.copy2(WORK/name,OUT/name)

def text(draw,xy,value,size=28,color='#e6ded0'):
    draw.text(xy,value,font=ImageFont.truetype(FONT,size),fill=color)

def board(study):
    panel_w=1000
    images=[Image.open(WORK/f'{study}-m{m}.png').convert('RGB') for m in range(4)]
    panel_h=round(images[0].height*panel_w/images[0].width)
    out=Image.new('RGB',(panel_w*2,(panel_h+82)*2+66),'#171c20');d=ImageDraw.Draw(out)
    text(d,(26,14),'CUSTOM PAINT / OIL RESEARCH — '+study.upper(),30)
    for m,im in enumerate(images):
        x=(m%2)*panel_w;y=66+(m//2)*(panel_h+82)
        text(d,(x+20,y+8),labels[m],27)
        text(d,(x+20,y+43),descriptions[m],18,'#b6bdc2')
        out.paste(im.resize((panel_w,panel_h),Image.Resampling.LANCZOS),(x,y+82))
    out.save(OUT/f'{study}-comparison.png')

for study in ['wet','dry','portrait']:board(study)
# 100% pixels: the four crops have no resizing, sharpening, or post effects.
crop=(650,650,1350,1150)
out=Image.new('RGB',(1400,1166),'#171c20');d=ImageDraw.Draw(out)
text(d,(22,12),'WET CROSSING — NATIVE PIXELS (NO UPSCALING)',26)
for m in range(4):
    x=(m%2)*700;y=66+(m//2)*550
    text(d,(x+18,y+8),labels[m],24)
    out.paste(Image.open(WORK/f'wet-m{m}.png').convert('RGB').crop(crop),(x,y+50))
out.save(OUT/'native-crossing-detail.png')

movie=WORK/'movie.json'
if movie.exists():
    meta=json.loads(movie.read_text());pw,ph=meta['width'],meta['height']
    w=pw*2;cell_h=ph+66;h=(66+cell_h*2+1)//2*2
    args=[imageio_ffmpeg.get_ffmpeg_exe(),'-y','-f','rawvideo','-pix_fmt','rgb24',
          '-s',f'{w}x{h}','-r',str(meta['fps']),'-i','-',
          '-vf','scale=out_color_matrix=bt709','-c:v','libx264','-preset','medium',
          '-crf','14','-pix_fmt','yuv420p','-color_primaries','bt709',
          '-color_trc','bt709','-colorspace','bt709','-movflags','+faststart',
          str(OUT/'oil-interaction-comparison.mp4')]
    p=subprocess.Popen(args,stdin=subprocess.PIPE,stderr=open(WORK/'encode.log','w'))
    for f in range(meta['frames']):
        im=Image.new('RGB',(w,h),'#171c20');d=ImageDraw.Draw(im)
        phase='1 / Yellow crosses wet blue' if f/meta['fps']<3.1 else '2 / Fresh strokes and pigment carry' if f/meta['fps']<4.3 else '3 / Same paint surface, moving light'
        text(d,(26,12),'CUSTOM PAINT — '+phase,28)
        for m in range(4):
            x=(m%2)*pw;y=66+(m//2)*cell_h
            text(d,(x+22,y+9),labels[m],29)
            im.paste(Image.open(WORK/f'movie-m{m}-{f:04d}.png').convert('RGB'),(x,y+66))
        p.stdin.write(im.tobytes())
        if f==meta['frames']-1:im.save(OUT/'video-poster.png')
    p.stdin.close()
    if p.wait()!=0:raise RuntimeError('Video encoding failed. See encode.log')
    reader=imageio_ffmpeg.read_frames(str(OUT/'oil-interaction-comparison.mp4'),pix_fmt='rgb24')
    decoded=next(reader);count=sum(1 for _ in reader)
    if count!=meta['frames'] or tuple(decoded['size'])!=(w,h):raise RuntimeError('Encoded video validation failed')
    (WORK/'video-verification.json').write_text(json.dumps({'decodedFrames':count,'width':w,'height':h,'fps':decoded['fps'],'duration':decoded['duration'],'sourceFramesPerMethod':meta['frames'],'compositeOnly':True},indent=2))
    shutil.copy2(WORK/'video-verification.json',OUT/'video-verification.json')

rows=''.join(f"<tr><td>{labels[m]}</td><td>{next(v['stats']['wallMs']+v['stats']['exportMs'] for v in data['results'] if v['study']=='wet' and v['method']==m)} ms</td><td>{next(v['stats']['wallMs']+v['stats']['exportMs'] for v in data['results'] if v['study']=='portrait' and v['method']==m)} ms</td></tr>" for m in range(4))
checkrows=''.join(f"<li>{'PASS' if c['pass'] else 'FAIL'} — {c['name']}"+(f" ({c['error']*100:.3f}% error)" if 'error'in c else '')+'</li>' for c in checks['checks'])
sources='''<ul><li><a href="https://tuurstuyck.github.io/assets/oilpaint_low_res.pdf">Stuyck et al. — Real-Time Oil Painting on Mobile Hardware</a>: shared wet surface, brush pickup and pressure-dependent mixing informed this experiment.</li><li><a href="https://www.zhilichen.com/research/wet_brush/2015-WB.pdf">Chen et al. — Wetbrush</a>: bristle-level 3D simulation is a higher-cost alternative; not implemented here.</li><li><a href="https://github.com/rvanwijnen/spectral.js">Spectral.js</a>: MIT-licensed spectral basis / color matching data. Compressed here to 12 bands, with attribution retained.</li><li><a href="https://www.nationalgallery.org.uk/paintings/glossary/impasto">National Gallery — Impasto</a>: material relief and the way it catches light are a separate target from color mixing.</li></ul>'''
gallery=''
for study,title in [('wet','Wet pigment interactions'),('dry','Identical strokes over dried underpainting'),('portrait','Red: original S013 paths on a shared paint surface')]:
    gallery+=f'<section><h2>{title}</h2><a href="{study}-comparison.png"><img src="{study}-comparison.png" alt="Four {study} methods"></a><div class="links">'+''.join(f'<a href="{study}-m{m}.png">{labels[m]} · native PNG</a>' for m in range(4))+'</div></section>'
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Custom Paint — Oil research review</title><style>
*{box-sizing:border-box}body{margin:0;background:#171c20;color:#e7e0d4;font:17px/1.65 system-ui}main{max-width:1240px;margin:auto;padding:40px 28px}h1{font-size:42px;line-height:1.15}h2{margin-top:45px}a{color:#d8b77f}img,video{width:100%;display:block;border-radius:5px}p{max-width:960px;color:#bbc2c6}.lead{font-size:23px;color:#e7dfcf}.links{display:flex;flex-wrap:wrap;gap:10px 25px;margin:14px 0}.tag{color:#c2a16d;letter-spacing:.12em;font-size:13px}table{border-collapse:collapse;width:100%}td,th{text-align:left;border-bottom:1px solid #45494a;padding:12px}.note{padding:18px;background:#262c2f;border-left:3px solid #b99c6c}code{color:#d8bc91}li{margin:7px 0}details{padding:12px;border:1px solid #45494a;margin:24px 0}
</style><main><div class="tag">S018 / EXPERIMENTAL MATERIAL STUDY / OCTOBER 2026</div><h1>Paint that changes the paint underneath.</h1><p class="lead">Three working experiments beyond the accepted S013 look: spectral pigment mixing, brush pickup, and pressure-driven impasto.</p><p>Each experiment writes to one persistent pigment and thickness surface. The next stroke reads that state. The comparison uses identical paths, colors and brush inputs; none of these results are generated images or finished Blender renders.</p><div class="links"><a href="/oil-lab.html">Open interactive paint lab ↗</a><a href="oil-interaction-comparison.mp4">Download comparison video</a><a href="research.md">Full notes</a></div>
<video controls preload="metadata" poster="video-poster.png" src="oil-interaction-comparison.mp4" aria-label="Four oil material methods in motion"></video>
<p>6 seconds, 12 fps, 2560 pixels wide. Yellow crosses blue; wet pigment enters and travels with the brush. The final section rotates the light over the same height field.</p>
<div class="note"><b>My recommendation:</b> develop B as the interactive default and C as an optional quality pass. A is useful for inexpensive pigment mixing but cannot reproduce dragged paint by itself. This is a research comparison, not a claim of real-oil equivalence. Stroke ends, sheen, and mixing rates still need calibration against photographed real paint.</div>
'''+gallery+'''<section><h2>Inspect the actual material pixels</h2><p>This panel is cropped from the 2000-pixel source images, with no resizing, sharpening, or emboss post effect. Open the image to inspect at 100%.</p><a href="native-crossing-detail.png"><img src="native-crossing-detail.png" alt="Native resolution pigment crossing crops"></a></section>
<h2>What differs between the methods</h2><ul><li><b>A:</b> 12-band Kubelka–Munk concentrations mix by deposited volume. This captures subtractive color interactions, but tends to homogenize overlaps.</li><li><b>B:</b> a 64-lane brush reservoir picks up existing wet pigment and carries different colors across the brush. A finite optical coat interacts with the effective paint below.</li><li><b>C:</b> adds local yield-limited transport of thickness and pigment. Pressure can flatten existing ridges and push wet paint sideways. There is no free flow after the brush stops.</li></ul>
<h2>Measured cost on this computer</h2><p>Single-run replay plus native PNG encoding and local save, measured on this computer. Compilation and warm-up state differ between runs; this is a cost indication, not a hardware benchmark. Small studies are 2000 × 1333 / 146 dabs. Red is 892 × 2000 / 919 strokes / 30,434 dabs. These are replays, not full-scene animation FPS.</p><table><tr><th>Method</th><th>Wet study + PNG</th><th>Red study + PNG</th></tr>'''+rows+'''</table><p>Allocated wet/dry ping-pong fields occupy about 325 MiB for the wide study or 218 MiB for Red, excluding the original brush atlas and browser overhead. Updates are restricted to the brush region. Lighting controls do not resimulate paint.</p>
<h2>Checks</h2><ul>'''+checkrows+'''</ul><p>19 automated project tests and the production build also pass. The GPU transport check allows half-float rounding; it does not establish full physical conservation for pickup and deposition.</p>
<h2>What this approximation leaves out</h2><p>The 12 spectral bands are reconstructed from RGB, not measured tube-paint absorption/scattering coefficients. One effective wet layer sits above a fixed dry substrate: hidden wet strata are not retained separately. Reservoir pickup approximates color exchange and does not subtract a fully conserved paint mass from the canvas. There are no literal 3D bristles, solvent dynamics, chemical drying or fluid overturning. The procedural bundle profile is still too recognizable in some stroke ends, and the sheen can look waxy. The Red study also shows that importing dense S013 strokes can overwork and homogenize the image.</p><p>This material lab is separate from S013 and its existing animation pipeline. Using it in a moving scene needs stable surface/brush history and disocclusion handling; this experiment does not certify temporal animation quality.</p>
<h2>Research used</h2>'''+sources+'''<details><summary>Accepted S013 reference, for context only</summary><p>The original S013 result is shown only for comparison. Its final pixels were never used as simulation input. The new Red study uses the original paths, unpainted source color, and seeded palette variation.</p><img src="s013-portrait-reference.png" style="width:auto;max-width:100%;max-height:1100px;margin:auto" alt="Original S013 reference"></details><p>Checkpoints retained: S016 first shared surface, S017 thicker volume experiment, S018 research review. Source and assets remain local; no GitHub push or deployment was made.</p></main></html>'''
(OUT/'research.html').write_text(html,encoding='utf-8')
if (ROOT/'docs/oil-research.md').exists():shutil.copy2(ROOT/'docs/oil-research.md',OUT/'research.md')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
files=['src/oilLab/spectral.ts','src/oilLab/shaders.ts','src/oilLab/canvas.ts','public/oil-research/portrait.json','public/shot/oil-atlas.exr']
provenance={f:sha(ROOT/f) for f in files}
provenance.update({str(p.relative_to(ROOT)):sha(p) for p in OUT.iterdir() if p.suffix in ['.png','.mp4','.json','.html','.md']})
(WORK/'provenance.json').write_text(json.dumps(provenance,indent=2),encoding='utf-8')
print('OIL_RESEARCH_PACKAGED',OUT,flush=True)
