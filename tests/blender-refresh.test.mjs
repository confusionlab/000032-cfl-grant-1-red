import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {randomUUID} from 'node:crypto';
import {runRefresh,BlenderRefreshService,blenderRefreshPlugin,snapshotCode,writeJSON} from '../tools/blender-refresh.mjs';

const matrix=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
async function fixture(t){
 const root=await fs.mkdtemp(path.join(os.tmpdir(),'paint-refresh-'));t.after(()=>fs.rm(root,{recursive:true,force:true}));
 const reviewDirectory=path.join(root,'public/camera-review'),directory=path.join(root,'job'),id=randomUUID();
 await fs.mkdir(path.join(root,'public/animation'),{recursive:true});await fs.mkdir(reviewDirectory);await fs.mkdir(directory);
 const frame={frame:1,geometry:'input.bin',lighting:'input.exr',parts:[{role:2,offset:0,vertices:3}],camera:{matrixWorld:matrix,projection:matrix}};
 const profile={id:'original',label:'Original',fps:12,resolution:[3840,1600],frames:[frame]};
 const review={schema:'custom-paint-camera-review/1',source:'snapshot',editInfo:{name:'00_EDIT',fps:12,frameRange:[1,10]},edit:[{name:'Opening',scene:'SH010',start:1,endExclusive:11,frameStart:1,sourceStart:1,channel:3,mute:false}],shots:[{...frame,id:'opening',scene:'SH010',cameraName:'Camera',frameRange:[1,10],fps:12,resolution:[3840,1600],settings:{},parameterMark:{markId:'mark-'+'a'.repeat(20),anchorIds:['b'.repeat(20)],frame:1,frameRange:[1,10],interpolation:'CONSTANT',anchors:[]}}]};
 await writeJSON(path.join(root,'public/animation/original.json'),{schema:'custom-paint-animation/1',shots:[profile]});
 await writeJSON(path.join(reviewDirectory,'review.json'),{old:true});
 const config={id,directory,reviewDirectory,projectRoot:root,lock:path.join(root,'.lock'),expectedSource:path.join(root,'artist.blend'),port:9876};await writeJSON(config.lock,{id});
 const request=async code=>{assert.ok(code.includes('bpy.data.libraries.write'));assert.ok(!code.includes('save_mainfile'));const snapshot=path.join(directory,'source.blend');await fs.writeFile(snapshot,'snapshot');return {binary:process.execPath,snapshot,liveStatePreserved:true};};
 const exporter=async(receipt,staging)=>{await writeJSON(path.join(staging,'review.json'),review);await fs.writeFile(path.join(staging,'input.bin'),Buffer.alloc(72));await fs.writeFile(path.join(staging,'input.exr'),'lighting');};
 return {root,config,request,exporter,review};
}
test('fresh inputs publish together only after timing/assets validate; old manifest is retained',async t=>{
 const f=await fixture(t);const result=await runRefresh(f.config,f);
 assert.equal(result.phase,'complete');
 const published=JSON.parse(await fs.readFile(path.join(f.config.reviewDirectory,'review.json')));
 assert.equal(published.shots[0].geometry,`imports/${f.config.id}/input.bin`);
 assert.deepEqual(JSON.parse(await fs.readFile(path.join(f.config.directory,'review-before.json'))),{old:true});
 await assert.rejects(fs.access(f.config.lock));
});
test('a failed/partial export or invalid edit leaves published inputs untouched',async t=>{
 for(const failure of ['export','geometry','edit']){
  const f=await fixture(t);
  const result=await runRefresh(f.config,{request:f.request,exporter:async(...args)=>{
   if(failure==='export')throw Error('Export interrupted');await f.exporter(...args);
   if(failure==='geometry')await fs.writeFile(path.join(args[1],'input.bin'),'truncated');
   if(failure==='edit'){f.review.edit[0].endExclusive=99;await writeJSON(path.join(args[1],'review.json'),f.review);}
  }});
  assert.equal(result.phase,'error');assert.deepEqual(JSON.parse(await fs.readFile(path.join(f.config.reviewDirectory,'review.json'))),{old:true});
 }
});
test('closed/wrong Blender never starts an exporter or replaces inputs',async t=>{
 const f=await fixture(t);const result=await runRefresh(f.config,{request:async()=>{throw Error('Wrong Blender file');},exporter:()=>assert.fail()});
 assert.equal(result.phase,'error');assert.match(result.message,/Wrong Blender/);
 assert.match(snapshotCode('artist.blend','snapshot.blend'),/bpy.data.is_dirty/);
});
test('running refresh is shared across clients and duplicate starts are rejected',async t=>{
 const f=await fixture(t);const service=new BlenderRefreshService({directory:f.root});
 await fs.mkdir(path.join(service.directory,f.config.id),{recursive:true});
 await writeJSON(path.join(service.directory,'active.json'),{id:f.config.id,pid:process.pid});
 await writeJSON(path.join(service.directory,f.config.id,'status.json'),{id:f.config.id,phase:'exporting'});
 assert.equal((await service.status()).phase,'exporting');await assert.rejects(service.start(),e=>e.status===409);
});
test('refresh HTTP endpoint refuses cross-origin requests and arbitrary paths or code',async t=>{
 let middleware;assert.equal(blenderRefreshPlugin({disabled:true}).configureServer({middlewares:{use:fn=>{middleware=fn;return ()=>assert.fail('Vite must not receive a post-hook');}}}),undefined);
 const server=http.createServer((req,res)=>middleware(req,res,()=>res.end()));await new Promise(r=>server.listen(0,'127.0.0.1',r));t.after(()=>new Promise(r=>server.close(r)));
 const base=`http://127.0.0.1:${server.address().port}`,url=base+'/api/blender-refresh';
 assert.equal((await (await fetch(url)).json()).phase,'unavailable');
 const headers={'Content-Type':'application/json','X-Custom-Paint-Request':'1'};
 assert.equal((await fetch(url,{method:'POST',headers:{...headers,Origin:'https://other.example'},body:'{}'})).status,403);
 assert.equal((await fetch(url,{method:'POST',headers:{...headers,Origin:base},body:'{"source":"elsewhere.blend"}'})).status,400);
 assert.equal((await fetch(url,{method:'POST',headers:{...headers,Origin:base},body:'{}'})).status,503);
});
