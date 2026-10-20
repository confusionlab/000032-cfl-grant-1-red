"""Package real eight-way WebGL captures without touching S018 render files."""
from pathlib import Path
import json, shutil, hashlib, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'local/oil-research'; OUT=ROOT/'public/oil-research'
ORDER=[0,1,2,4,3,5,6,7]
LABELS={0:'None',1:'A',2:'B',4:'C',3:'A+B',5:'A+C',6:'B+C',7:'A+B+C'}
DETAILS={0:'Common optical / height foundation',1:'Interface pigment exchange',2:'Traveling brush pickup',4:'Pressure-driven paint movement',3:'Interface mixing + pickup',5:'Interface mixing + movement',6:'Pickup + movement',7:'All three mechanisms'}
FONT='C:/Windows/Fonts/segoeui.ttf'
data=json.loads((WORK/'combinations.json').read_text())
checks=json.loads((WORK/'combination-checks.json').read_text())
assert checks['passed'] and data['order']==ORDER
assert len(data['results'])==32
for name in ['combinations.json','combination-checks.json']:
    shutil.copy2(WORK/name,OUT/name)
for r in data['results']:
    assert r['height']['invalidPixels']==0
    shutil.copy2(WORK/r['name'],OUT/r['name'])

def text(d,xy,value,size=28,color='#e5ddce'):
    d.text(xy,value,fill=color,font=ImageFont.truetype(FONT,size))

manifest={'schema':'oil-combination-package/2','order':ORDER,'studies':{},'claimsRealPaintEquivalence':False}
for study in ['wet','dry','portrait','impasto']:
    imgs={m:Image.open(OUT/f'combo-{study}-m{m}.png').convert('RGB') for m in ORDER}
    crop=(120,200,820,700) if study=='portrait' else (650,650,1350,1150)
    pw=800; ph=round(imgs[0].height*pw/imgs[0].width)
    board=Image.new('RGB',(pw*4,(ph+76)*2+70),'#171c20');d=ImageDraw.Draw(board)
    text(d,(25,13),f'S019 / {study.upper()} — SAME INPUTS, EIGHT COMBINATIONS',30)
    native=Image.new('RGB',(2800,1166),'#171c20');nd=ImageDraw.Draw(native)
    text(nd,(22,12),f'{study.upper()} — NATIVE PIXEL CROPS / NO UPSCALING',28)
    for i,m in enumerate(ORDER):
        x=(i%4)*pw;y=70+(i//4)*(ph+76)
        text(d,(x+18,y+5),LABELS[m],29);text(d,(x+18,y+44),DETAILS[m],18,'#b7bec0')
        board.paste(imgs[m].resize((pw,ph),Image.Resampling.LANCZOS),(x,y+76))
        detail=imgs[m].crop(crop);detail.save(OUT/f'combo-{study}-detail-m{m}.png')
        x=(i%4)*700;y=66+(i//4)*550
        text(nd,(x+18,y+7),LABELS[m]+' — '+DETAILS[m],21)
        native.paste(detail,(x,y+50))
    board.save(OUT/f'combinations-{study}.png');native.save(OUT/f'combinations-{study}-detail.png')
    # Marginal image changes, not realism scores. Different settings are not used.
    arrays={m:np.asarray(im,dtype=np.float32) for m,im in imgs.items()}
    manifest['studies'][study]={'size':imgs[0].size,'marginalMeanByteChange':{
        key:[{'without':LABELS[m],'with':LABELS[m|bit],'meanRGBChange':float(np.abs(arrays[m]-arrays[m|bit]).mean())} for m in ORDER if not m&bit]
        for key,bit in [('A',1),('B',2),('C',4)]}}

movie=WORK/'combinations-movie.json'
if movie.exists():
    meta=json.loads(movie.read_text());assert meta['study']=='impasto';assert [m['id'] for m in meta['methods']]==ORDER
    pw,ph=meta['width'],meta['height'];w=pw*4;ch=ph+62;h=(70+ch*2+1)//2*2
    def encoder(path,width,height):
        args=[imageio_ffmpeg.get_ffmpeg_exe(),'-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{width}x{height}','-r',str(meta['fps']),'-i','-',
              '-vf','scale=out_color_matrix=bt709','-c:v','libx264','-preset','medium','-crf','14','-pix_fmt','yuv420p',
              '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-movflags','+faststart',str(path)]
        return subprocess.Popen(args,stdin=subprocess.PIPE,stderr=open(WORK/(path.stem+'-encode.log'),'w'))
    all_video=OUT/'oil-eight-combinations.mp4';pair_video=OUT/'oil-AB-versus-ABC.mp4'
    pair_h=(70+62+ph+1)//2*2
    a=encoder(all_video,w,h);b=encoder(pair_video,pw*2,pair_h)
    for f in range(meta['frames']):
        phase='Yellow across wet blue' if f/meta['fps']<3.1 else 'Fresh strokes / pigment carry' if f/meta['fps']<4.3 else 'Relighting the same paint'
        canvas=Image.new('RGB',(w,h),'#171c20');d=ImageDraw.Draw(canvas);text(d,(25,14),'S019 / THICK TACTILE IMPASTO — '+phase,30)
        pair=Image.new('RGB',(pw*2,pair_h),'#171c20');pd=ImageDraw.Draw(pair);text(pd,(25,14),'THICK IMPASTO / C OFF-ON — '+phase,28)
        for i,m in enumerate(ORDER):
            im=Image.open(WORK/f'combo-movie-m{m}-{f:04d}.png').convert('RGB')
            x=(i%4)*pw;y=70+(i//4)*ch
            text(d,(x+20,y+8),LABELS[m]+' — '+DETAILS[m],28)
            canvas.paste(im,(x,y+62))
            if m in [3,7]:
                x=0 if m==3 else pw;text(pd,(x+20,78),LABELS[m]+' — '+('C OFF' if m==3 else 'C ON'),29);pair.paste(im,(x,132))
        a.stdin.write(canvas.tobytes());b.stdin.write(pair.tobytes())
        if f==meta['frames']-1:
            canvas.save(OUT/'combinations-video-poster.png');pair.save(OUT/'combinations-pair-poster.png')
    a.stdin.close();b.stdin.close()
    assert a.wait()==0 and b.wait()==0
    verification=[]
    for path,expected in [(all_video,(w,h)),(pair_video,(pw*2,pair_h))]:
        frames=imageio_ffmpeg.read_frames(str(path),pix_fmt='rgb24');v=next(frames);count=sum(1 for _ in frames)
        assert count==meta['frames'] and tuple(v['size'])==expected
        verification.append({'file':path.name,'decodedFrames':count,'size':expected,'fps':v['fps'],'duration':v['duration']})
    manifest['videos']=verification

def costs(study,m):
    r=next(r for r in data['results'] if r['study']==study and r['method']==m)
    return r['stats']['wallMs']+r['stats']['exportMs']
rows=''.join(f'<tr><td>{LABELS[m]}</td><td>{costs("impasto",m)} ms</td><td>{costs("wet",m)} ms</td><td>{costs("portrait",m)} ms</td></tr>' for m in ORDER)
options=''.join(f'<option value="{m}">{LABELS[m]} · {DETAILS[m]}</option>' for m in ORDER)
gallery=''
for study,title in [('impasto','Thick tactile impasto — selected finish'),('wet','Wet strokes'),('dry','Dried underpainting'),('portrait','Red — original S013 paths')]:
    gallery+=f'<section><h2>{title}</h2><a href="combinations-{study}.png"><img src="combinations-{study}.png" alt="Eight {study} combinations"></a><div class="links"><a href="combinations-{study}-detail.png">Eight native-pixel close-ups</a>'+''.join(f'<a href="combo-{study}-m{m}.png">{LABELS[m]} · native PNG</a>' for m in ORDER)+'</div></section>'
checklist=''.join('<li>PASS — '+c['name']+'</li>' for group in ['basic','independent'] for c in checks[group]['checks'])
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Custom Paint — Eight combinations</title><style>
*{box-sizing:border-box}body{margin:0;background:#171c20;color:#e7dfd1;font:16px/1.6 system-ui}main{max-width:1500px;padding:35px 28px;margin:auto}h1{font-size:38px;line-height:1.15;margin:10px 0 18px}h2{margin:36px 0 16px}p{max-width:1050px;color:#bdc5c8}.tag{font-size:12px;letter-spacing:.15em;color:#c8a96e}a{color:#d9ba87}button,select{font:inherit;background:#293136;color:#e9e0d0;border:1px solid #586065;border-radius:4px;padding:7px}img,video{display:block;width:100%;border-radius:4px}video{max-height:75vh;background:#101417}.links,.tools{display:flex;flex-wrap:wrap;align-items:center;gap:10px 20px;margin:14px 0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px}.pair figure{margin:0;background:#222a2f;padding:12px}.pair figcaption{margin-bottom:9px;color:#d0b27e}.pair img{max-height:68vh;object-fit:contain;background:#e7e7e7}.notice{background:#262e32;border-left:3px solid #b69b6b;padding:14px 18px}table{border-collapse:collapse;width:100%;max-width:900px}td,th{text-align:left;border-bottom:1px solid #444e54;padding:10px}summary{cursor:pointer}li{margin:7px 0}@media(max-width:700px){.pair{grid-template-columns:1fr}h1{font-size:29px}}
</style><main><div class="tag">S019 · INDEPENDENT MECHANISMS · CONTROLLED COMPARISON</div><h1>Mixing, pickup, and movement — separately and together.</h1><p>The earlier A/B/C experiments were mostly cumulative. These eight variants use independent switches: <b>A</b> exchanges pigment at the canvas interface; <b>B</b> carries wet pigment in the brush; <b>C</b> moves existing paint under pressure.</p><p class="notice">All variants share spectral optics, brush shape, paint load and height lighting. B still mixes colors inside the brush when A is off; C still transports pigment. New A uses the same mixing rule in every combination. This is a fairer factorial test, rather than relabeling the old renders.</p><div class="links"><a href="/oil-lab.html">Open paint lab with A/B/C switches ↗</a><a href="oil-combinations.md">Technical notes</a><a href="research.html">Previous S018 comparison</a><a href="oil-eight-combinations.mp4">Download eight-way video · 5120 px</a></div>
<h2>Choose any two combinations</h2><div class="tools"><label>Study <select id="study"><option value="wet">Wet crossing</option><option value="dry">Dry underpainting</option><option value="portrait">Red</option><option value="impasto">Thick tactile impasto</option></select></label><label><input id="detail" type="checkbox" checked> Native-pixel detail</label><label>Left <select id="left" aria-label="Left combination">{{OPTIONS}}</select></label><label>Right <select id="right" aria-label="Right combination">{{OPTIONS}}</select></label></div><div class="pair"><figure><figcaption id="lc"></figcaption><a id="la"><img id="li" alt="Left paint combination"></a></figure><figure><figcaption id="rc"></figcaption><a id="ra"><img id="ri" alt="Right paint combination"></a></figure></div><p>Default: thick tactile impasto, A+B against A+B+C, isolates paint movement. Try None against A, B or C; B against A+B isolates interface exchange with pickup held fixed. Open either image to inspect its native pixels.</p>
<h2>Watch the interactions</h2><video controls preload="metadata" poster="combinations-pair-poster.png" src="oil-AB-versus-ABC.mp4" aria-label="A+B compared with A+B+C"></video><p>Thick impasto preset: identical frames, paint load and lighting in both panels. C reshapes the existing relief; the final section moves the light without rebuilding the paint.</p><details><summary>All eight combinations in motion</summary><video controls preload="metadata" poster="combinations-video-poster.png" src="oil-eight-combinations.mp4" aria-label="All eight paint combinations"></video></details>
{{GALLERY}}
<h2>One-run replay + PNG encode/local save</h2><p>Same machine, mixed warm-up states; not a hardware benchmark or animation FPS. Wet studies are 2000 × 1333, Red is 892 × 2000. JSON separates replay and export costs.</p><table><tr><th>Combination</th><th>Thick impasto + PNG</th><th>Wet study + PNG</th><th>Red + PNG</th></tr>{{ROWS}}</table><h2>Checks</h2><p>21 automated tests and the production build passed. These 14 GPU checks also passed:</p><ul>{{CHECKS}}</ul><p>Transport rounding remains about 0.51% volume / 1.19% worst spectral mass in the isolated stress test. Pickup/deposition are not a fully conserved fluid model. The new zero-strength/off comparisons differ by less than 0.007 of one 8-bit color step on average.</p><h2>What this does and does not establish</h2><p>The experiment tests mechanism combinations, not equivalence to real oil paint. Tips can remain procedural, sheen can be waxy, and dense character strokes can overmix. The physical approximations and the sources are in the <a href="oil-combinations.md">notes</a>. Execution order is held fixed: C transport → B pickup → A exchange/deposition. No final Blender paint pixels or generated imagery were used.</p></main><script>
const labels={{LABELS}}, details={{DETAILS}};
const el=id=>document.getElementById(id);
el('study').value='impasto';el('left').value='3';el('right').value='7';
function update(){for(const [side,key]of[['l','left'],['r','right']]){const m=el(key).value,s=el('study').value;el(side+'c').textContent=labels[m]+' — '+details[m];const name='combo-'+s+(el('detail').checked?'-detail':'')+'-m'+m+'.png';el(side+'i').src=name;el(side+'a').href=name;}}
for(const id of ['left','right','study','detail'])el(id).addEventListener('change',update);update();
</script></html>'''
for key,value in {'OPTIONS':options,'LABELS':json.dumps(LABELS),'DETAILS':json.dumps(DETAILS),'GALLERY':gallery,'ROWS':rows,'CHECKS':checklist}.items():html=html.replace('{{'+key+'}}',value)
(OUT/'combinations.html').write_text(html,encoding='utf-8')
shutil.copy2(ROOT/'docs/oil-combinations.md',OUT/'oil-combinations.md')
# Add a discoverable link to the existing review without replacing its evidence.
old=OUT/'research.html';s=old.read_text(encoding='utf-8')
if 'id="s019"' not in s:s=s.replace('<main>','<main><p id="s019"><a href="combinations.html">NEW: S019 — all eight independent A/B/C combinations ↗</a></p>',1);old.write_text(s,encoding='utf-8')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest['hashes']={str(p.relative_to(ROOT)):sha(p) for p in list((ROOT/'src/oilLab').glob('*'))+list(OUT.glob('combo-*.png'))+list(OUT.glob('combinations*'))+[OUT/'oil-eight-combinations.mp4',OUT/'oil-AB-versus-ABC.mp4',OUT/'oil-combinations.md',OUT/'combination-checks.json',OUT/'portrait.json',ROOT/'public/shot/oil-atlas.exr',Path(__file__)] if p.is_file() and p.name!='combinations-package.json'}
(WORK/'combinations-package.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
shutil.copy2(WORK/'combinations-package.json',OUT/'combinations-package.json')
print('OIL_COMBINATIONS_PACKAGED',len(data['results']),OUT,flush=True)
