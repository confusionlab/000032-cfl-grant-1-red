/** Fixed-operation bridge: web clients never supply Python, paths or commands. */
import fs from 'node:fs/promises';
import {createWriteStream} from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {defaultProjectDirectory} from './project-store.mjs';
import {buildEditPreview} from '../src/simple-edit.ts';
import {parseSequenceManifest,sourceGeometryLimit} from '../src/sequences.ts';

const running=s=>['snapshotting','exporting','validating'].includes(s?.phase);
const uuid=/^[a-f0-9-]{36}$/;
export async function writeJSON(file,value){
 const temp=file+'.'+randomUUID()+'.tmp';await fs.writeFile(temp,JSON.stringify(value,null,2));await fs.rename(temp,file);
}
export function blenderRequest(code,{port=9876,timeout=120000}={}){
 return new Promise((resolve,reject)=>{
  const socket=net.createConnection({host:'127.0.0.1',port});let bytes=Buffer.alloc(0);
  const timer=setTimeout(()=>finish(Error('Blender did not respond. Leave Blender open and idle, with Blender Lab enabled.')),timeout);
  function finish(error,value){clearTimeout(timer);socket.destroy();error?reject(error):resolve(value);}
  socket.on('error',()=>finish(Error('Cannot connect to Blender. Open Simple Blender on the PC and enable its Blender Lab connection.')));
  socket.on('connect',()=>socket.write(JSON.stringify({type:'execute',strict_json:true,code})+'\0'));
  socket.on('data',data=>{bytes=Buffer.concat([bytes,data]);if(bytes.length>1024*1024)return finish(Error('Unexpected Blender reply size.'));const end=bytes.indexOf(0);if(end<0)return;
   try{const reply=JSON.parse(bytes.subarray(0,end).toString());if(reply.status!=='ok')throw Error(reply.message??'Blender snapshot failed');finish(null,reply.result);}catch(error){finish(error);}
  });
  socket.on('end',()=>{if(!bytes.includes(0))finish(Error('Blender closed the connection before completing the snapshot.'));});
 });
}
export function snapshotCode(source,snapshot){return `
import bpy, os
assert os.path.normcase(os.path.realpath(bpy.data.filepath)) == os.path.normcase(os.path.realpath(${JSON.stringify(source)})), 'Open the configured Simple Blender file before refreshing.'
assert bpy.data.scenes.get('00_EDIT'), 'The open file has no 00_EDIT scene.'
assert not bpy.context.mode.startswith('EDIT'), 'Finish Edit Mode before refreshing.'
assert not any(s.is_animation_playing for s in bpy.data.screens), 'Stop Blender playback before refreshing.'
state=(bpy.data.filepath,bpy.data.is_dirty,bpy.context.scene.name,bpy.context.scene.frame_current,tuple(o.name for o in bpy.context.selected_objects))
bpy.data.libraries.write(${JSON.stringify(snapshot)},set(bpy.data.scenes),path_remap='ABSOLUTE',fake_user=False)
assert state == (bpy.data.filepath,bpy.data.is_dirty,bpy.context.scene.name,bpy.context.scene.frame_current,tuple(o.name for o in bpy.context.selected_objects)), 'Snapshot unexpectedly changed live Blender state.'
result={'source':bpy.data.filepath,'binary':bpy.app.binary_path,'snapshot':${JSON.stringify(snapshot)},'liveStatePreserved':True}
`;}

export async function validateRefresh(staging,projectRoot,prefix){
 const review=JSON.parse(await fs.readFile(path.join(staging,'review.json'),'utf8'));
 const originals=parseSequenceManifest(JSON.parse(await fs.readFile(path.join(projectRoot,'public/animation/original.json'),'utf8')));
 buildEditPreview(review,originals.shots[0]);
 for(const shot of review.shots){
  for(const key of ['geometry','lighting','pigmentLighting','transmissionLighting']){
   if(!shot[key])continue;
   const asset=shot[key];if(!/^[\w./-]+$/.test(asset)||asset.split('/').some(p=>p==='..'||!p)||path.isAbsolute(asset))throw Error('Unsafe exported asset path.');
   const info=await fs.stat(path.join(staging,asset));if(!info.isFile()||!info.size)throw Error('An exported input is missing or empty.');
   if(info.size>(key==='geometry'?sourceGeometryLimit:256*1024*1024))throw Error('An exported input exceeds the supported size.');
   if(key==='geometry'&&info.size!==shot.parts.reduce((sum,p)=>sum+p.vertices*24,0))throw Error('Exported geometry is incomplete.');
   shot[key]=prefix+asset;
  }
 }
 buildEditPreview(review,originals.shots[0]);return review;
}
export async function runRefresh(config,{request=blenderRequest,exporter}={}){
 const {directory,reviewDirectory,projectRoot,id,expectedSource,port}=config;
 const statusFile=path.join(directory,'status.json');let state={id,phase:'snapshotting',message:'Capturing open Blender edits…',startedAt:new Date().toISOString()};
 let queue=Promise.resolve();const update=patch=>{state={...state,...patch};const value={...state};queue=queue.then(()=>writeJSON(statusFile,value));return queue;};
 try{
  await update({});
  const receipt=await request(snapshotCode(expectedSource,path.join(directory,'source.blend')),{port});
  if(!receipt.liveStatePreserved||receipt.snapshot!==path.join(directory,'source.blend')||!path.isAbsolute(receipt.binary))throw Error('Invalid Blender snapshot receipt.');
  await fs.access(receipt.snapshot);await writeJSON(path.join(directory,'snapshot.json'),receipt);
  const staging=path.join(reviewDirectory,'imports',id);await fs.mkdir(staging,{recursive:true});
  await update({phase:'exporting',message:'Exporting updated Blender geometry and lighting…'});
  if(exporter)await exporter(receipt,staging,update);
  else await new Promise((resolve,reject)=>{
   const child=spawn(receipt.binary,['-b','--python-exit-code','1','--python',path.join(projectRoot,'tools/export_camera_review.py'),'--','--source',receipt.snapshot,'--output',staging,'--include-edit-range'],{cwd:projectRoot,windowsHide:true,stdio:['ignore','pipe','pipe']});
   let text='',pendingLine='',total=0,done=0;const log=createWriteStream(path.join(directory,'blender-export.log'));
   for(const stream of [child.stdout,child.stderr])stream.on('data',chunk=>{log.write(chunk);text=(text+chunk.toString()).slice(-16000);
    pendingLine+=chunk.toString();const lines=pendingLine.split(/\r?\n/);pendingLine=lines.pop().slice(-16000);
    for(const line of lines){if(line.startsWith('CAMERA_DISCOVERED '))total+=Number(line.split(' ').at(-1))||0;
     if(line.startsWith('CAMERA_REVIEW ')){done++;void update({message:`Exporting camera ${done}/${total}: ${line.split(' ')[1].split('-mark-')[0]}`}).catch(()=>{});}}
   });
   child.once('error',error=>{log.end();reject(error);});
   child.once('close',code=>{log.end();code===0?resolve():reject(Error('Blender export failed. '+text.split(/\r?\n/).filter(Boolean).slice(-4).join(' ').slice(-900)));});
  });
  await update({phase:'validating',message:'Checking cameras, edit timing and exported assets…'});
  const review=await validateRefresh(staging,projectRoot,`imports/${id}/`);
  try{await fs.copyFile(path.join(reviewDirectory,'review.json'),path.join(directory,'review-before.json'));}catch(error){if(error.code!=='ENOENT')throw error;}
  await writeJSON(path.join(reviewDirectory,'review.json'),review);
  await update({phase:'complete',message:`Updated ${review.shots.length} camera points. Ready to load.`,completedAt:new Date().toISOString(),cameraPoints:review.shots.length});
 }catch(error){await update({phase:'error',message:String(error.message).slice(-1200),completedAt:new Date().toISOString()});}
 finally{
  try{const lock=JSON.parse(await fs.readFile(config.lock,'utf8'));if(lock.id===id)await fs.unlink(config.lock);}catch{}
 }
 return state;
}

export class BlenderRefreshService{
 constructor({projectRoot=process.cwd(),directory=process.env.CUSTOM_PAINT_DATA_DIR??defaultProjectDirectory,reviewDirectory=path.join(projectRoot,'public/camera-review'),expectedSource=process.env.CUSTOM_PAINT_BLEND_FILE??path.resolve(defaultProjectDirectory,'../Simple Blender/Simple Blender.blend'),port=Number(process.env.CUSTOM_PAINT_BLENDER_PORT??9876),disabled=process.env.CUSTOM_PAINT_TEST_STORE==='1'}={}){
  Object.assign(this,{projectRoot,directory:path.join(directory,'Blender Imports'),reviewDirectory,expectedSource,port,disabled});
 }
 async status(){
  if(this.disabled)return {phase:'unavailable',message:'Blender refresh is disabled in isolated test stores.'};
  try{
   const active=JSON.parse(await fs.readFile(path.join(this.directory,'active.json'),'utf8'));if(!uuid.test(active.id))throw Error('Invalid refresh receipt');
   const file=path.join(this.directory,active.id,'status.json');const state=JSON.parse(await fs.readFile(file,'utf8'));
   if(running(state)){try{process.kill(active.pid,0);}catch(error){if(error.code==='ESRCH'){state.phase='error';state.message='The refresh process stopped. Previous published inputs are retained; retry the refresh.';await writeJSON(file,state);const lock=path.join(this.directory,'.lock');try{if(JSON.parse(await fs.readFile(lock,'utf8')).id===active.id)await fs.unlink(lock);}catch{}}}}
   return state;
  }catch(error){if(error.code==='ENOENT')return {phase:'idle',message:'Ready to capture the open Simple Blender file.'};throw error;}
 }
 async start(){
  if(this.disabled)throw Object.assign(Error('Blender refresh is disabled in isolated test stores.'),{status:503});
  if(running(await this.status()))throw Object.assign(Error('A Blender refresh is already running.'),{status:409});
  await fs.mkdir(this.directory,{recursive:true});const lock=path.join(this.directory,'.lock');let handle;
  try{handle=await fs.open(lock,'wx');}catch(error){
   if(error.code!=='EEXIST')throw error;
   const owner=JSON.parse(await fs.readFile(lock,'utf8'));let stale=false;
   if(Number.isInteger(owner.pid)&&owner.pid>0)try{process.kill(owner.pid,0);}catch(dead){stale=dead.code==='ESRCH';}
   if(!stale)throw Object.assign(Error('A Blender refresh is already starting.'),{status:409});
   await fs.unlink(lock);handle=await fs.open(lock,'wx');
  }
  const id=randomUUID(),directory=path.join(this.directory,id);let child;
  try{
   await handle.writeFile(JSON.stringify({id,pid:process.pid}));await handle.close();await fs.mkdir(directory);
   const config={id,directory,lock,reviewDirectory:this.reviewDirectory,expectedSource:this.expectedSource,port:this.port,projectRoot:this.projectRoot};
   const state={id,phase:'snapshotting',message:'Capturing open Blender edits…'};
   await writeJSON(path.join(directory,'config.json'),config);await writeJSON(path.join(directory,'status.json'),state);
   const log=await fs.open(path.join(directory,'job.log'),'a');
   try{child=spawn(process.execPath,[path.join(this.projectRoot,'tools/blender-refresh.mjs'),'--job',path.join(directory,'config.json')],{cwd:this.projectRoot,windowsHide:true,detached:true,stdio:['ignore',log.fd,log.fd]});
    await new Promise((resolve,reject)=>{child.once('spawn',resolve);child.once('error',reject);});
   }finally{await log.close();}
   await writeJSON(lock,{id,pid:child.pid});await writeJSON(path.join(this.directory,'active.json'),{id,pid:child.pid});child.unref();return state;
  }catch(error){await handle.close().catch(()=>{});await fs.unlink(lock).catch(()=>{});throw error;}
 }
}
export function blenderRefreshPlugin(options={}){
 const service=new BlenderRefreshService(options);
 const install=server=>{server.middlewares.use(async(req,res,next)=>{
  if(req.url?.split('?')[0]!=='/api/blender-refresh')return next();
  const send=(code,value)=>{res.statusCode=code;res.setHeader('Content-Type','application/json');res.setHeader('Cache-Control','no-store');res.setHeader('X-Content-Type-Options','nosniff');res.end(JSON.stringify(value));};
  try{
   if(req.method==='GET')return send(200,await service.status());
   if(req.method!=='POST')return send(405,{error:'Use GET or POST.'});
   let origin;try{origin=new URL(req.headers.origin);}catch{}
   if(origin?.host!==req.headers.host||req.headers['x-custom-paint-request']!=='1'||!req.headers['content-type']?.startsWith('application/json'))return send(403,{error:'A same-origin refresh request is required.'});
   let body='';for await(const chunk of req){body+=chunk;if(body.length>1024)return send(413,{error:'Refresh request is too large.'});}
   let value;try{value=JSON.parse(body);}catch{return send(400,{error:'Invalid refresh request.'});}
   if(!value||Array.isArray(value)||typeof value!=='object'||Object.keys(value).length)return send(400,{error:'Refresh takes no client paths or settings.'});
   send(202,await service.start());
  }catch(error){send(error.status??503,{error:error.message});}
 });};
 return {name:'blender-source-refresh',configureServer:install,configurePreviewServer:install};
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)&&process.argv[2]==='--job'){
 const state=await runRefresh(JSON.parse(await fs.readFile(process.argv[3],'utf8')));if(state.phase==='error')process.exitCode=1;
}
