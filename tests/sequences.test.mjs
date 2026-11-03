import test from 'node:test';import assert from 'node:assert/strict';
import {parseSequenceManifest,validateFrameGeometry,validateLightingHeader,assetPath,LatestFrame,AnimationAssets} from '../src/sequences.ts';
import {readFileSync,existsSync} from 'node:fs';
const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const frame={frame:1,geometry:'dance/0001.bin',lighting:'dance/0001.exr',parts:[{role:2,offset:0,vertices:3}],camera:{matrixWorld:identity,projection:identity}};
const manifest=()=>({schema:'custom-paint-animation/1',source:'test',shots:[{id:'dance',label:'Dance',fps:6,resolution:[2770,1080],frameRange:[1,1],frames:[structuredClone(frame)]}]});

test('cancelled paint inputs skip requests or stop before validating and decoding large source buffers',async()=>{
 let reads=0;const assets=new AnimationAssets(async()=>{reads++;return new ArrayBuffer(0);}),shot=manifest().shots[0];
 const before=new AbortController();before.abort();
 await assert.rejects(assets.frame(shot,frame,before.signal),{name:'AbortError'});assert.equal(reads,0);
 const during=new AbortController(),pending=assets.frame(shot,frame,during.signal);during.abort();
 await assert.rejects(pending,{name:'AbortError'});assert.equal(assets.stats.decodes,0);
});

test('source scrubbing reads only raw lighting and reuses decoded pixels with independent texture ownership',async()=>{
 const shot=JSON.parse(readFileSync('public/animation/original.json','utf8')).shots[0],frame=shot.frames[0],reads=[];
 const assets=new AnimationAssets(async path=>{
  reads.push(path);assert.equal(path,frame.originalLighting??frame.lighting);
  const data=readFileSync('public/animation/'+path);return data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
 });
 const first=await assets.sourceLighting(shot.resolution,frame),second=await assets.sourceLighting(shot.resolution,frame);
 assert.deepEqual(reads,[frame.originalLighting??frame.lighting]);
 assert.equal(assets.stats.decodes,1);assert.equal(assets.stats.decodedHits,1);
 assert.notEqual(first,second);assert.equal(first.image.data,second.image.data);
 assert.equal(first.image.width,shot.resolution[0]);assert.equal(first.image.height,shot.resolution[1]);
 let secondDisposed=false;second.addEventListener('dispose',()=>{secondDisposed=true;});first.dispose();assert.equal(secondDisposed,false);second.dispose();
 await assert.rejects(assets.sourceLighting([1,1],frame),/dimensions|resolution/i);
});
test('animation cache validates cameras, timing, ordered frames, ranges and safe local paths',()=>{
 assert.equal(parseSequenceManifest(manifest()).shots[0].fps,6);
 for(const path of ['../secret','https://example.com/a','/absolute','x\\a','foo?bar'])assert.throws(()=>assetPath(path));
 const bad=manifest();bad.shots[0].frames[0].camera.projection[0]=NaN;assert.throws(()=>parseSequenceManifest(bad));
 assert.throws(()=>validateFrameGeometry(frame,new ArrayBuffer(24)));assert.equal(validateFrameGeometry(frame,new ArrayBuffer(72)).length,18);
 const nan=new Float32Array(18);nan[3]=Infinity;assert.throws(()=>validateFrameGeometry(frame,nan.buffer));
});
test('rapid timeline seeking drops stale loads and commits only the latest pose',async()=>{
 const releases=new Map(),commits=[],discard=[];const scheduler=new LatestFrame(v=>new Promise(r=>releases.set(v,r)),r=>commits.push(r),r=>discard.push(r));
 const first=scheduler.request(1),second=scheduler.request(2),third=scheduler.request(3);assert.equal(await second,false);
 releases.get(1)('old');await first;await Promise.resolve();releases.get(3)('latest');assert.equal(await third,true);
 assert.deepEqual(commits,['latest']);assert.deepEqual(discard,['old']);
});
test('leaving a scene invalidates in-flight work',async()=>{let release;let commits=0,discards=0;const q=new LatestFrame(()=>new Promise(r=>release=r),()=>commits++,()=>discards++);const done=q.request(0);q.invalidate();release('texture');assert.equal(await done,false);assert.equal(commits,0);assert.equal(discards,1);});
test('source cache is bounded and evicts least recently used encoded assets',async()=>{let reads=0;const cache=new AnimationAssets(async()=>{reads++;return new ArrayBuffer(8)},16);await cache.get('a');await cache.get('b');await cache.get('a');await cache.get('c');assert.equal(reads,3);assert.equal(cache.byteLength,16);await cache.get('b');assert.equal(reads,4);cache.clear();assert.equal(cache.byteLength,0);});
test('imported profiles cannot bypass density and curve workload limits',()=>{
 for(const settings of [{'Render Density':300},{'Viewport Density':'16'},{'Curve Detail Level':100},{'Max Stroke Length':Infinity},{'Max Stroke Width':1e20}]){const m=manifest();m.shots[0].paintLayers=[{name:'Main',roles:[2],settings}];assert.throws(()=>parseSequenceManifest(m));}
});
test('color-only lighting and source bounds validate without entering source geometry',()=>{
 const m=manifest(),f=m.shots[0].frames[0];f.pigmentLighting='color-only/0001.exr';f.transmissionLighting='transmission/0001.exr';f.sourceDepthRanges={'1':[4,200]};assert.equal(parseSequenceManifest(m).shots[0].frames[0].parts.length,1);
 f.transmissionLighting='../outside.exr';assert.throws(()=>parseSequenceManifest(m));f.transmissionLighting='transmission/0001.exr';
 f.pigmentLighting='../other.exr';assert.throws(()=>parseSequenceManifest(m));f.pigmentLighting='color-only/0001.exr';f.sourceDepthRanges={'1':[200,4]};assert.throws(()=>parseSequenceManifest(m));
});
test('original cache contains both complete source animations with separate color-only occluders', {skip:!existsSync('public/animation/original.json')},()=>{
 const m=parseSequenceManifest(JSON.parse(readFileSync('public/animation/original.json','utf8')));assert.equal(m.appearance,'original-demo/1');
 assert.deepEqual(m.shots.map(s=>s.frames.length),[80,92]);
 if(m.geometryEvaluationContext==='actual-render-depsgraph')for(const s of m.shots)for(const f of s.frames){assert.ok(f.geometry.startsWith('render-sources/'),'Complete render context must not mix viewport meshes');assert.ok(f.sourceTopology.startsWith('render-topology/'));}
 for(const s of m.shots){assert.equal(s.fps,6);assert.deepEqual(s.resolution,[2770,1080]);assert.equal(s.paintLayers.length,2);
  for(const f of s.frames){assert.ok(existsSync('public/animation/'+f.geometry));const bytes=readFileSync('public/animation/'+f.originalLighting);validateLightingHeader(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),s.resolution);if(f.transmissionLighting){const transmission=readFileSync('public/animation/'+f.transmissionLighting);validateLightingHeader(transmission.buffer.slice(transmission.byteOffset,transmission.byteOffset+transmission.byteLength),s.resolution);}assert.ok(f.parts.every(p=>p.name!=='Sphere'));}
 }
 const kiss=m.shots.find(s=>s.id==='hug');assert.ok(kiss.colorOccluderMesh);assert.ok(kiss.frames.every(f=>f.colorOccluders.length===1));assert.notDeepEqual(kiss.frames[0].colorOccluders[0].matrixWorld,kiss.frames.at(-1).colorOccluders[0].matrixWorld);
 for(const s of m.shots)for(const f of s.frames)if(f.seedTriangles){assert.ok(f.parts.some(p=>p.sourceLayer===2),'Assigned main characters must remain present at frame '+f.frame);const bytes=readFileSync('public/animation/'+f.geometry);assert.equal(readFileSync('public/animation/'+f.seedTriangles).byteLength,bytes.byteLength/24/3*4);assert.ok(f.parts.every(p=>p.name!=='Sphere'));}
 if(kiss.frames.every(f=>f.pigmentLighting))for(const f of kiss.frames){const p=readFileSync('public/animation/'+f.pigmentLighting);validateLightingHeader(p.buffer.slice(p.byteOffset,p.byteOffset+p.byteLength),kiss.resolution);}
 const data=readFileSync('public/animation/'+kiss.frames[0].originalLighting),buf=data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);assert.throws(()=>validateLightingHeader(buf,[10,10]));assert.throws(()=>validateLightingHeader(new ArrayBuffer(12),[10,10]));
});
