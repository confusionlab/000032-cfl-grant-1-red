import type {ProjectSync} from './project-sync';

type RefreshState={id?:string;phase:string;message:string};
export function installBlenderRefresh({project,flush,freeze}:{project:ProjectSync;flush:()=>void;freeze:()=>void}){
 document.querySelector('.header-actions')!.insertAdjacentHTML('afterbegin','<button id="refresh-blender" title="Capture unsaved edits from the open Simple Blender file and rebuild camera inputs">Refresh from Blender</button><span id="blender-refresh-status" role="status" aria-live="polite" style="font-size:12px;max-width:340px"></span>');
 const button=document.querySelector<HTMLButtonElement>('#refresh-blender')!,label=document.querySelector<HTMLElement>('#blender-refresh-status')!;
 let busy=false,watching:string|undefined,readyToLoad=false,timer:number|undefined;
 const blocked=new Map<HTMLButtonElement,boolean>();
 const block=(value:boolean)=>{
  if(value&&!busy)for(const selector of ['#export','#calculate-paths']){const el=document.querySelector<HTMLButtonElement>(selector);if(el){blocked.set(el,el.disabled);el.disabled=true;}}
  if(!value)for(const [el,disabled] of blocked){el.disabled=disabled;blocked.delete(el);}
  busy=value;button.disabled=value;button.textContent=value?'Refreshing Blender…':readyToLoad?'Load updated Blender':'Refresh from Blender';
 };
 const save=async()=>{flush();await project.flush();if(!project.connected||project.dirty)throw Error('Save the current paint settings to Drive before loading updated Blender inputs.');};
 const load=async()=>{try{await save();freeze();location.reload();}catch(error){readyToLoad=true;label.textContent=String((error as Error).message);block(false);}};
 async function show(state:RefreshState){
  label.textContent=state.message;
  if(['snapshotting','exporting','validating'].includes(state.phase)){
   watching=state.id;block(true);window.clearTimeout(timer);timer=window.setTimeout(()=>void poll(),2000);
  }else{
   block(false);
   if(state.phase==='unavailable')button.disabled=true;
   if(state.phase==='complete'&&watching===state.id){readyToLoad=true;await load();}
  }
 }
 async function poll(){
  try{const r=await fetch('/api/blender-refresh',{cache:'no-store'});const state=await r.json();if(!r.ok)throw Error(state.error??'Could not read Blender refresh status.');await show(state);}
  catch(error){label.textContent=String((error as Error).message);if(busy)timer=window.setTimeout(()=>void poll(),3000);}
 }
 button.onclick=async()=>{
  if(readyToLoad)return void load();
  if(busy)return;
  if(['#calculate-paths','#export'].some(s=>document.querySelector<HTMLButtonElement>(s)?.disabled)){label.textContent='Finish the current calculation or export before refreshing Blender.';return;}
  try{
   block(true);label.textContent='Saving paint settings…';await save();
   const r=await fetch('/api/blender-refresh',{method:'POST',headers:{'Content-Type':'application/json','X-Custom-Paint-Request':'1'},body:'{}'});
   const state=await r.json();if(!r.ok){if(r.status===409){await poll();return;}throw Error(state.error??'Blender refresh failed.');}
   await show(state);
  }catch(error){label.textContent=String((error as Error).message);block(false);}
 };
 void poll();
}
