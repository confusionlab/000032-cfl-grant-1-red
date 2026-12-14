from pathlib import Path
from PIL import Image
import json,math
root=Path(__file__).resolve().parent
rows=json.loads((root/'suite-comparison.json').read_text())
rows.sort(key=lambda x:(x['scene'],x['frame'],x['sphere']))
previews=root/'report-images';previews.mkdir(exist_ok=True)
for i,row in enumerate(rows):
    for key,path in [('reference',row['reference']),('before',row['baseline']),('after',row['finite']['path'])]:
        output=previews/f'{i}-{key}.jpg'
        with Image.open(path) as im:
            im.convert('RGB').resize((1385,540),Image.Resampling.LANCZOS).save(output,quality=92,subsampling=0)
        row[key+'Image']=str(output)
before=math.sqrt(sum(x['before']['rmse255']**2 for x in rows)/len(rows))
after=math.sqrt(sum(x['finite']['rmse255']**2 for x in rows)/len(rows))
broadbefore=math.sqrt(sum(x['before']['blur24Rmse255']**2 for x in rows)/len(rows))
broadafter=math.sqrt(sum(x['finite']['blur24Rmse255']**2 for x in rows)/len(rows))
metrics={'cases':8,'beforeRmse255':before,'afterRmse255':after,'rmseErrorReduction':1-after/before,'beforeBlur24Rmse255':broadbefore,'afterBlur24Rmse255':broadafter,'blur24ErrorReduction':1-broadafter/broadbefore}
(root/'aggregate-metrics.json').write_text(json.dumps(metrics,indent=2))
for row in rows:
    del row['reference'],row['baseline']
    for variant in ['stable','finite']:
        row[variant].pop('path',None)
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground,#ddd);font:14px/1.5 var(--font-sans,system-ui);background:transparent}h2{font-size:23px;line-height:1.2;margin:0 0 10px;font-weight:650}p{margin:6px 0 16px;color:var(--muted-foreground,#999)}.metrics{display:flex;gap:24px;margin:18px 0 22px}.metric{flex:1}.value{font-size:30px;letter-spacing:-1px;color:var(--foreground,#ddd);font-weight:600}.caption{font-size:12px;color:var(--muted-foreground,#999)}.controls{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:12px}label{display:block;font-size:12px;color:var(--muted-foreground,#999)}select{display:block;margin-top:5px;border:1px solid var(--border,#555);border-radius:6px;padding:8px;color:var(--foreground,#ddd);background:var(--card,#222);font:inherit}.viewer{position:relative;width:100%;aspect-ratio:2770/1080;overflow:hidden;background:#eee;border-radius:var(--radius,8px)}.viewer img{width:100%;height:100%;object-fit:contain;position:absolute;inset:0}.tag{position:absolute;top:12px;border-radius:4px;padding:3px 7px;background:#141414da;color:white;font-size:11px}.left{left:12px}.right{right:12px}.line{position:absolute;top:0;bottom:0;left:50%;width:2px;background:white;box-shadow:0 0 3px #000}.range{width:100%;margin:12px 0 2px;accent-color:var(--primary,#ce5744)}.row{display:flex;justify-content:space-between;gap:12px;font-size:12px;color:var(--muted-foreground,#999)}details{margin-top:22px;border-top:1px solid var(--border,#444);padding-top:14px}summary{cursor:pointer;font-weight:600}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:12px;margin-top:12px}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--border,#444);white-space:nowrap}th{font-weight:500;color:var(--muted-foreground,#999)}.note{margin-top:18px;color:var(--foreground,#ddd)}a{color:var(--primary,#ce5744)}@media(max-width:480px){.metrics{gap:12px}.value{font-size:24px}.controls{gap:8px}h2{font-size:20px}}
</style><body><h2>Closer to Blender. Still visibly different.</h2><p>Actual Three.js output compared with the original Blender stills from Drive. Reference images are used only for comparison.</p>
<div class="metrics"><div class="metric"><div class="value">12.2%</div><div class="caption">less pixel error · 8 cases</div></div><div class="metric"><div class="value">34.5%</div><div class="caption">less broad color error</div></div><div class="metric"><div class="value">33.4%</div><div class="caption">less pixel error · Hug 120</div></div></div>
<div class="controls"><label>Matching pose<select id="pose" aria-label="Matching pose"></select></label><label>Three.js version<select id="version" aria-label="Three.js version"><option value="after">Updated renderer</option><option value="before">Previous renderer</option></select></label></div>
<div class="viewer"><img id="reference" alt="Original Blender reference"><img id="rendered" alt="Actual Three.js render"><span class="tag left">Blender reference</span><span class="tag right" id="rightTag">Three.js · updated</span><div class="line" id="line"></div></div>
<input class="range" type="range" id="split" min="0" max="100" value="50" aria-label="Comparison split"><div class="row"><span>Drag to compare the same pixels</span><span id="error"></span></div>
<p class="note">The remaining gap includes stroke boundaries and overlap, exact path placement, and EEVEE pigment/refraction behavior. This does not pass a virtually identical visual match.</p>
<details><summary>Measurements and mathematical changes</summary><p>All eight comparisons use the original 2770 × 1080 images, without alignment or rescaling, and 64 Three.js samples. Display previews are resized. Error is RGB RMSE on the 0–255 scale; lower is better. Broad color error applies Gaussian σ = 24 px first. These percentages measure error reduction, not a percentage of parity.</p><div class="scroll"><table><thead><tr><th>Pose</th><th>Before</th><th>Updated</th><th>Error reduction</th></tr></thead><tbody id="table"></tbody></table></div><p>Source-based changes: continuous contour edge queries, Blender camera inverses, cubic Smooth Maximum, base-7 transparency sampling, Gaussian/luminance film accumulation, and finite refraction against the original source geometry. The sphere remains a color-only occluder.</p><p>EEVEE thickness-aware screen tracing, stochastic IOR packing, and denoising are not fully reproduced. Original artist assets and scene files are preserved.</p><p>Math references: <a href="https://github.com/blender/blender/blob/blender-v5.2-release/source/blender/draw/engines/eevee/shaders/eevee_film.bsl.hh">Blender film</a>, <a href="https://github.com/blender/blender/blob/blender-v5.2-release/source/blender/draw/engines/eevee/eevee_sampling.cc">sampling</a>, <a href="https://github.com/blender/blender/blob/blender-v5.2-release/source/blender/nodes/geometry/nodes/node_geo_sample_nearest.cc">nearest geometry</a>.</p></details>
<script>const rows=DATA;
const pose=document.getElementById('pose'),version=document.getElementById('version'),split=document.getElementById('split');
function label(r){return `${r.scene==='dance'?'Dance':'Hug'} · frame ${r.frame}${r.scene==='hug'?(r.sphere?' · sphere on':' · sphere off'):''}`}
for(let i=0;i<rows.length;i++){const o=new Option(label(rows[i]),i);pose.add(o)}pose.value=rows.findIndex(x=>x.scene==='hug'&&x.frame===120);
document.getElementById('table').innerHTML=rows.map(r=>`<tr><td>${label(r)}</td><td>${r.before.rmse255.toFixed(2)}</td><td>${r.finite.rmse255.toFixed(2)}</td><td>${(100*(1-r.finite.rmse255/r.before.rmse255)).toFixed(1)}%</td></tr>`).join('');
function update(){const r=rows[+pose.value],key=version.value;document.getElementById('reference').src=r.referenceImage;document.getElementById('rendered').src=r[key+'Image'];document.getElementById('rightTag').textContent='Three.js · '+(key==='after'?'updated':'previous');document.getElementById('error').textContent='Pixel error: '+(key==='after'?r.finite:r.before).rmse255.toFixed(2);}
function move(){document.getElementById('rendered').style.clipPath=`inset(0 0 0 ${split.value}%)`;document.getElementById('line').style.left=split.value+'%'}pose.onchange=version.onchange=update;split.oninput=move;update();move();
console.log('Comparison cases',rows.length,'images',rows.length*3);
</script></body></html>'''.replace('DATA',json.dumps(rows))
(root/'comparison.html').write_text(html)
print(json.dumps(metrics,indent=2))
