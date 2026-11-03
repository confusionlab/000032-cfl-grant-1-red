import {STUDIO_RENDER_SAMPLES} from './render-policy';
import './style.css';
import * as T from 'three';
import {EXRLoader} from 'three/addons/loaders/EXRLoader.js';
import {PaintEngine} from './engine';
import type {Shot} from './model';
interface Frame {frame:number;geometry:string;lighting:string;parts:{role:number;offset:number;vertices:number}[];camera:{matrixWorld:number[];projection:number[]}}
interface Sequence {id:string;label:string;fps:number;frameRange:number[];resolution:number[];frames:Frame[]}
interface Manifest {schema:string;source:string;shots:Sequence[]}
const $=<E extends HTMLElement>(s:string)=>document.querySelector<E>(s)!;
$('#app').innerHTML=`<main style="padding:24px;display:grid;gap:16px;height:100vh;grid-template-rows:auto auto 1fr auto"><header style="display:flex;gap:18px;align-items:center"><strong>Custom Paint · Dance & Kiss</strong><span>Original Blender demo → Three.js oil paint</span><a href="/">Paint studio</a></header><section style="display:flex;gap:12px;align-items:center"><select id="shot" aria-label="Demo scene"></select><label>Frame <input id="frame" aria-label="Source frame" type="number" style="width:75px"></label><button id="preview" disabled>Preview frame</button><select id="width" aria-label="Render width"><option value="2770">2770 × 1080</option><option value="4096" selected>4096 px wide</option></select><button id="render" disabled>Render full sequence</button><button id="stop" disabled>Stop after frame</button></section><section style="min-height:0;display:grid;place-items:center;background:#181b1e"><canvas id="canvas" style="max-width:100%;max-height:100%;object-fit:contain;width:100%"></canvas></section><footer><div id="status" role="status">Loading accepted paint engine…</div><div style="color:#9ba1a7;margin-top:8px">Original 6 fps motion, exported without painted geometry. Each output frame generates its own strokes, contour guide and gap repair. Film sampling: ${STUDIO_RENDER_SAMPLES}.</div></footer></main>`;
let engine:PaintEngine,manifest:Manifest,busy=false,stop=false;
const exr=new EXRLoader().setDataType(T.HalfFloatType);
const status=(text:string)=>$('#status').textContent=text;
function selected(){return manifest.shots[Number($<HTMLSelectElement>('#shot').value)]}
function choose(){const s=selected();$<HTMLInputElement>('#frame').value=String(s.frames[0].frame);$<HTMLInputElement>('#frame').min=String(s.frameRange[0]);$<HTMLInputElement>('#frame').max=String(s.frameRange[1]);}
async function frameInput(seq:Sequence,frame:Frame){
 const [data,lighting]=await Promise.all([fetch('/animation/'+frame.geometry).then(r=>{if(!r.ok)throw new Error('Missing source geometry '+frame.geometry);return r.arrayBuffer()}),exr.loadAsync('/animation/'+frame.lighting)]);
 engine.setSequenceFrame(frame,new Float32Array(data),lighting,seq.fps);
}
function lock(value:boolean){busy=value;for(const id of ['#preview','#render','#shot','#frame','#width'])$(id).toggleAttribute('disabled',value);$<HTMLButtonElement>('#stop').disabled=!value;}
$('#shot').onchange=choose;
$('#stop').onclick=()=>{stop=true;status('Stopping after the current frame is saved…')};
$('#preview').onclick=async()=>{
 if(busy)return;lock(true);const started=performance.now();
 try{const s=selected(),f=s.frames.find(f=>f.frame===Number($<HTMLInputElement>('#frame').value));if(!f)throw new Error('That source frame has not been exported yet.');status(`Painting ${s.label}, frame ${f.frame}…`);await frameInput(s,f);const image=await engine.exportPng(Number($<HTMLSelectElement>('#width').value),STUDIO_RENDER_SAMPLES,false);const r=await fetch(`http://127.0.0.1:5174/preview/${s.id}-${f.frame}.png`,{method:'POST',body:image});if(!r.ok)throw new Error(await r.text());status(`Preview saved · ${s.label} · source frame ${f.frame} · ${engine.canvas.width} × ${engine.canvas.height} · ${((performance.now()-started)/1000).toFixed(1)} s`)}catch(e){status(String(e));console.error(e)}finally{lock(false)}
};
$('#render').onclick=async()=>{
 if(busy)return;lock(true);stop=false;const started=performance.now();let done=0;
 try{
  const plans=[...manifest.shots],completed:Sequence[]=[],width=Number($<HTMLSelectElement>('#width').value),total=plans.reduce((n,s)=>n+s.frameRange[1]-s.frameRange[0]+1,0);
  for(const plan of plans){
   let s:Sequence|undefined;
   // A completed shot can render while Blender exports the following shot.
   while(!s){
    try{const r=await fetch('/animation/animation.json',{cache:'no-store'});if(r.ok){const data:Manifest=await r.json();s=data.shots.find(x=>x.id===plan.id&&x.frames.length===x.frameRange[1]-x.frameRange[0]+1);}}catch{}
    if(!s){status(`Waiting for ${plan.label} source export · ${done}/${total} painted frames saved`);await new Promise(r=>setTimeout(r,1500));if(stop)return;}
   }
   completed.push(s);
   for(let i=0;i<s.frames.length;i++){
   const f=s.frames[i];status(`Rendering ${s.label} · frame ${f.frame} · ${done+1}/${total}`);await frameInput(s,f);
   const image=await engine.exportPng(width,STUDIO_RENDER_SAMPLES,false);const saved=await fetch(`http://127.0.0.1:5174/frames/${s.id}/${String(i).padStart(4,'0')}.png`,{method:'POST',body:image});if(!saved.ok)throw new Error(await saved.text());done++;
   status(`Saved ${done}/${total} · ${s.label} · source ${f.frame} · ${((performance.now()-started)/1000).toFixed(0)} s elapsed`);
   if(stop){status(`Stopped safely after ${done} frames.`);return;}
  }
  }
  const response=await fetch('http://127.0.0.1:5174/finish',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({schema:'custom-paint-video/1',width,height:engine.canvas.height,samples:STUDIO_RENDER_SAMPLES,shots:completed.map(s=>({id:s.id,label:s.label,fps:s.fps,frames:s.frames.length,frameRange:s.frameRange})),elapsedSeconds:(performance.now()-started)/1000,source:manifest.source})});if(!response.ok)throw new Error(await response.text());status(`All ${done} painted frames saved. Encoding review videos…`);
 }catch(e){status(String(e));console.error(e)}finally{lock(false)}
};
async function start(){try{
 const [shot,m]=await Promise.all([fetch('/shot/shot.json').then(r=>r.json()) as Promise<Shot>,fetch('/animation/preview.json').then(r=>r.json()) as Promise<Manifest>]);manifest=m;
 // Preserve the accepted baseline asset folder. This page has its own engine.
 shot.resolution=manifest.shots[0].resolution;shot.camera=({...shot.camera,...manifest.shots[0].frames[0].camera});
 engine=new PaintEngine($<HTMLCanvasElement>('#canvas'),shot);await engine.load(status);engine.playing=false;
 $<HTMLSelectElement>('#shot').innerHTML=manifest.shots.map((s,i)=>`<option value="${i}">${s.label}</option>`).join('');choose();lock(false);status('Ready · preview the original demo frames or render both full sequences.');
}catch(e){status(String(e));console.error(e)}}
start();
