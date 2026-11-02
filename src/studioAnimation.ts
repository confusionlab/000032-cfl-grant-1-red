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
import {resolveSettings,type Preset} from './model';
import type {ProjectSync} from './project-sync';
import type {CameraLayout,CameraSelection,StudioPreferences} from './project-state';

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
    project?:ProjectSync;
  },
) {
  const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
  $("#input-mode").insertAdjacentHTML(
    "beforeend",
    '<option value="sequence">Blender animation</option>',
  );
  $("#input-mode").insertAdjacentHTML(
    "afterend",
    '<select id="animation-library" aria-label="Animation library"><option value="simple">Simple Blender</option><option value="original">Original demos</option></select><select id="demo-scene" aria-label="Animation scene"><option value="dance">Dance · original</option><option value="hug">Kiss · original</option></select><button id="load-animation">Load animation</button><input type="file" id="animation-folder" webkitdirectory multiple hidden>',
  );
  const initialScene = new URLSearchParams(location.search).get("scene");
  if (initialScene === "hug" || initialScene === "dance")
    {$<HTMLSelectElement>("#demo-scene").value = initialScene;$<HTMLSelectElement>('#animation-library').value='original';}
  else {const saved=hooks.project?.get<CameraSelection>('ui/selection');if(saved)$<HTMLSelectElement>('#animation-library').value=saved.library;}
  $('.workbench').insertAdjacentHTML('beforeend','<section id="edit-marks" class="hidden" aria-label="Scene clips and parameter marks"><div id="edit-clips"></div><div id="mark-track" aria-label="Camera cuts on the edit"></div><div class="mark-navigation"><button id="mark-prev">Previous mark</button><select id="parameter-mark" aria-label="Camera parameter mark"></select><button id="mark-next">Next mark</button></div><div id="mark-info"></div></section>');
  $('.stage').insertAdjacentHTML('afterend','<section id="camera-grid" class="camera-grid hidden" aria-label="Camera point grid"></section>');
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
  let libraryLoaded='';
  let requestedIndex=0,seeking=false;
  let gridMode=false;
  let columns=3;
  try{const preferences=JSON.parse(localStorage.getItem('custom-paint-camera-layout/1')??'{}');gridMode=preferences.view==='grid';columns=Math.max(1,Math.min(6,Math.round(preferences.columns)||3));}catch{/* defaults */}
  const savedLayout=hooks.project?.get<CameraLayout>('ui/layout');if(savedLayout){gridMode=savedLayout.view==='grid';columns=savedLayout.columns;}
  let clipboard:Preset|undefined;
  let quickPreviewUrl:string|undefined,fastPreviewHits=0;
  function clearQuickPreview(){const image=$<HTMLImageElement>('#camera-fast-preview');image.classList.add('hidden');image.removeAttribute('src');if(quickPreviewUrl)URL.revokeObjectURL(quickPreviewUrl);quickPreviewUrl=undefined;}
  async function showQuickPreview(mark:PreviewMark,revision:number){
    if(gridMode||engine.renderMode!=='paint')return;
    try{for(const width of [1280,640]){
      const blob=await grid.cachedPreview(mark,width);
      if(revision!==seekVersion||!active||!seeking||gridMode||engine.renderMode!=='paint')return;
      if(!blob)continue;
      clearQuickPreview();quickPreviewUrl=URL.createObjectURL(blob);
      const image=$<HTMLImageElement>('#camera-fast-preview');image.src=quickPreviewUrl;image.classList.remove('hidden');
      $('#canvas-wrap').style.aspectRatio=String(mark.source.resolution[0]/mark.source.resolution[1]);fastPreviewHits++;break;
    }}catch{/* a missing cached raster never blocks the live renderer */}
  }
  let thumbnailEngine:Promise<PaintEngine>|undefined;
  const grid=new CameraGrid($('#camera-grid'),{select:i=>{pause();void seek(i);},request:async(mark,width)=>{
    const profile=profileFor(mark),preset=hooks.presetFor(profile),libraryAssets=assets!;
    const frame=mark.source;
    const key=await previewKey({appearance:profile.appearance,frame:{...frame,parameterMark:undefined,frameRange:undefined},preset,width,samples:4});
    return {key,render:async()=>{
      thumbnailEngine??=(async()=>{
        const paint=new PaintEngine(document.createElement('canvas'),structuredClone(engine.shot));
        paint.suspendPreview=true;paint.renderMode='source';
        try{await paint.load(()=>{});await paint.loadOriginalCanvas();return paint;}catch(error){paint.dispose();thumbnailEngine=undefined;throw error;}
      })();
      const paint=await thumbnailEngine;
      const result=await libraryAssets.frame({...profile,resolution:frame.resolution},frame);
      paint.updatePost(preset.post??{embossStrength:0,embossDirection:0,aberration:0,noise:0,chromaNoise:0});
      for(const layer of paint.shot.layers){paint.updateLayer(layer.name,resolveSettings(preset.global,paint.shot.profiles[layer.profile],preset.scene,preset.layers[layer.name]));paint.setLayerVisible(layer.name,!preset.hiddenLayers?.includes(layer.name));}
      paint.setSequenceFrame(frame,result.data,result.lighting,frame.fps,frame.resolution,result.occluder,result.pigmentLighting,result.seedTriangles,result.topology,result.transmissionLighting);
      try{return await paint.exportPng(width,4,false);}catch(error){if(paint.renderer.getContext().isContextLost()){paint.dispose();thumbnailEngine=undefined;}throw error;}
    }};
  }});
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
    engine.suspendPreview=visible&&gridMode;
    if(visible&&!gridMode)engine.requestRender();
    try{localStorage.setItem('custom-paint-camera-layout/1',JSON.stringify({view:gridMode?'grid':'timeline',columns}));}catch{/* layout is still usable */}
    if(save||!hooks.project?.get('ui/layout'))hooks.project?.set('ui/layout',{view:gridMode?'grid':'timeline',columns});
  }
  $('#camera-timeline').onclick=()=>setGridMode(false,true);
  $('#camera-grid-view').onclick=()=>setGridMode(true,true);
  $('#camera-columns').onchange=()=>{const value=Number($<HTMLInputElement>('#camera-columns').value);columns=Number.isFinite(value)?Math.max(1,Math.min(6,Math.round(value))):3;$<HTMLInputElement>('#camera-columns').value=String(columns);grid.setColumns(columns);setGridMode(gridMode,true);};
  function styleStatus(message:string){$('#camera-style-status').textContent=message;}
  async function copyStyle(){
    if(!previewMarks()||loading||seeking)return;
    hooks.flush();clipboard=structuredClone(hooks.presetFor(profileFor(previewMarks()![index])));
    try{await navigator.clipboard?.writeText(JSON.stringify({schema:'custom-paint-style-clipboard/1',preset:clipboard}));}catch{/* in-app clipboard remains available */}
    styleStatus('Style copied · all layers + post');
  }
  async function pasteStyle(){
    if(!previewMarks()||loading||seeking)return;
    const target=currentMark,targetSession=session;
    let value=clipboard;
    try{const raw=await navigator.clipboard?.readText();if(raw?.length&&raw.length<5_000_000){const data=JSON.parse(raw);if(data.schema==='custom-paint-style-clipboard/1')value=data.preset;}}catch{/* use the in-app copy when system clipboard is unavailable */}
    if(!value){styleStatus('Copy a camera style first');return;}
    if(target!==currentMark||targetSession!==session){styleStatus('Camera changed · paste again on the intended camera');return;}
    try{hooks.applyPreset(structuredClone(value));styleStatus('Style pasted · saved to this camera');grid.refresh();}catch(error){styleStatus(String(error));}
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
    },
    Awaited<ReturnType<AnimationAssets["frame"]>>
  >(
    (t) => t.assets.frame(t.sequence, t.frame),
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
      );
      if (!exporting&&!(gridMode&&previewMarks())) engine.render();
      if (engine.renderer.getContext().isContextLost())
        throw new Error(
          "Chrome lost the graphics context while painting this frame.",
        );
      index = t.index;
      const mark=previewMarks()?.[index];
      hooks.project?.set('ui/selection',{library:$<HTMLSelectElement>('#animation-library').value,scene:t.sequence.id,index,...(mark?{markId:mark.source.parameterMark.markId,cameraId:mark.source.parameterMark.cameraId}:{})});
      if(mark){
        grid.select(index);
        $<HTMLSelectElement>('#parameter-mark').value=String(index);
        $('#mark-track').querySelectorAll('button').forEach((b,i)=>b.classList.toggle('active',i===index));
        $('#mark-info').textContent=`${mark.source.cameraName} · frames ${mark.range.join('–')} · preview ${mark.sample} (source ${mark.source.frame}) · ${mark.source.parameterMark.cameraId?'durable camera '+mark.source.parameterMark.cameraId.slice(-6):'source anchor'}. Arrow keys navigate; Ctrl/Cmd+C / V copy and paste style.`;
      }
      reference();
      $<HTMLInputElement>("#source-frame").value = String(frame.frame);
      $<HTMLInputElement>("#timeline").value = String(index);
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
  function pause() {
    engine.suspendPreview = gridMode&&!!previewMarks();
    playing = false;
    window.clearTimeout(timer);
    $("#play").textContent = "▶";
  }
  async function seek(next: number) {
    if (!selected || !assets || !active) return false;
    const i = Math.max(
      0,
      Math.min(selected.frames.length - 1, Math.round(next)),
    );
    const revision = ++seekVersion;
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
      });
      return committed;
    } catch (e) {
      pause();
      status("Animation error: " + String(e));
      return false;
    } finally {
      if(revision===seekVersion){seeking=false;clearQuickPreview();$('#camera-layout').setAttribute('aria-busy','false');$('.sidebar').removeAttribute('inert');for(const id of ['#camera-copy','#camera-paste'])$<HTMLButtonElement>(id).disabled=false;if(!committed)requestedIndex=index;}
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
    $("#animation-clip").classList.add("hidden");
    $("#motion-test").classList.add("hidden");
    $("#pigment-toggle").classList.toggle(
      "hidden",
      !selected.colorOccluderMesh &&
        !selected.frames.some((f) => f.pigmentLighting),
    );
    const original = selected.appearance === "original-demo/1";
    if(original&&['dance','hug'].includes(selected.id)){
      const url=new URL(location.href);url.searchParams.set('checkpoint','original-demo');url.searchParams.set('scene',selected.id);history.replaceState(null,'',url);
    }
    $(".crumb").textContent =
      selected.label +
      (selected.previewOnly ? " / Camera style previews" : original ? " / Original demo checkpoint" : " / Imported animation");
    $("#export-clip").classList.toggle("hidden",!!selected.previewOnly);
    $<HTMLButtonElement>('#play').disabled=!!selected.previewOnly;
    $('#play').title=selected.previewOnly?'Approval stills: use Previous / Next mark':'Play imported Blender animation';
    showMarks();
    $(".meta").innerHTML = original
      ? "ORIGINAL DEMO / THREE.JS<br>Native camera-relative stroke units.<br>Widths and lengths follow contour distance."
      : "CUSTOM PAINT / THREE.JS<br>Imported source animation.<br>Paint is generated live.";
    reference();
  }
  function reference() {
    if (selected?.appearance !== "original-demo/1") return;
    const frame=selected.frames[index]?.frame;
    const sphere =
      selected.id === "hug" && $<HTMLInputElement>("#pigment-enabled").checked;
    const available=selected.id==='dance'?[1,25,80]:selected.id==='hug'?(sphere?[67,94,120,137]:[94]):[];
    const canCompare=available.includes(frame);
    $<HTMLButtonElement>('[data-view="compare"]').disabled=!canCompare;
    if(!canCompare){$("#canvas-wrap").classList.remove("compare");return;}
    $<HTMLImageElement>("#reference").src =
      `/animation/original/references/${selected.id}-${String(frame).padStart(4,'0')}${sphere?'-sphere':''}.png`;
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
    $("#canvas-wrap").classList.remove("compare");
    $<HTMLSelectElement>("#input-mode").value = "sequence";
    const target =
      selected.id === "dance"
        ? 25
        : selected.id === "hug"
          ? 94
          : selected.frames[0].frame;
    const saved=hooks.project?.get<CameraSelection>('ui/selection');
    let next=Math.max(0,selected.frames.findIndex(f=>f.frame===target));
    if(saved?.scene===selected.id&&saved.library===$<HTMLSelectElement>('#animation-library').value){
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
      const library=$<HTMLSelectElement>('#animation-library').value;
      if (!manifest||libraryLoaded!==library) {
        const r = await fetch("/animation/original.json");
        if (!r.ok)
          throw new Error("Export the original Blender animation cache first.");
        const originals=parseSequenceManifest(await r.json());
        editPreview=null;
        if(library==='simple'){
          const review=await fetch('/camera-review/review.json');
          if(!review.ok)throw new Error('Export Simple Blender camera inputs first.');
          editPreview=buildEditPreview(await review.json(),originals.shots[0]);
        }
        manifest=editPreview?.manifest??originals;
        assets?.clear();
        assets = AnimationAssets.fromUrl(new URL(editPreview?'/camera-review/':'/animation/',location.href).href,editPreview?192*1024*1024:64*1024*1024);
        libraryLoaded=library;
        const select=$<HTMLSelectElement>('#demo-scene');
        select.replaceChildren(...manifest.shots.map(s=>{const o=document.createElement('option');o.value=s.id;o.textContent=s.label;return o;}));
        if(initialScene&&manifest.shots.some(s=>s.id===initialScene))select.value=initialScene;
        else {const saved=hooks.project?.get<CameraSelection>('ui/selection');if(saved&&saved.library===library&&manifest.shots.some(s=>s.id===saved.scene))select.value=saved.scene;}
      }
      await engine.loadOriginalCanvas();
      await choose($<HTMLSelectElement>("#demo-scene").value);
    } catch (e) {
      status(String(e));
    } finally {
      loading = false;
    }
  }
  function leave() {
    clearQuickPreview();
    seekVersion++;seeking=false;$('.sidebar').removeAttribute('inert');$('#camera-layout').setAttribute('aria-busy','false');
    pause();
    queue.invalidate();
    session++;
    if (active) {
      active = false;
      engine.clearSequence();
      hooks.profile(null);
      currentMark=null;$('#edit-marks').classList.add('hidden');
      grid.show(false);$('.stage').classList.remove('hidden');$('#camera-layout').classList.add('hidden');
      engine.suspendPreview=false;
      if(!exporting)for(const id of ['#export','#export-clip'])$<HTMLButtonElement>(id).disabled=false;
      $<HTMLButtonElement>('#play').disabled=false;
      $("#export-clip").classList.add("hidden");
      $<HTMLButtonElement>('[data-view="compare"]').disabled = false;
      $("#animation-clip").classList.remove("hidden");
      $("#motion-test").classList.remove("hidden");
      $("#pigment-toggle").classList.add("hidden");
      $<HTMLInputElement>("#source-frame").disabled = true;
      hooks.layout();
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
  $("#demo-scene").onchange = () => {
    if (active) void choose($<HTMLSelectElement>("#demo-scene").value);
    else {
      $<HTMLSelectElement>("#input-mode").value = "sequence";
      void enter();
    }
  };
  $('#animation-library').onchange=()=>{pause();void enter();};
  $('#parameter-mark').onchange=()=>{pause();void seek(Number($<HTMLSelectElement>('#parameter-mark').value));};
  $('#mark-prev').onclick=()=>{pause();void seek(requestedIndex-1);};
  $('#mark-next').onclick=()=>{pause();void seek(requestedIndex+1);};
  $("#load-animation").onclick = () =>
    $<HTMLInputElement>("#animation-folder").click();
  $<HTMLInputElement>("#animation-folder").onchange = async (e) => {
    try {
      const files = (e.target as HTMLInputElement).files;
      if (!files?.length) return;
      const library = AnimationAssets.fromFiles(files),
        next = parseSequenceManifest(JSON.parse(await library.manifest.text()));
      leave();
      assets?.clear();
      manifest = next;
      editPreview=null;libraryLoaded=$<HTMLSelectElement>('#animation-library').value;
      assets = library.assets;
      $<HTMLSelectElement>("#demo-scene").replaceChildren(
        ...manifest.shots.map((s) => {
          const o = document.createElement("option");
          o.value = s.id;
          o.textContent = s.label;
          return o;
        }),
      );
      await choose(manifest.shots[0].id);
    } catch (e) {
      status(String(e));
    }
  };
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
    reference();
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
    for (const id of ["#import", "#export", "#export-clip"])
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
          `Exporting ${shot.label} · ${i + 1}/${shot.frames.length} · ${width} px · 16 samples`,
        );
        const rgba = await engine.exportRgba(width, 16, false),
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
          samples: 16,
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
      for (const id of ["#import", "#export", "#export-clip"])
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
    enter,
    leave,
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
      if (!active) return false;
      pause();
      void seek(Number($<HTMLInputElement>("#timeline").value));
      return true;
    },
    freeze() {
      clearQuickPreview();
      pause();
      queue.invalidate();
      session++;
    },
    stylesChanged(){grid.refresh();},
    get gridCacheStats(){return {...grid.cache.stats,bytes:grid.cache.byteLength};},
    get fastPreviewHits(){return fastPreviewHits;},
    get assetCacheStats(){return {...assets?.stats,bytes:assets?.byteLength,decodedBytes:assets?.decodedByteLength};},
  };
}
