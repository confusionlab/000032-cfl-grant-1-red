import {
  AnimationAssets,
  LatestFrame,
  parseSequenceManifest,
  type Sequence,
  type SequenceManifest,
  type SequenceFrame,
} from "./sequences";
import { PaintEngine } from "./engine";
import {buildEditPreview, type EditPreview, type PreviewMark} from './simple-edit';
import {cameraStyleId} from './camera-marks';
import {CameraGrid} from './camera-grid';
import {previewKey} from './paint-preview-cache';
import {resolveSettings,type Preset,type Settings} from './model';
import type {ProjectSync} from './project-sync';
import type {CameraLayout,CameraSelection,StudioPreferences} from './project-state';
import {GeometryCache,geometrySeedRequests,geometryIdentity,arrayHash,artifactKey} from './geometry-cache';
import {pathSettings,decodeStrokePaths} from './stroke-path-cache';
import {STUDIO_RENDER_WIDTH, studioRenderSamples} from './render-policy';

export function installAnimationStudio(
  engine: PaintEngine,
  hooks: {
    profile: (s: Sequence | null) => void;
    message: (s: string) => void;
    layout: () => void;
    invalidate: () => void;
    flush: () => void;
    preset?: () => unknown;
    presetFor:(s:Sequence)=>Preset;
    applyPreset:(value:unknown)=>void;
    layerProperties:(name:string)=>Settings;
    applyLayerProperties:(name:string,value:unknown)=>void;
    project?:ProjectSync;
  },
) {
  const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
  $('.workbench').insertAdjacentHTML('beforeend','<section id="edit-marks" class="hidden" aria-label="Scene clips and parameter marks"><div id="edit-clips"></div><div id="mark-track" aria-label="Camera cuts on the edit"></div><div class="mark-navigation"><button id="mark-prev">Previous mark</button><select id="parameter-mark" aria-label="Camera parameter mark"></select><button id="mark-next">Next mark</button></div><div id="mark-info"></div></section>');
  $('.stage').insertAdjacentHTML('afterend','<section id="camera-grid" class="camera-grid hidden" aria-label="Camera point grid"></section>');
  $('#mark-info').insertAdjacentHTML('afterend','<div id="hand-bleed-preview" class="hidden"><label>Bleed timing preview · held pose <input id="hand-bleed-frame" aria-label="Hand bleed source frame" type="range" min="685" max="826" step="1"><output id="hand-bleed-frame-label"></output></label><button id="hand-bleed-reset">Use frame timing</button></div>');
  const bleedSlider=$<HTMLInputElement>('#hand-bleed-frame');
  bleedSlider.oninput=()=>{clearQuickPreview();engine.setHandBleedPreviewFrame(Number(bleedSlider.value));$('#hand-bleed-frame-label').textContent=`Source ${bleedSlider.value}`;};
  $('#hand-bleed-reset').onclick=()=>{clearQuickPreview();engine.setHandBleedPreviewFrame();$('#hand-bleed-frame-label').textContent=`Source ${engine.handBleed?.sourceFrame} · actual frame timing`;};
  $('#canvas-wrap').insertAdjacentHTML('beforeend','<img id="camera-fast-preview" class="hidden" alt="Cached browser paint preview while the frame loads">');
  $('.toolbar').insertAdjacentHTML('beforeend','<div id="camera-layout" class="camera-layout hidden"><div class="segmented" aria-label="Camera view"><button id="camera-timeline" aria-pressed="true" class="active">Timeline</button><button id="camera-grid-view" aria-pressed="false">Grid</button></div><label id="camera-columns-label" class="hidden">Columns <input id="camera-columns" type="number" aria-label="Grid columns" min="1" max="6" value="3"></label><button id="camera-copy" title="Copy all paint settings · Ctrl/Cmd+C">Copy style</button><button id="camera-paste" title="Paste paint settings · Ctrl/Cmd+V">Paste style</button><span id="camera-style-status" role="status" aria-live="polite"></span></div>');
  $("#export").insertAdjacentHTML(
    "beforebegin",
    '<button id="export-clip" class="hidden">Export clip</button><button id="stop-clip" class="hidden">Stop export</button><a id="clip-download" class="primary hidden" download>Download video</a>',
  );
  $("#clock").insertAdjacentHTML(
    "beforebegin",
    '<button id="frame-prev" title="Previous source frame">‹</button><input id="source-frame" type="number" aria-label="Animation frame" style="width:65px" disabled><button id="frame-next" title="Next source frame">›</button>',
  );
  $("#stage-note").insertAdjacentHTML(
    "afterend",
    '<label id="pigment-toggle" class="hidden" style="position:absolute;bottom:38px;left:24px;background:#20252bd9;padding:6px 10px;font-size:12px"><input id="pigment-enabled" type="checkbox" checked> Color-only sphere</label>',
  );
  let manifest: SequenceManifest | null = null,
    assets: AnimationAssets | null = null,
    selected: Sequence | null = null,
    index = 0,
    active = false,
    playing = false,
    timer: number | undefined,
    session = 0,
    loading = false,
    stopClip = false,
    exporting = false,
    seekVersion = 0;
  let editPreview:EditPreview|null=null;
  let currentMark:string|null=null;
  let requestedIndex=0,seeking=false;
  let paintSeekAbort:AbortController|undefined;
  let scrubbing=false,scrubPointer=false;
  const scrubKeys=new Set<string>();
  let scrubTexture:Awaited<ReturnType<AnimationAssets['sourceLighting']>>|null=null;
  let gridMode=false;
  let columns=3;
  const geometryCache=new GeometryCache();
  let calculating=false,cancelCalculation=false;
  $('#camera-layout').insertAdjacentHTML('beforeend','<button id="calculate-paths" title="After exporting Blender camera inputs, prepare full-resolution stroke paths for every camera point">Calculate paths</button><button id="cancel-paths" class="hidden">Stop calculation</button><span id="path-status" role="status" aria-live="polite"></span>');
  const settingsFor=(preset:Preset)=>engine.shot.layers.map(l=>({role:l.id,settings:resolveSettings(preset.global,engine.shot.profiles[l.profile],preset.scene,preset.layers[l.name])}));
  const sourceFrame=(profile:Sequence,frame:SequenceFrame)=>({...frame,parts:frame.parts.map(p=>({...p,role:profile.appearance==='original-demo/1'&&p.name==='combined'?2:p.role}))});
  async function prepareFrame(libraryAssets:AnimationAssets,profile:Sequence,frame:SequenceFrame,resolution:number[],preset:Preset,quality:boolean,width=engine.canvas.width,signal?:AbortSignal){
    signal?.throwIfAborted();
    const result=await libraryAssets.frame({...profile,resolution},frame,signal);
    try{
      signal?.throwIfAborted();
      const prepared=result.seedTriangles&&result.topology?await geometryCache.prepare({data:result.data,triangles:result.seedTriangles,topology:result.topology,frame:sourceFrame(profile,frame),resolution},geometrySeedRequests(settingsFor(preset),quality,Math.floor(frame.frame/profile.fps*profile.fps))):undefined;
      signal?.throwIfAborted();
      const source=await geometryIdentity({data:result.data,triangles:result.seedTriangles??new Uint32Array(),topology:result.topology??[],frame:sourceFrame(profile,frame),resolution});
      signal?.throwIfAborted();
      const light=await Promise.all([result.lighting,result.pigmentLighting,result.transmissionLighting].map(t=>t?arrayHash((t as import('three').DataTexture).image.data!):null));
      signal?.throwIfAborted();
      const pathKeys=new Map(await Promise.all(settingsFor(preset).map(async l=>[engine.shot.layers.find(s=>s.id===l.role)!.name,await artifactKey({version:'stroke-paths/1',source,light,depth:frame.sourceDepthRanges,occluders:frame.colorOccluders,layer:l.role,width,quality,frame:l.settings['Random Seed Per Frame']?Math.floor(frame.frame/profile.fps*profile.fps):0,settings:pathSettings(l.settings)})] as const)));
      signal?.throwIfAborted();
      const paths=new Map<string,ArrayBuffer>();await Promise.all([...pathKeys].map(async([name,key])=>{const buffer=await geometryCache.getArtifact(key,decodeStrokePaths);if(buffer)paths.set(name,buffer);}));
      return {...result,prepared,paths,pathKeys};
    }catch(error){result.lighting.dispose();result.pigmentLighting?.dispose();result.transmissionLighting?.dispose();throw error;}
  }
  $('#cancel-paths').onclick=()=>{cancelCalculation=true;$('#path-status').textContent='Stopping calculation…';};
  $('#calculate-paths').onclick=async()=>{
    const marks=previewMarks();if(!marks||!assets||calculating)return;
    hooks.flush();calculating=true;cancelCalculation=false;
    $<HTMLButtonElement>('#calculate-paths').disabled=true;$('#cancel-paths').classList.remove('hidden');
    const libraryAssets=assets,before=geometryCache.stats.writeFailures;
    const jobs=marks.map((mark,i)=>{const profile=profileFor(mark);return {mark,frame:selected!.frames[i],profile,preset:structuredClone(hooks.presetFor(profile))};});
    let done=0;let paint:PaintEngine|undefined;
    try{
      for(const {mark,frame,profile,preset} of jobs){
        if(cancelCalculation)break;
        $('#path-status').textContent=`Calculating paths · ${done+1}/${jobs.length}`;
        await new Promise(resolve=>setTimeout(resolve,0));
        const width=STUDIO_RENDER_WIDTH;
        const variants=settingsFor(preset).some(l=>l.settings['Random Seed Per Frame'])&&frame.frame!==mark.source.frame?[frame,mark.source]:[frame];
        for(const cacheFrame of variants){
          if(cancelCalculation)break;
          const result=await prepareFrame(libraryAssets,profile,cacheFrame,mark.source.resolution,preset,true,width);
          if(result.paths.size===engine.shot.layers.length){result.lighting.dispose();result.pigmentLighting?.dispose();result.transmissionLighting?.dispose();continue;}
          if(!paint){paint=new PaintEngine(document.createElement('canvas'),structuredClone(engine.shot));paint.suspendPreview=true;paint.renderMode='source';await paint.load(()=>{});await paint.loadOriginalCanvas();}
          for(const layer of paint.shot.layers){paint.updateLayer(layer.name,resolveSettings(preset.global,paint.shot.profiles[layer.profile],preset.scene,preset.layers[layer.name]));paint.setLayerVisible(layer.name,true);}
          paint.renderQuality=true;paint.resize(width);
          paint.setSequenceFrame(sourceFrame(profile,cacheFrame),result.data,result.lighting,profile.fps,mark.source.resolution,result.occluder,result.pigmentLighting,result.seedTriangles,result.topology,result.transmissionLighting,result.prepared);
          paint.useCachedPaths(result.paths);paint.setMode('paint');
          const beforePaths=paint.pathStats.calculations;paint.render(false);geometryCache.stats.pathCalculations+=paint.pathStats.calculations-beforePaths;
          for(const [name,buffer] of paint.captureStrokePaths())if(!result.paths.has(name))await geometryCache.putArtifact(result.pathKeys.get(name)!,buffer);
        }
        if(cancelCalculation)break;done++;
      }
      $('#path-status').textContent=`${cancelCalculation?'Stopped':'Paths ready'} · ${done}/${jobs.length}`+(geometryCache.stats.writeFailures>before?' · PC cache unavailable; kept in this tab':' · saved on PC');
    }catch(error){$('#path-status').textContent='Path calculation failed: '+String(error);}
    finally{paint?.dispose();calculating=false;$<HTMLButtonElement>('#calculate-paths').disabled=false;$('#cancel-paths').classList.add('hidden');}
  };
  try{const preferences=JSON.parse(localStorage.getItem('custom-paint-camera-layout/1')??'{}');gridMode=preferences.view==='grid';columns=Math.max(1,Math.min(6,Math.round(preferences.columns)||3));}catch{/* defaults */}
  const savedLayout=hooks.project?.get<CameraLayout>('ui/layout');if(savedLayout){gridMode=savedLayout.view==='grid';columns=savedLayout.columns;}
  type Clipboard = {schema:'custom-paint-style-clipboard/1';preset:Preset}|{schema:'custom-paint-layer-clipboard/1';layer:string;properties:Settings};
  let clipboard:Clipboard|undefined;
  let selection:{kind:'camera'}|{kind:'layer';name:string}={kind:'camera'};
  let selectionVersion=0;
  $('#camera-copy').insertAdjacentHTML('beforebegin','<span id="copy-selection" aria-live="polite"></span>');
  function syncSelection(){
    const layer=selection.kind==='layer'?selection.name:undefined;
    $('#camera-layout').dataset.selection=layer?'layer':'camera';
    $('#copy-selection').textContent=layer?`Layer: ${layer}`:`Camera point ${index+1}`;
    $('#camera-copy').textContent=layer?'Copy layer':'Copy camera';
    $('#camera-paste').textContent=layer?'Paste layer':'Paste camera';
    $('#camera-copy').title=layer?`Copy ${layer} paint properties · Ctrl/Cmd+C`:'Copy all layers + post + visibility · Ctrl/Cmd+C';
    $('#camera-paste').title=layer?`Paste paint properties onto ${layer} · Ctrl/Cmd+V`:'Paste full camera style · Ctrl/Cmd+V';
    for(const button of document.querySelectorAll<HTMLButtonElement>('[data-select-layer]')){
      const selected=button.dataset.selectLayer===layer;
      button.setAttribute('aria-pressed',String(selected));button.closest('.layer')?.classList.toggle('copy-target',selected);
    }
  }
  function selectLayer(name:string){selection={kind:'layer',name};selectionVersion++;styleStatus('');syncSelection();}
  function selectCamera(){selection={kind:'camera'};selectionVersion++;styleStatus('');syncSelection();}
  syncSelection();
  let quickPreviewUrl:string|undefined,fastPreviewHits=0;
  function clearQuickPreview(){const image=$<HTMLImageElement>('#camera-fast-preview');image.classList.add('hidden');image.removeAttribute('src');if(quickPreviewUrl)URL.revokeObjectURL(quickPreviewUrl);quickPreviewUrl=undefined;}
  async function showQuickPreview(mark:PreviewMark,revision:number){
    if(gridMode||engine.renderMode!=='paint')return;
    try{
      const blob=await grid.cachedPreview(mark);
      if(revision!==seekVersion||!active||!seeking||gridMode||engine.renderMode!=='paint')return;
      if(!blob)return;
      clearQuickPreview();quickPreviewUrl=URL.createObjectURL(blob);
      const image=$<HTMLImageElement>('#camera-fast-preview');image.src=quickPreviewUrl;image.classList.remove('hidden');
      $('#canvas-wrap').style.aspectRatio=String(mark.source.resolution[0]/mark.source.resolution[1]);fastPreviewHits++;
    }catch{/* a missing cached raster never blocks the live renderer */}
  }
  let thumbnailEngine:Promise<PaintEngine>|undefined;
  async function previewRequest(mark:PreviewMark){
    const profile=profileFor(mark),preset=hooks.presetFor(profile),libraryAssets=assets!;
    // Match the timeline's edit-frame seed, including retimed source clips.
    const frame={...mark.source,frame:mark.sample};
    const width=STUDIO_RENDER_WIDTH,samples=studioRenderSamples();
    const key=await previewKey({appearance:profile.appearance,frame:{...frame,parameterMark:undefined,frameRange:undefined},preset,width,samples});
    return {key,render:async(signal?:AbortSignal)=>{
      thumbnailEngine??=(async()=>{
        const paint=new PaintEngine(document.createElement('canvas'),structuredClone(engine.shot));
        paint.suspendPreview=true;paint.renderMode='source';
        try{await paint.load(()=>{});await paint.loadOriginalCanvas();return paint;}catch(error){paint.dispose();thumbnailEngine=undefined;throw error;}
      })();
      const paint=await thumbnailEngine;
      const result=await prepareFrame(libraryAssets,profile,frame,frame.resolution,preset,true,width,signal);
      paint.updatePost(preset.post??{embossStrength:0,embossDirection:0,aberration:0,noise:0,chromaNoise:0});
      for(const layer of paint.shot.layers){paint.updateLayer(layer.name,resolveSettings(preset.global,paint.shot.profiles[layer.profile],preset.scene,preset.layers[layer.name]));paint.setLayerVisible(layer.name,!preset.hiddenLayers?.includes(layer.name));}
      paint.setSequenceFrame(sourceFrame(profile,frame),result.data,result.lighting,profile.fps,frame.resolution,result.occluder,result.pigmentLighting,result.seedTriangles,result.topology,result.transmissionLighting,result.prepared);
      paint.useCachedPaths(result.paths);
      try{return await paint.exportPng(width,samples,false,undefined,signal);}catch(error){if(paint.renderer.getContext().isContextLost()){paint.dispose();thumbnailEngine=undefined;}throw error;}
    }};
  }
  const grid=new CameraGrid($('#camera-grid'),{select:i=>{pause();void seek(i);},request:previewRequest});
  grid.setLiveCanvas(engine.canvas);
  let rasterWrites=0,capturedRevision=-1,storedRevision=-1,captureTimer:number|undefined;
  async function cacheSettledPreview(){
    const revision=engine.previewRevision,mark=previewMarks()?.[index],frameIndex=index,seek=seekVersion;
    const valid=()=>engine.handBleedPreviewFrame===undefined&&engine.previewSettled&&!seeking&&revision===engine.previewRevision&&frameIndex===index&&seek===seekVersion;
    if(!mark||!valid()||capturedRevision===revision)return;
    capturedRevision=revision;
    try{
      const request=await previewRequest(mark);if(!valid())return;
      const blob=await new Promise<Blob|null>(resolve=>engine.canvas.toBlob(resolve,'image/png'));
      if(blob&&valid()){grid.presentPreview(frameIndex,request.key,blob);await grid.cache.put(request.key,blob);rasterWrites++;storedRevision=revision;}
    }catch{/* Optional raster caching never interrupts editing or PC style saves. */}
  }
  engine.onFrame(()=>{
    if(!engine.previewSettled||seeking)return;
    clearQuickPreview();
    if(capturedRevision===engine.previewRevision)return;
    window.clearTimeout(captureTimer);captureTimer=window.setTimeout(()=>void cacheSettledPreview(),150);
  });
  grid.setColumns(columns);
  $<HTMLInputElement>('#camera-columns').value=String(columns);
  function setGridMode(next:boolean,save=false){
    clearQuickPreview();
    gridMode=next;const visible=!!previewMarks();
    $('.stage').classList.toggle('hidden',visible&&gridMode);grid.show(visible&&gridMode);
    $('#camera-layout').classList.toggle('hidden',!visible);
    $('#camera-columns-label').classList.toggle('hidden',!gridMode);
    for(const [id,value] of [['#camera-timeline',!gridMode],['#camera-grid-view',gridMode]] as const){$(id).classList.toggle('active',value);$(id).setAttribute('aria-pressed',String(value));}
    $('#edit-marks').classList.toggle('grid-mode',visible&&gridMode);
    engine.suspendPreview=false;
    try{localStorage.setItem('custom-paint-camera-layout/1',JSON.stringify({view:gridMode?'grid':'timeline',columns}));}catch{/* layout is still usable */}
    if(save||!hooks.project?.get('ui/layout'))hooks.project?.set('ui/layout',{view:gridMode?'grid':'timeline',columns});
  }
  $('#camera-timeline').onclick=()=>setGridMode(false,true);
  $('#camera-grid-view').onclick=()=>setGridMode(true,true);
  $('#camera-columns').onchange=()=>{const value=Number($<HTMLInputElement>('#camera-columns').value);columns=Number.isFinite(value)?Math.max(1,Math.min(6,Math.round(value))):3;$<HTMLInputElement>('#camera-columns').value=String(columns);grid.setColumns(columns);setGridMode(gridMode,true);};
  function styleStatus(message:string){$('#camera-style-status').textContent=message;}
  async function copyStyle(){
    if(!previewMarks()||loading||seeking||exporting)return;
    hooks.flush();
    const copied=selection.kind==='layer'
      ? {schema:'custom-paint-layer-clipboard/1' as const,layer:selection.name,properties:hooks.layerProperties(selection.name)}
      : {schema:'custom-paint-style-clipboard/1' as const,preset:hooks.presetFor(profileFor(previewMarks()![index]))};
    clipboard=structuredClone(copied);
    try{await navigator.clipboard?.writeText(JSON.stringify(copied));}catch{/* in-app clipboard remains available */}
    styleStatus(copied.schema==='custom-paint-layer-clipboard/1'?`${copied.layer} layer copied`:'Camera style copied · all layers + post + visibility');
  }
  async function pasteStyle(){
    if(!previewMarks()||loading||seeking||exporting)return;
    const target=currentMark,targetSession=session,targetSelection=selectionVersion,targetSeek=seekVersion;
    let value=clipboard;
    try{const raw=await navigator.clipboard?.readText();if(raw?.length&&raw.length<5_000_000){const data=JSON.parse(raw);if(data.schema==='custom-paint-style-clipboard/1'||data.schema==='custom-paint-layer-clipboard/1')value=data;}}catch{/* use the in-app copy when system clipboard is unavailable */}
    if(!value){styleStatus('Copy a layer or camera style first');return;}
    if(target!==currentMark||targetSession!==session||targetSelection!==selectionVersion||targetSeek!==seekVersion||seeking||exporting){styleStatus('Selection changed · paste again on the intended target');return;}
    try{
      if(selection.kind==='layer'){
        if(value.schema!=='custom-paint-layer-clipboard/1'){styleStatus('Clipboard contains a camera style · select a camera point to paste');return;}
        hooks.applyLayerProperties(selection.name,structuredClone(value.properties));
        styleStatus(`Layer properties pasted onto ${selection.name} · saved to this camera`);
      }else{
        if(value.schema!=='custom-paint-style-clipboard/1'){styleStatus('Clipboard contains layer properties · select a layer to paste');return;}
        hooks.applyPreset(structuredClone(value.preset));styleStatus('Style pasted · saved to this camera');
      }
      grid.refresh();
    }catch(error){styleStatus(String(error));}
  }
  $('#camera-copy').onclick=()=>void copyStyle();$('#camera-paste').onclick=()=>void pasteStyle();
  $('#view-tabs').addEventListener('click',clearQuickPreview);
  document.addEventListener('keydown',event=>{
    if(!previewMarks()||exporting||$('.toolbar').hasAttribute('inert')||event.altKey||event.target instanceof HTMLElement&&(event.target.isContentEditable||event.target.closest('input,textarea,select')))return;
    if(event.ctrlKey||event.metaKey){
      if(window.getSelection()?.toString())return;
      if(event.key.toLowerCase()==='c'){event.preventDefault();void copyStyle();}
      if(event.key.toLowerCase()==='v'){event.preventDefault();void pasteStyle();}
      return;
    }
    const delta=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:event.key==='ArrowUp'?-(gridMode?columns:1):event.key==='ArrowDown'?(gridMode?columns:1):event.key==='PageUp'?-1:event.key==='PageDown'?1:undefined;
    if(delta!==undefined){event.preventDefault();pause();void seek(requestedIndex+delta);}
    else if(event.key==='Home'||event.key==='End'){event.preventDefault();pause();void seek(event.key==='Home'?0:selected!.frames.length-1);}
  });
  const previewMarks=()=>active&&selected?editPreview?.marks.get(selected.id):undefined;
  function profileFor(mark:PreviewMark):Sequence {
    const s=mark.source;
    return {...selected!,id:cameraStyleId(s.parameterMark),parameterMark:s.parameterMark,librarySource:'simple-blender',
      paintLayers:selected!.paintLayers?.map(l=>({...l,settings:{...l.settings,...(l.roles.some(r=>r===2||r===3)?s.settings:{}),'Value Variation':0}}))};
  }
  function markProfile(mark:PreviewMark){
    const s=mark.source;
    if(currentMark===s.parameterMark.markId)return;
    hooks.flush();
    hooks.profile(profileFor(mark));
    currentMark=s.parameterMark.markId;
  }
  function showMarks(){
    const marks=previewMarks();
    $('#edit-marks').classList.toggle('hidden',!marks);
    if(!marks){setGridMode(gridMode);return;}
    grid.setMarks(marks);setGridMode(gridMode);
    const clips=$('#edit-clips');clips.replaceChildren();
    if(selected?.id==='simple-edit')for(const clip of editPreview!.clips){
      const button=document.createElement('button');button.textContent=`${clip.scene} · ${clip.start}–${clip.endExclusive-1}`;
      button.style.flex=String(clip.endExclusive-clip.start);
      button.onclick=()=>{pause();void seek(marks.findIndex(m=>m.clip===clip));};clips.append(button);
    }
    $<HTMLSelectElement>('#parameter-mark').replaceChildren(...marks.map((m,i)=>{
      const o=document.createElement('option');o.value=String(i);
      const reasons=[...new Set(m.source.parameterMark.anchors.map(a=>a.kind))].join(' + ');
      o.textContent=`${i+1}. ${m.source.scene} · ${m.cut} · ${reasons}`;return o;
    }));
    const rail=$('#mark-track');rail.replaceChildren();
    const start=marks[0].range[0],span=marks.at(-1)!.range[1]+1-start;
    marks.forEach((m,i)=>{
      const b=document.createElement('button');b.textContent='◆';b.title=`${m.source.scene} · cut ${m.cut} · ${m.source.cameraName}`;b.setAttribute('aria-label',`Parameter mark ${i+1} at frame ${m.cut}`);
      b.style.left=`${100*(m.cut-start)/span}%`;b.onclick=()=>{pause();void seek(i);};rail.append(b);
    });
  }
  const status = (s: string) => {
    hooks.message(s);
    $("#stage-note").textContent = s;
  };
  const queue = new LatestFrame<
    {
      sequence: Sequence;
      frame: SequenceFrame;
      assets: AnimationAssets;
      index: number;
      session: number;
      signal:AbortSignal;
    },
    Awaited<ReturnType<typeof prepareFrame>>
  >(
    t=>{const mark=previewMarks()?.[t.index],profile=mark?profileFor(mark):t.sequence;return prepareFrame(t.assets,profile,t.frame,mark?.source.resolution??profile.resolution,hooks.presetFor(profile),engine.renderQuality,engine.canvas.width,t.signal);},
    (result, t) => {
      if (t.session !== session || !active) {
        result.lighting.dispose();
        result.pigmentLighting?.dispose();
        result.transmissionLighting?.dispose();
        return;
      }
      // The kiss couple is one original Main paint source; the crowd stays separate.
      const original = t.sequence.appearance === "original-demo/1";
      const frame = {
        ...t.frame,
        parts: t.frame.parts.map((p) => ({
          ...p,
          role: original && p.name === "combined" ? 2 : p.role,
        })),
      };
      const parameter=previewMarks()?.[t.index];
      if(parameter)markProfile(parameter);
      engine.setSequenceFrame(
        frame,
        result.data,
        result.lighting,
        t.sequence.fps,
        previewMarks()?.[t.index].source.resolution??t.sequence.resolution,
        result.occluder,
        result.pigmentLighting,
        result.seedTriangles,
        result.topology,
        result.transmissionLighting,
        result.prepared,
      );
      scrubTexture?.dispose();scrubTexture=null;
      engine.useCachedPaths(result.paths);
      if (!exporting) engine.render();
      if (engine.renderer.getContext().isContextLost())
        throw new Error(
          "Chrome lost the graphics context while painting this frame.",
        );
      index = t.index;
      syncSelection();
      const mark=previewMarks()?.[index];
      $('#hand-bleed-preview').classList.toggle('hidden',!frame.handBleed);
      if(frame.handBleed){bleedSlider.min=String(frame.handBleed.start);bleedSlider.max=String(frame.handBleed.end);bleedSlider.value=String(Math.max(frame.handBleed.start,Math.min(frame.handBleed.end,frame.handBleed.sourceFrame)));$('#hand-bleed-frame-label').textContent=`Source ${frame.handBleed.sourceFrame} · actual frame timing`;}
      hooks.project?.set('ui/selection',{library:'simple',scene:t.sequence.id,index,...(mark?{markId:mark.source.parameterMark.markId,cameraId:mark.source.parameterMark.cameraId}:{})});
      if(mark){
        grid.select(index);
        $<HTMLSelectElement>('#parameter-mark').value=String(index);
        $('#mark-track').querySelectorAll('button').forEach((b,i)=>b.classList.toggle('active',i===index));
        $('#mark-info').textContent=`${mark.source.cameraName} · frames ${mark.range.join('–')} · preview ${mark.sample} (source ${mark.source.frame}) · ${mark.source.parameterMark.cameraId?'durable camera '+mark.source.parameterMark.cameraId.slice(-6):'source anchor'}. Arrow keys navigate; Ctrl/Cmd+C / V copy and paste style.`;
      }
      $<HTMLInputElement>("#source-frame").value = String(frame.frame);
      if(!scrubbing)$<HTMLInputElement>("#timeline").value = String(index);
      $("#clock").textContent = mark?`Mark ${index+1}/${t.sequence.frames.length}`:
        `${(index / t.sequence.fps).toFixed(2)} s / ${((t.sequence.frames.length - 1) / t.sequence.fps).toFixed(2)} s`;
      status(
        `${t.sequence.label} · frame ${frame.frame} · ${t.sequence.fps} fps source · ${original ? "original-demo paint" : "Custom Paint"} · ${engine.canvas.width} × ${engine.canvas.height}`,
      );
      hooks.layout();
    },
    (r) => {
      r.lighting.dispose();
      r.pigmentLighting?.dispose();
      r.transmissionLighting?.dispose();
    },
  );
  const scrubQueue=new LatestFrame<{
    assets:AnimationAssets;frame:SequenceFrame;resolution:number[];index:number;
  },Awaited<ReturnType<AnimationAssets['sourceLighting']>>>(
    t=>t.assets.sourceLighting(t.resolution,t.frame),
    (texture,t)=>{
      if(!scrubbing){texture.dispose();return;}
      const previous=scrubTexture;scrubTexture=texture;
      engine.showSourcePreview(texture,t.resolution);previous?.dispose();
      $('#canvas-wrap').style.aspectRatio=String(t.resolution[0]/t.resolution[1]);
      $('#timeline').dataset.previewIndex=String(t.index);
      $<HTMLInputElement>('#source-frame').value=String(t.frame.frame);
      $('#clock').textContent=`Source ${t.index+1}/${selected!.frames.length}`;
      status('Source preview · release the timeline to paint');
    },
    texture=>texture.dispose(),
  );
  function stopScrubbing(){
    scrubbing=false;scrubPointer=false;scrubKeys.clear();scrubQueue.invalidate();
    delete $('#timeline').dataset.scrubbing;delete $('#timeline').dataset.previewIndex;
  }
  function finishScrubbing(){
    if(!scrubbing)return;
    void seek(requestedIndex);
  }
  const scrubLine=$<HTMLInputElement>('#timeline');
  scrubLine.addEventListener('pointerdown',()=>{scrubPointer=true;});
  for(const event of ['pointerup','pointercancel'])window.addEventListener(event,()=>{scrubPointer=false;finishScrubbing();});
  scrubLine.addEventListener('change',()=>{if(!scrubPointer&&!scrubKeys.size)finishScrubbing();});
  scrubLine.addEventListener('keydown',event=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End','PageUp','PageDown'].includes(event.key))scrubKeys.add(event.key);});
  scrubLine.addEventListener('keyup',event=>{scrubKeys.delete(event.key);if(!scrubKeys.size)finishScrubbing();});
  scrubLine.addEventListener('blur',finishScrubbing);
  function scrubTimeline(){
    if(!selected||!assets||!active||exporting)return false;
    if(!scrubbing){
      pause();hooks.flush();paintSeekAbort?.abort();queue.invalidate();session++;seekVersion++;
      clearQuickPreview();if(gridMode)setGridMode(false,true);
      scrubbing=true;seeking=true;engine.showSourcePreview();
      scrubLine.dataset.scrubbing='true';
      $('#camera-layout').setAttribute('aria-busy','true');$('.sidebar').setAttribute('inert','');
      for(const id of ['#camera-copy','#camera-paste','#export','#export-clip'])$<HTMLButtonElement>(id).disabled=true;
    }
    requestedIndex=Math.max(0,Math.min(selected.frames.length-1,Math.round(Number(scrubLine.value))));
    const mark=previewMarks()?.[requestedIndex],frame=selected.frames[requestedIndex];
    status('Loading source preview · release the timeline to paint');
    void scrubQueue.request({assets,frame,resolution:mark?.source.resolution??selected.resolution,index:requestedIndex})
      .catch(error=>{if(scrubbing)status('Source preview unavailable: '+String(error));});
    return true;
  }
  function pause() {
    engine.suspendPreview = false;
    playing = false;
    window.clearTimeout(timer);
    $("#play").textContent = "▶";
  }
  async function seek(next: number) {
    if (!selected || !assets || !active) return false;
    stopScrubbing();
    selectCamera();
    const i = Math.max(
      0,
      Math.min(selected.frames.length - 1, Math.round(next)),
    );
    const revision = ++seekVersion;
    paintSeekAbort?.abort();const controller=new AbortController();paintSeekAbort=controller;
    requestedIndex=i;seeking=true;
    clearQuickPreview();const cachedMark=previewMarks()?.[i];if(cachedMark)void showQuickPreview(cachedMark,revision);
    $('#camera-layout').setAttribute('aria-busy','true');$('.sidebar').setAttribute('inert','');
    for(const id of ['#camera-copy','#camera-paste'])$<HTMLButtonElement>(id).disabled=true;
    let committed = false;
    for (const id of ["#export", "#export-clip"])
      $<HTMLButtonElement>(id).disabled = true;
    status(`Loading ${selected.label}, frame ${selected.frames[i].frame}…`);
    try {
      committed = await queue.request({
        sequence: selected,
        frame: selected.frames[i],
        assets,
        index: i,
        session,
        signal:controller.signal,
      });
      return committed;
    } catch (e) {
      engine.clearSourcePreview();scrubTexture?.dispose();scrubTexture=null;
      pause();
      status("Animation error: " + String(e));
      return false;
    } finally {
      if(revision===seekVersion){seeking=false;if(!committed||engine.renderMode!=='paint'||engine.previewSettled)clearQuickPreview();$('#camera-layout').setAttribute('aria-busy','false');$('.sidebar').removeAttribute('inert');for(const id of ['#camera-copy','#camera-paste'])$<HTMLButtonElement>(id).disabled=false;if(!committed)requestedIndex=index;}
      if (revision === seekVersion && !exporting)
        for (const id of ["#export", "#export-clip"])
          $<HTMLButtonElement>(id).disabled = !committed;
    }
  }
  function configure() {
    if (!selected) return;
    const frames = selected.frames;
    const input = $<HTMLInputElement>("#source-frame");
    input.disabled = false;
    input.min = String(frames[0].frame);
    input.max = String(frames.at(-1)!.frame);
    input.step = "1";
    const line = $<HTMLInputElement>("#timeline");
    line.min = "0";
    line.max = String(frames.length - 1);
    line.step = "1";
    line.setAttribute('aria-label',selected.previewOnly?'Camera mark preview':'Animation time');
    $("#pigment-toggle").classList.toggle(
      "hidden",
      !selected.colorOccluderMesh &&
        !selected.frames.some((f) => f.pigmentLighting),
    );
    $("#export-clip").classList.toggle("hidden",!!selected.previewOnly);
    $<HTMLButtonElement>('#play').disabled=!!selected.previewOnly;
    $('#play').title=selected.previewOnly?'Approval stills: use Previous / Next mark':'Play imported Blender animation';
    showMarks();
    $(".meta").innerHTML = "SIMPLE BLENDER / 00_EDIT<br>Native camera-relative stroke units.<br>Paint is generated live from the exported source.";
  }
  async function choose(id: string) {
    if (!manifest || !assets) return;
    pause();
    queue.invalidate();
    session++;
    currentMark=null;
    selected = manifest.shots.find((s) => s.id === id) ?? manifest.shots[0];
    active = true;
    engine.playing = false;
    engine.setMode(
      new URLSearchParams(location.search).get("view") === "source"
        ? "source"
        : hooks.project?.get<StudioPreferences>('ui/studio')?.view==='source'?'source':'paint',
    );
    if(!previewMarks())hooks.profile(selected);
    configure();
    document
      .querySelectorAll<HTMLElement>("[data-view]")
      .forEach((b) =>
        b.classList.toggle("active", b.dataset.view === engine.renderMode),
      );
    const saved=hooks.project?.get<CameraSelection>('ui/selection');
    let next=0;
    if(saved?.scene===selected.id&&saved.library==='simple'){
      const marks=previewMarks();const direct=marks?.findIndex(m=>m.source.parameterMark.markId===saved.markId)??-1;
      const same=marks?.map((m,i)=>({m,i})).filter(({m})=>m.source.parameterMark.cameraId===saved.cameraId).sort((a,b)=>Math.abs(a.i-saved.index)-Math.abs(b.i-saved.index))[0]?.i;
      next=direct>=0?direct:same??Math.min(saved.index,selected.frames.length-1);
    }
    await seek(next);
  }
  async function enter() {
    if (loading) return;
    loading = true;
    try {
      if (!manifest) {
        const r = await fetch('/animation/original.json');
        if (!r.ok) throw new Error('Export the Blender paint assets first.');
        const originals = parseSequenceManifest(await r.json());
        const review = await fetch('/camera-review/review.json');
        if (!review.ok) throw new Error('Export Simple Blender camera inputs first.');
        editPreview = buildEditPreview(await review.json(), originals.shots[0]);
        manifest = {...editPreview.manifest, shots: editPreview.manifest.shots.filter(s => s.id === 'simple-edit')};
        if (!manifest.shots.length) throw new Error('Simple Blender 00_EDIT is missing from the camera export.');
        assets = AnimationAssets.fromUrl(new URL('/camera-review/', location.href).href, 192*1024*1024);
      }
      await engine.loadOriginalCanvas();
      await choose('simple-edit');
    } catch (e) {
      status(String(e));
    } finally {
      loading = false;
    }
  }
  async function tick() {
    if (!playing || !selected) return;
    const started = performance.now();
    const ok = await seek((index + 1) % selected.frames.length);
    if (!playing || !ok) return;
    timer = window.setTimeout(
      () => void tick(),
      Math.max(0, 1000 / selected.fps - (performance.now() - started)),
    );
  }
  $('#parameter-mark').onchange=()=>{pause();void seek(Number($<HTMLSelectElement>('#parameter-mark').value));};
  $('#mark-prev').onclick=()=>{pause();void seek(requestedIndex-1);};
  $('#mark-next').onclick=()=>{pause();void seek(requestedIndex+1);};
  $("#frame-prev").onclick = () => {
    pause();
    void seek(requestedIndex - 1);
  };
  $("#frame-next").onclick = () => {
    pause();
    void seek(requestedIndex + 1);
  };
  const commitSourceFrame = () => {
    pause();
    if (selected) {
      const value = Number($<HTMLInputElement>("#source-frame").value);
      const nearest = selected.frames.reduce(
        (best, f, i) =>
          Math.abs(f.frame - value) <
          Math.abs(selected!.frames[best].frame - value)
            ? i
            : best,
        0,
      );
      void seek(nearest);
    }
  };
  $<HTMLInputElement>("#source-frame").onchange=commitSourceFrame;
  $<HTMLInputElement>("#source-frame").onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();commitSourceFrame();}};
  $("#pigment-enabled").onchange = () => {
    hooks.invalidate();
    engine.setPigmentOccluders($<HTMLInputElement>("#pigment-enabled").checked);
  };
  $("#stop-clip").onclick = () => {
    stopClip = true;
    status("Stopping after this frame is saved…");
  };
  $("#export-clip").onclick = async () => {
    if (!active || !selected || selected.previewOnly || exporting) return;
    const shot = selected,
      initial = index,
      oldWidth = engine.canvas.width,
      oldQuality = engine.renderQuality,
      sink = "http://127.0.0.1:5176";
    hooks.flush();
    hooks.invalidate();
    exporting = true;
    pause();
    engine.suspendPreview = true;
    queue.invalidate();
    session++;
    stopClip = false;
    let finalMessage = "";
    for (const part of [".toolbar", ".footer", ".sidebar", "#pigment-toggle"])
      $(part).setAttribute("inert", "");
    for (const id of ["#export", "#export-clip"])
      $<HTMLButtonElement>(id).disabled = true;
    $("#stop-clip").classList.remove("hidden");
    $("#clip-download").classList.add("hidden");
    try {
      try {
        const r = await fetch(sink + "/status");
        if (!r.ok) throw new Error();
        const state = await r.json();
        if (state.status === "encoding")
          throw new Error("The previous clip is still encoding.");
      } catch {
        throw new Error(
          "Start the local video exporter with Start-CustomPaint.ps1, then retry.",
        );
      }
      let done = 0;
      const start = performance.now(),
        width = shot.resolution[0],
        name = `CustomPaint_original_${shot.id}_${Date.now()}.mp4`;
      for (let i = 0; i < shot.frames.length; i++) {
        if (!(await seek(i)))
          throw new Error("Animation frame could not be loaded.");
        status(
          `Exporting ${shot.label} · ${i + 1}/${shot.frames.length} · ${width} px · ${studioRenderSamples()} samples`,
        );
        const rgba = await engine.exportRgba(width, studioRenderSamples(), false),
          response = await fetch(
            `${sink}/rawframes/${shot.id}/${String(i).padStart(4, "0")}.rgba`,
            { method: "POST", body: rgba },
          );
        if (!response.ok) throw new Error("Could not save rendered frame.");
        done++;
        if (stopClip) break;
      }
      const r = await fetch(sink + "/finish", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          schema: "custom-paint-video/1",
          format: "rgba",
          pigmentEnabled: engine.pigmentField.enabled,
          name,
          width,
          height: engine.canvas.height,
          samples: studioRenderSamples(),
          source: manifest?.source,
          appearance: shot.appearance,
          inputs: shot.frames.slice(0,done).map(f=>({frame:f.frame,geometry:f.geometry,topology:f.sourceTopology,lighting:f.transmissionLighting??f.originalLighting??f.lighting,pigmentLighting:f.pigmentLighting})),
          preset: hooks.preset?.(),
          shots: [
            {
              id: shot.id,
              label: shot.label,
              fps: shot.fps,
              frames: done,
              frameRange: [shot.frames[0].frame, shot.frames[done - 1].frame],
            },
          ],
          elapsedSeconds: (performance.now() - start) / 1000,
        }),
      });
      if (!r.ok) throw new Error("Video encoding could not start.");
      status(`Encoding ${done} painted frames…`);
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500));
        const response = await fetch(sink + "/status");
        if (!response.ok) throw new Error("Video exporter disconnected.");
        const result = await response.json();
        if (result.status === "failed") throw new Error(result.error);
        if (result.status === "complete" && result.videos?.includes(name))
          break;
      }
      const link = $<HTMLAnchorElement>("#clip-download");
      link.href = sink + "/videos/" + name;
      link.download = name;
      link.classList.remove("hidden");
      finalMessage = `Video ready · ${done} frames · ${width} px · original ${shot.fps} fps motion`;
    } catch (e) {
      finalMessage = "Export failed: " + String(e);
    } finally {
      engine.renderQuality = oldQuality;
      engine.resize(oldWidth);
      await seek(initial);
      for (const part of [".toolbar", ".footer", ".sidebar", "#pigment-toggle"])
        $(part).removeAttribute("inert");
      for (const id of ["#export", "#export-clip"])
        $<HTMLButtonElement>(id).disabled = false;
      $("#stop-clip").classList.add("hidden");
      exporting = false;
      engine.suspendPreview = false;
      status(finalMessage);
    }
  };
  return {
    get active() {
      return active;
    },
    get selected() {
      return selected;
    },
    get index() {
      return index;
    },
    get cameraPoint() {
      const mark=previewMarks()?.[index];
      // Clip export uses the edit's FPS and trims, never sparse approval stills.
      if(!mark?.clip||seeking||scrubbing||exporting)return null;
      return {markId:mark.source.parameterMark.markId,editRange:[...mark.range],fps:selected!.fps};
    },
    enter,
    selectLayer,
    syncSelection,
    pause,
    play() {
      if (!active) return false;
      if(selected?.previewOnly){status('Approval stills only: use Previous / Next mark. Full animation waits for style approval.');return true;}
      playing = !playing;
      engine.suspendPreview = playing;
      $("#play").textContent = playing ? "Ⅱ" : "▶";
      if (playing) void tick();
      else pause();
      return true;
    },
    timeline() {
      return scrubTimeline();
    },
    freeze() {
      paintSeekAbort?.abort();
      stopScrubbing();engine.clearSourcePreview();scrubTexture?.dispose();scrubTexture=null;
      clearQuickPreview();
      pause();
      queue.invalidate();
      session++;
    },
    stylesChanged(){if(!seeking)clearQuickPreview();grid.refresh();},
    get gridCacheStats(){return {...grid.cache.stats,bytes:grid.cache.byteLength,timelineWrites:rasterWrites,timelineRevision:storedRevision};},
    get fastPreviewHits(){return fastPreviewHits;},
    get assetCacheStats(){return {...assets?.stats,bytes:assets?.byteLength,decodedBytes:assets?.decodedByteLength};},
    get geometryCacheStats(){return {...geometryCache.stats};},
  };
}
