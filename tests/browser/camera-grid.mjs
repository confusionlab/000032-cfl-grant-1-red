/** Hardware E2E using the documented isolated Chrome workflow. No artist files
 * or normal browser profile are changed. Requires the real private source cache.
 * Run: node tests/browser/camera-grid.mjs [http://127.0.0.1:5173]
 */
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
const url = process.argv[2] ?? "http://127.0.0.1:5173";
const scrubOnly=process.argv.includes('--scrub-only');
const previewOnly=process.argv.includes('--preview-only');
const mainLayerOnly=process.argv.includes('--main-layer-only');
const cameraClipOnly=process.argv.includes('--camera-clip-only');
const handBleedOnly=process.argv.includes('--hand-bleed-only');
const persistenceInfo = await (
  await fetch(new URL("/api/project-state", url))
).json();
assert.equal(
  persistenceInfo.storage?.testStore,
  true,
  "Run browser edits against an isolated CUSTOM_PAINT_DATA_DIR, never the artist Drive store.",
);
const chrome =
  process.env.CAMERA_TEST_CHROME ??
  "C:/Program Files/Google/Chrome/Application/chrome.exe";
const directory = path.resolve(
  "local/camera-review/e2e",
  new Date().toISOString().replace(/[:.]/g, "-"),
);
await fs.mkdir(directory, { recursive: true });
const profile = path.join(directory, "chrome");
const log = await fs.open(path.join(directory, "chrome.log"), "a");
const child = spawn(
  chrome,
  [
    "--headless=new",
    "--use-angle=d3d11",
    "--force-high-performance-gpu",
    "--disable-software-rasterizer",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-timer-throttling",
    "--remote-debugging-port=0",
    "--remote-debugging-address=127.0.0.1",
    `--user-data-dir=${profile}`,
    "about:blank",
  ],
  { windowsHide: true, stdio: ["ignore", log.fd, log.fd] },
);
const report = { url, directory, checks: [], errors: [] };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let websocket,
  nextId = 1;
const pending = new Map();
const browserErrors = [];
async function until(get, description, timeout = 120000) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    const value = await get();
    if (value) return value;
    await sleep(250);
  }
  throw new Error("Timed out: " + description);
}
function cdp(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error("CDP timeout: " + method));
    }, 45000);
    pending.set(id, {
      resolve: (v) => {
        clearTimeout(timer);
        resolve(v);
      },
      reject: (e) => {
        clearTimeout(timer);
        reject(e);
      },
    });
    websocket.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const result = await cdp("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (result.exceptionDetails)
    throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
}
const ready = () =>
  until(
    () =>
      evaluate(
        '!!window.customPaint && document.querySelector("#camera-layout").getAttribute("aria-busy")!=="true"',
      ),
    "Studio ready",
  );
const click = (selector) =>
  evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
const setInput = (selector,value,event='input') => evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event(${JSON.stringify(event)},{bubbles:true}));})()`);
async function key(key, code, modifiers = 0) {
  await evaluate("document.activeElement?.blur()");
  await cdp("Input.dispatchKeyEvent", {
    type: "keyDown",
    key,
    code,
    modifiers,
  });
  await cdp("Input.dispatchKeyEvent", {
    type: "keyUp",
    key,
    code,
    modifiers: 0,
  });
}
async function screenshot(name) {
  const result = await cdp("Page.captureScreenshot", { format: "png" });
  await fs.writeFile(
    path.join(directory, name + ".png"),
    Buffer.from(result.data, "base64"),
  );
}
function check(name, details) {
  report.checks.push({ name, details });
  console.log("PASS", name, JSON.stringify(details ?? ""));
}
async function waitIndex(index) {
  await until(
    () =>
      evaluate(
        `window.customPaint?.animation.index===${index}&&document.querySelector('#camera-layout').getAttribute('aria-busy')==='false'`,
      ),
    "camera " + index,
  );
}
async function waitCard(index, width) {
  await until(
    () =>
      evaluate(
        `(()=>{const c=document.querySelectorAll('.camera-card')[${index}];return c?.dataset.state==='ready'&&c.querySelector('img').naturalWidth===${width};})()`,
      ),
    "paint thumbnail " + index,
  );
}
async function testTimelineScrub(){
  await until(()=>evaluate('!customPaint.engine.stateDirty'),'initial paint ready');
  await evaluate(`(()=>{
    const e=customPaint.engine;
    window.scrubCheck={calls:0,fetches:[],paths:e.pathStats.calculations,geometry:{...e.geometryStats},setFrame:e.setSequenceFrame,fetch:window.fetch};
    e.setSequenceFrame=function(...args){scrubCheck.calls++;return scrubCheck.setFrame.apply(this,args);};
    window.fetch=function(...args){if(document.querySelector('#timeline').dataset.scrubbing==='true')scrubCheck.fetches.push(String(args[0]));return scrubCheck.fetch.apply(window,args);};
    document.querySelector('#timeline').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
  })()`);
  try{
    await setInput('#timeline','1');
    await until(()=>evaluate('document.querySelector("#timeline").dataset.previewIndex==="1"'),'first source scrub image');
    await evaluate(`(()=>{const line=document.querySelector('#timeline');for(const value of [4,8,2]){line.value=String(value);line.dispatchEvent(new Event('input',{bubbles:true}));}line.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await until(()=>evaluate('document.querySelector("#timeline").dataset.previewIndex==="2"'),'latest source scrub image');
    const source=await evaluate(`({active:customPaint.engine.sourcePreviewActive,mode:customPaint.engine.renderMode,width:customPaint.engine.canvas.width,calls:scrubCheck.calls,paths:customPaint.engine.pathStats.calculations,geometry:customPaint.engine.geometryStats,baseline:scrubCheck,overlay:!document.querySelector('#camera-fast-preview').classList.contains('hidden')})`);
    assert.equal(source.active,true);assert.equal(source.mode,'paint');assert.equal(source.width,4096);
    assert.equal(source.calls,0);assert.equal(source.paths,source.baseline.paths);assert.deepEqual(source.geometry,source.baseline.geometry);assert.equal(source.overlay,false);
    assert.ok(!source.baseline.fetches.some(url=>/\.bin(?:$|\?)|geometry-cache/.test(url)),JSON.stringify(source.baseline.fetches));
    await screenshot('source-only-timeline-scrub');
    check('timeline drag shows full-resolution source without geometry loads, paths or paint commits',{calls:source.calls,fetches:source.baseline.fetches});
    await evaluate('window.dispatchEvent(new PointerEvent("pointerup"))');await waitIndex(2);
    assert.equal(await evaluate('customPaint.engine.sourcePreviewActive'),false);
    assert.equal(await evaluate('scrubCheck.calls'),1);
    check('pointer release paints only the final requested camera');
    // Native ranges emit change for repeated arrow keys; wait for keyup to paint.
    await evaluate(`document.querySelector('#timeline').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))`);
    await setInput('#timeline','3');await evaluate(`document.querySelector('#timeline').dispatchEvent(new Event('change'))`);
    await until(()=>evaluate('document.querySelector("#timeline").dataset.previewIndex==="3"'),'keyboard source scrub');
    assert.equal(await evaluate('scrubCheck.calls'),1);
    await evaluate(`document.querySelector('#timeline').dispatchEvent(new KeyboardEvent('keyup',{key:'ArrowRight'}))`);await waitIndex(3);
    assert.equal(await evaluate('scrubCheck.calls'),2);
    // Cancelling or leaving the slider must also restore the requested view.
    await setInput('#timeline','0');await evaluate('window.dispatchEvent(new PointerEvent("pointercancel"))');await waitIndex(0);
    assert.equal(await evaluate('customPaint.engine.sourcePreviewActive'),false);
    await click('[data-view="source"]');
    await setInput('#timeline','1');await evaluate(`document.querySelector('#timeline').dispatchEvent(new Event('blur'))`);await waitIndex(1);
    assert.equal(await evaluate('customPaint.engine.renderMode'),'source');
    assert.equal(await evaluate('customPaint.engine.sourcePreviewActive'),false);
    await setInput('#timeline','0','change');
    // A change without preceding input is not a scrub; request the mark normally.
    await evaluate(`document.querySelector('#parameter-mark').value='0';document.querySelector('#parameter-mark').dispatchEvent(new Event('change'))`);await waitIndex(0);
    await click('[data-view="paint"]');
    check('keyboard completion, pointer cancellation and blur restore the selected Paint/Source mode');
  }finally{
    await evaluate('customPaint.engine.setSequenceFrame=scrubCheck.setFrame;window.fetch=scrubCheck.fetch;delete window.scrubCheck');
  }
}
async function testAccuratePreview(){
  const settled=()=>until(()=>evaluate('customPaint.engine.previewSettled'),'final-quality paint',180000);
  await settled();
  await until(()=>evaluate('customPaint.animation.gridCacheStats.timelineWrites>0'),'cached final-quality paint');
  await evaluate(`window.previewPixels=async blob=>{const bitmap=await createImageBitmap(blob),c=document.createElement('canvas');c.width=bitmap.width;c.height=bitmap.height;const ctx=c.getContext('2d',{willReadFrequently:true});ctx.drawImage(bitmap,0,0);bitmap.close();return ctx.getImageData(0,0,c.width,c.height).data;};
    window.comparePreview=async()=>{const before=await new Promise(r=>customPaint.engine.canvas.toBlob(r,'image/png')),reference=await customPaint.engine.exportPng(4096,undefined,true,(done,total)=>window.previewExportSamples=total),a=await previewPixels(before),b=await previewPixels(reference);let max=0,squared=0;for(let i=0;i<a.length;i++){const d=Math.abs(a[i]-b[i]);max=Math.max(max,d);squared+=d*d;}return {max,rmse:Math.sqrt(squared/a.length)};};`);
  const baseline=await evaluate('comparePreview()');
  assert.equal(baseline.max,0,JSON.stringify(baseline));
  assert.equal(await evaluate('customPaint.engine.previewSampleLimit'),3);
  assert.equal(await evaluate('window.previewExportSamples'),3);
  check('settled 4K preview is pixel-identical to the 3-sample PNG export',baseline);
  await settled();
  const before=await evaluate('({samples:customPaint.engine.previewStats.sampleDraws,paths:customPaint.engine.pathStats.calculations})');
  await setInput('#scope','POST','change');
  await setInput('[data-post="noise"]','0.012');await settled();
  const after=await evaluate('({samples:customPaint.engine.previewStats.sampleDraws,paths:customPaint.engine.pathStats.calculations})');
  assert.deepEqual(after,before,'Post controls must reuse the accumulated image without a single paint sample or path calculation');
  const post=await evaluate('comparePreview()');assert.equal(post.max,0,JSON.stringify(post));
  check('post editing reuses the film instantly and remains pixel-identical to export',post);
  await settled();await setInput('[data-post="noise"]','0');await settled();
  await setInput('#scope','LAYER','change');
  const slider=async view=>{
    await settled();
    const response=await evaluate(`(async()=>{
      const e=customPaint.engine,input=document.querySelector('[data-key="Max Stroke Width"]'),base=Number(input.value),samples=e.previewStats.sampleDraws,uploads=e.geometryStats.seedUploads;let intermediate=false;
      for(let i=1;i<=12;i++){input.value=String(base+i*.003);input.dispatchEvent(new Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,16));if(i<12&&e.settings.get('Red')['Max Stroke Width']!==base)intermediate=true;}
      return {intermediate,draws:e.previewStats.sampleDraws-samples,uploads:e.geometryStats.seedUploads-uploads,base,target:base+.036,parent:e.canvas.parentElement.className};
    })()`);
    assert.equal(response.intermediate,true,'The slider must update before dragging stops');assert.ok(response.draws>0,'Paint must draw during continuous inputs');assert.equal(response.uploads,0,'Size edits must retain exactly the same seed textures');
    await until(()=>evaluate(`Math.abs(customPaint.engine.settings.get('Red')['Max Stroke Width']-${response.target})<.00001`),'latest slider value applied');await settled();
    const pixels=await evaluate('comparePreview()');assert.equal(pixels.max,0,JSON.stringify(pixels));
    check(view+' sliders update during dragging, reuse seeds and finish pixel-identical to export',{...response,pixels});
    await settled();await setInput('[data-key="Max Stroke Width"]',String(response.base));
    await until(()=>evaluate(`customPaint.engine.settings.get('Red')['Max Stroke Width']===${response.base}`),'slider size restored');await settled();
  };
  await slider('timeline');
  await evaluate('customPaint.set("Red","Random Seed Per Frame",true)');
  await until(()=>evaluate('customPaint.engine.settings.get("Red")["Random Seed Per Frame"]===true'),'random seed edit applied');await settled();
  const random=await evaluate('comparePreview()');assert.equal(random.max,0,JSON.stringify(random));
  await settled();
  await until(()=>evaluate('customPaint.animation.gridCacheStats.timelineRevision===customPaint.engine.previewRevision'),'cached randomized final preview');
  await evaluate(`(async()=>{window.exactTimelineBlob=await new Promise(r=>customPaint.engine.canvas.toBlob(r,'image/png'));})()`);
  const hits=await evaluate('customPaint.animation.fastPreviewHits');
  await click('#mark-next');await waitIndex(1);await settled();
  await click('#mark-prev');await waitIndex(0);
  await until(()=>evaluate(`customPaint.animation.fastPreviewHits>${hits}`),'instant cached camera display');
  await setInput('#camera-columns','1','change');await click('#camera-grid-view');await waitCard(0,4096);
  const grid=await evaluate(`(async()=>{const a=await previewPixels(exactTimelineBlob),b=await previewPixels(await(await fetch(document.querySelector('.camera-card img').src)).blob());let max=0;for(let i=0;i<a.length;i++)max=Math.max(max,Math.abs(a[i]-b[i]));return {max,hits:customPaint.animation.fastPreviewHits,cache:customPaint.animation.gridCacheStats};})()`);
  assert.equal(grid.max,0,JSON.stringify(grid));
  check('timeline and grid reuse identical 4K pixels including edit-frame random seeds',grid);
  assert.equal(await evaluate('customPaint.engine.canvas.closest(".camera-card")?.dataset.index'),'0');
  await slider('grid');
  await screenshot('accurate-cached-preview');
  await click('#camera-timeline');await settled();
  assert.equal(await evaluate('customPaint.engine.canvas.parentElement.id'),'canvas-wrap');
  await evaluate('customPaint.set("Red","Random Seed Per Frame",false);delete window.previewPixels;delete window.comparePreview;delete window.exactTimelineBlob');
  await until(()=>evaluate('customPaint.engine.settings.get("Red")["Random Seed Per Frame"]===false'),'random seed setting restored');
  await settled();
  await setInput('#camera-columns','3','change');
}
async function testMainCharacters(){
  const settled=()=>until(()=>evaluate('customPaint.engine.previewSettled'),'main character paint',180000);
  assert.match(await evaluate('document.querySelector("[data-select-layer=Red]").textContent'),/Red \+ Black/);
  const point=await evaluate(`customPaint.animation.selected.frames.findIndex(f=>f.cameraName==='SH030_Exit.Camera.Black')`);
  assert.ok(point>=0);
  await setInput('#parameter-mark',String(point),'change');await waitIndex(point);await settled();
  const source=await evaluate(`({parts:customPaint.animation.selected.frames[customPaint.animation.index].parts,roles:[...customPaint.engine.roleMap.values()],partitions:[...customPaint.engine.roleMap.keys()].map(m=>m.userData.paintPartition),strokes:customPaint.engine.layers.map(l=>({name:l.description.name,count:l.mesh.geometry.instanceCount}))})`);
  assert.ok(source.parts.some(p=>/Black\.Control\.Black/.test(p.name)&&p.role===2));
  assert.ok(!source.parts.some(p=>p.role===3),'The Black close-up contains no crowd');
  assert.deepEqual(source.roles,source.parts.map(p=>p.role));
  assert.equal(source.partitions[source.parts.findIndex(p=>p.role===2)],1);
  assert.ok(source.strokes.find(l=>l.name==='Red').count>0);
  assert.equal(source.strokes.find(l=>l.name==='Black').count,0);
  await evaluate(`window.mainLayerHash=async()=>{const e=customPaint.engine,c=document.createElement('canvas');c.width=e.canvas.width;c.height=e.canvas.height;const ctx=c.getContext('2d',{willReadFrequently:true});ctx.drawImage(e.canvas,0,0);const a=ctx.getImageData(0,0,c.width,c.height).data;return [...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(x=>x.toString(16).padStart(2,'0')).join('');};`);
  const before=await evaluate('mainLayerHash()');
  await click('[data-visible="Black"]');await settled();
  assert.equal(await evaluate('mainLayerHash()'),before,'Hiding Crowd must not remove or change Black hero paint');
  await evaluate('customPaint.set("Red","Min Stroke Width",.2);customPaint.set("Red","Max Stroke Width",1)');
  await until(()=>evaluate('customPaint.engine.settings.get("Red")["Max Stroke Width"]===1'),'Main controls applied');await settled();
  const edited=await evaluate('mainLayerHash()');assert.notEqual(edited,before,'Main controls must change Black hero paint');
  await click('[data-visible="Red"]');await settled();
  assert.notEqual(await evaluate('mainLayerHash()'),edited,'Main visibility must control Black hero paint');
  check('Black hero paint belongs to Main, responds to Main controls and ignores Crowd visibility',source);
  await click('[data-visible="Red"]');await click('[data-visible="Black"]');await settled();
  const together=await evaluate(`customPaint.animation.selected.frames.findIndex(f=>f.cameraName==='SH030_Exit.Together')`);
  await setInput('#parameter-mark',String(together),'change');await waitIndex(together);await settled();
  const group=await evaluate(`customPaint.animation.selected.frames[customPaint.animation.index].parts.map((p,i)=>({...p,renderRole:[...customPaint.engine.roleMap.values()][i],partition:[...customPaint.engine.roleMap.keys()][i].userData.paintPartition}))`);
  assert.ok(group.some(p=>/Red\.Control\.Red/.test(p.name)&&p.renderRole===2&&p.partition===0));
  assert.ok(group.some(p=>/Black\.Control\.Black/.test(p.name)&&p.renderRole===2&&p.partition===1));
  assert.ok(group.some(p=>/Crowd/i.test(p.name)&&p.renderRole===3));
  await screenshot('red-and-black-main-layer');
  check('both heroes share Main while authored crowd and hero contour boundaries remain separate',group.map(p=>({name:p.name,role:p.renderRole,partition:p.partition})));
  await evaluate('delete window.mainLayerHash');
  await setInput('#parameter-mark','0','change');await waitIndex(0);
}
async function testHandBleed(){
  await setInput('#parameter-mark','29','change');await waitIndex(29);
  const settled=()=>until(()=>evaluate('customPaint.engine.previewSettled'),'pigment preview settled',180000);
  await settled();assert.equal(await evaluate('customPaint.engine.handBleed.sourceFrame'),1312);
  assert.equal(await evaluate('document.querySelector("#hand-bleed-preview").classList.contains("hidden")'),false);
  await evaluate(`window.bleedPathHash=async()=>{const paths=customPaint.engine.captureStrokePaths();return Promise.all([...paths].map(async([name,data])=>[name,[...new Uint8Array(await crypto.subtle.digest('SHA-256',data))].join(',')]));};`);
  const paths=await evaluate('bleedPathHash()'),stats=await evaluate('JSON.stringify([customPaint.engine.geometryStats,customPaint.engine.pathStats])');
  const captures=[];
  for(const frame of [685,710,745,797,810,826]){
    await setInput('#hand-bleed-frame',String(frame));await settled();
    assert.deepEqual(await evaluate('bleedPathHash()'),paths,`source ${frame}: exact paths preserved`);
    assert.equal(await evaluate('JSON.stringify([customPaint.engine.geometryStats,customPaint.engine.pathStats])'),stats);
    await evaluate(`(()=>{const e=customPaint.engine,c=document.createElement('canvas');c.width=e.canvas.width;c.height=e.canvas.height;const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(e.canvas,0,0);window.bleedCaptures??=[];window.bleedCaptures.push(x.getImageData(0,0,c.width,c.height).data);})()`);
    await screenshot('hand-bleed-'+frame);captures.push(frame);
  }
  const result=await evaluate(`(()=>{const a=bleedCaptures[0],peak=bleedCaptures[3],end=bleedCaptures[5];let changed=0,restoredMax=0;for(let i=0;i<a.length;i++){if(Math.abs(a[i]-peak[i])>1)changed++;restoredMax=Math.max(restoredMax,Math.abs(a[i]-end[i]));}return {changed,restoredMax};})()`);
  assert.ok(result.changed>1000,'bleed visibly recolors Red');assert.ok(result.restoredMax<=1,'826 restores original pigment');
  if(await evaluate('!!customPaint.engine.handBleed.arm')){
    const red=await evaluate(`(()=>{const count=a=>{let n=0;for(let i=0;i<a.length;i+=4)if(a[i]>35&&a[i]>a[i+1]*1.4&&a[i]>a[i+2]*1.2)n++;return n;};return {original:count(bleedCaptures[0]),peak:count(bleedCaptures[3])};})()`);
    assert.ok(red.peak>red.original*.65,'hand/arm bleed leaves most of the red body red');
    await evaluate(`(()=>{const e=customPaint.engine;window.originalBleed=e.handBleed;e.handBleed={...e.handBleed,arm:e.handBleed.arm.map(c=>({...c,start:c.start.map(v=>v+100),end:c.end.map(v=>v+100)}))};e.setHandBleedPreviewFrame(797);})()`);await settled();
    const outside=await evaluate(`(()=>{const e=customPaint.engine,c=document.createElement('canvas');c.width=e.canvas.width;c.height=e.canvas.height;const x=c.getContext('2d');x.drawImage(e.canvas,0,0);const b=x.getImageData(0,0,c.width,c.height).data,a=bleedCaptures[0];let max=0;for(let i=0;i<a.length;i++)max=Math.max(max,Math.abs(a[i]-b[i]));return max;})()`);
    assert.ok(outside<=1,'stroke anchors outside all arm capsules retain original pigment');
    assert.deepEqual(await evaluate('bleedPathHash()'),paths,'anatomical bounds never recalculate or alter paths');
    assert.equal(await evaluate('JSON.stringify([customPaint.engine.geometryStats,customPaint.engine.pathStats])'),stats);
    await evaluate('customPaint.engine.handBleed=originalBleed;delete window.originalBleed');
    check('anatomical bounds protect the red body and exclude outside strokes without changing paths',red);
  }
  await click('#hand-bleed-reset');await settled();assert.equal(await evaluate('customPaint.engine.handBleedPreviewFrame===undefined'),true);
  check('source-frame growth/recovery recolors whole strokes while exact paths and calculation counts remain unchanged',{captures,...result});
  await evaluate('delete window.bleedCaptures;delete window.bleedPathHash');
}
try {
  const port = await until(async () => {
    try {
      return Number(
        (
          await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")
        ).split("\n")[0],
      );
    } catch {
      return null;
    }
  }, "Chrome debugger");
  const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  websocket = new WebSocket(
    tabs.find((t) => t.type === "page").webSocketDebuggerUrl,
  );
  await new Promise((resolve, reject) => {
    websocket.addEventListener("open", resolve, { once: true });
    websocket.addEventListener("error", reject, { once: true });
  });
  websocket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id);
      if (message.error)
        request.reject(new Error(JSON.stringify(message.error)));
      else request.resolve(message.result);
    } else if (message.method === "Runtime.exceptionThrown")
      browserErrors.push(message.params.exceptionDetails);
    else if (
      message.method === "Runtime.consoleAPICalled" &&
      message.params.type === "error"
    )
      browserErrors.push(
        message.params.args.map((a) => a.value ?? a.description),
      );
  });
  await cdp("Runtime.enable");
  await cdp("Page.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 1000,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await cdp("Page.setDownloadBehavior", {
    behavior: "allow",
    downloadPath: directory,
  });
  // Exercise the supported clipboard-permission fallback; never replace the
  // artist's Windows system clipboard during an automated test.
  await cdp("Page.addScriptToEvaluateOnNewDocument", {
    source:
      'Object.defineProperty(navigator,"clipboard",{value:undefined,configurable:true});',
  });
  await cdp("Page.navigate", { url });
  await ready();
  const graphics = await evaluate("customPaint.engine.graphicsInfo()");
  assert.match(graphics, /RTX 5090/i);
  assert.doesNotMatch(graphics, /SwiftShader|software|llvmpipe/i);
  report.graphics = graphics;
  assert.equal(await evaluate('customPaint.animation.selected.id'), 'simple-edit');
  assert.equal(await evaluate('document.querySelectorAll("#quality,#density-mode").length'), 0);
  assert.equal(await evaluate('customPaint.engine.canvas.width'), 4096);
  assert.equal(await evaluate('document.querySelectorAll(".brand,.crumb,[data-view=compare],#reference,#input-mode,#animation-library,#demo-scene,#load-animation,#import,#motion-test").length'), 0);
  check('simplified Studio opens only the full Simple Blender edit at 4K');
  if(handBleedOnly)await testHandBleed();
  if(cameraClipOnly){
    const review=await(await fetch(new URL('/camera-review/review.json',url))).json();
    const sourceBefore=createHash('sha256').update(await fs.readFile(review.source)).digest('hex');
    const readState=async()=>await(await fetch(new URL('/api/camera-clips',url))).json();
    await until(()=>evaluate('!!document.querySelector("#export-camera-clip")&&!document.querySelector("#export-camera-clip").disabled'),'clip export button');
    // Cancel an owned job, then prove it released the PC export lock.
    const previous=await readState();await click('#export-camera-clip');
    const cancelled=await until(async()=>{const s=await readState();if(s.phase==='error')throw Error(s.message);return s.id&&s.id!==previous.id?s:null;},'clip starts');
    await until(()=>evaluate('!document.querySelector("#cancel-camera-clip").classList.contains("hidden")&&!document.querySelector("#cancel-camera-clip").disabled'),'cancel button');
    await click('#cancel-camera-clip');
    await until(async()=>{const s=await readState();if(s.phase==='error')throw Error(s.message);return s.phase==='cancelled';},'clip cancelled',120000);
    check('camera clip cancellation stops only the isolated PC job',cancelled.id);
    await setInput('#parameter-mark','8','change');await waitIndex(8);
    await until(()=>evaluate('!document.querySelector("#export-camera-clip").disabled'),'camera range ready');
    const point=await evaluate('customPaint.animation.cameraPoint');assert.deepEqual(point.editRange,[451,460]);
    const approvalFrame=await evaluate('customPaint.animation.selected.frames[customPaint.animation.index].frame');
    const approvalHash=await evaluate(`(async()=>{const blob=await customPaint.engine.exportRgba(4096,3,false);const bytes=await crypto.subtle.digest('SHA-256',await blob.arrayBuffer());return [...new Uint8Array(bytes)].map(v=>v.toString(16).padStart(2,'0')).join('');})()`);
    const approvalRaw=Buffer.from((await evaluate(`(async()=>{const blob=await customPaint.engine.exportRgba(4096,3,false);return new Promise(resolve=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(blob);});})()`)),'base64');
    await fs.writeFile(path.join(directory,'studio-approval.rgba'),approvalRaw);
    await click('#export-camera-clip');
    const started=await until(async()=>{const s=await readState();if(s.phase==='error')throw Error(s.message);return s.id!==cancelled.id&&s.id?s:null;},'second clip starts');
    // Keep browsing while the frozen export paints. Reload also recovers PC progress.
    await setInput('#parameter-mark','9','change');await waitIndex(9);
    await cdp('Page.reload');await ready();
    let lastProgress='';
    const completed=await until(async()=>{const s=await readState();if(s.phase==='error'||s.phase==='cancelled')throw Error(s.message);const progress=`${s.phase} ${s.done}/${s.total}`;if(progress!==lastProgress){console.log('CLIP_PROGRESS',progress);lastProgress=progress;}return s.phase==='complete'?s:null;},'animated clip complete',600000);
    assert.equal(completed.id,started.id);assert.equal(completed.verifiedFrames,10);assert.equal(completed.samples,3);
    assert.equal(completed.staticHold,true);assert.equal(completed.renderedFrames,1);assert.equal(completed.renderTotal,1);
    assert.equal(completed.width,4096);assert.equal(completed.height,1708);assert.equal(completed.fps,12);assert.equal(completed.audio,true);
    assert.match(completed.graphics,/RTX 5090/i);
    await until(()=>evaluate('!document.querySelector("#camera-clip-download").classList.contains("hidden")'),'clip download button');
    const clip=await fetch(new URL(`/api/camera-clips/${completed.id}/download`,url));assert.equal(clip.status,200);assert.match(clip.headers.get('content-type'),/video\/mp4/);
    const bytes=Buffer.from(await clip.arrayBuffer());assert.equal(bytes.subarray(4,8).toString(),'ftyp');
    await fs.writeFile(path.join(directory,completed.outputName),bytes);
    const jobDirectory=path.join(persistenceInfo.storage.path.replace(/[/\\]project-state\.json$/,''),'Camera Clips',completed.id);
    const checksums=(await fs.readFile(path.join(jobDirectory,'frame-checksums.jsonl'),'utf8')).trim().split('\n').map(JSON.parse);
    assert.equal(checksums.length,1);assert.equal(checksums[0].editFrame,approvalFrame);assert.equal(checksums[0].repeat,10);
    const sourceReceipt=JSON.parse(await fs.readFile(path.join(jobDirectory,'rolling/source-complete.json')));
    assert.deepEqual(sourceReceipt,{frames:1,outputFrames:10});
    const paintedRaw=await fs.readFile(path.join(jobDirectory,'approval.rgba'));
    let maxDifference=0,difference=0,changed=0;for(let i=0;i<approvalRaw.length;i++){const delta=Math.abs(approvalRaw[i]-paintedRaw[i]);maxDifference=Math.max(maxDifference,delta);difference+=delta;if(delta)changed++;}
    check('Studio/clip pixel comparison',{approvalFrame,approvalHash,clipHash:checksums.find(s=>s.editFrame===approvalFrame).sha256,maxDifference,meanDifference:difference/approvalRaw.length,changed});
    assert.ok(maxDifference<=1&&difference/approvalRaw.length<0.001,'the same frame/style must match Studio within GPU byte rounding');
    assert.equal(createHash('sha256').update(await fs.readFile(review.source)).digest('hex'),sourceBefore);
    check('SH010 paints once and holds all 10 output frames at 4K/3 samples, original FPS, aligned music',completed);
    await screenshot('camera-clip-complete');
  }
  if(mainLayerOnly)await testMainCharacters();
  if(!previewOnly&&!mainLayerOnly&&!cameraClipOnly&&!handBleedOnly)await testTimelineScrub();
  if(!scrubOnly&&!mainLayerOnly&&!cameraClipOnly&&!handBleedOnly)await testAccuratePreview();
  if(!scrubOnly&&!previewOnly&&!mainLayerOnly&&!cameraClipOnly&&!handBleedOnly){
  assert.equal(await evaluate('document.querySelector(\'[data-key="Distance Stroke Scale"]\').value'), '0');
  const distanceBase=await evaluate('customPaint.engine.exportDiagnostics(true)._strokeSummary.filter(s=>s.pass===0)');
  await setInput('[data-key="Distance Stroke Scale"]','1');
  await until(()=>evaluate('customPaint.engine.settings.get("Red")["Distance Stroke Scale"]===1&&!customPaint.engine.stateDirty'),'distance scaling applied');
  const distanceEnabled=await evaluate('customPaint.engine.exportDiagnostics(true)._strokeSummary.filter(s=>s.pass===0)');
  assert.notEqual(distanceEnabled.find(s=>s.layer==='Red').stateHash,distanceBase.find(s=>s.layer==='Red').stateHash);
  for(const layer of distanceBase.filter(s=>s.layer!=='Red'))assert.deepEqual(distanceEnabled.find(s=>s.layer===layer.layer),layer);
  await setInput('[data-key="Distance Stroke Scale"]','0');
  await until(()=>evaluate('customPaint.engine.settings.get("Red")["Distance Stroke Scale"]===0&&!customPaint.engine.stateDirty'),'distance scaling disabled');
  const distanceRestored=await evaluate('customPaint.engine.exportDiagnostics(true)._strokeSummary.filter(s=>s.pass===0)');
  for(const base of distanceBase){
    const restored=distanceRestored.find(s=>s.layer===base.layer);
    assert.equal(restored.count,base.count);assert.equal(restored.pathHash,base.pathHash);
    // Recompiling the distance branch can round one float ULP differently at 4K.
    for(const key of ['widths','lengths'])base[key].forEach((value,i)=>assert.ok(Math.abs(value-restored[key][i])<1e-6));
  }
  const distanceMath=await evaluate(String.raw`(async()=>{
    const {distanceStrokeGLSL}=await import('/src/distance-strokes.ts');
    const gl=document.createElement('canvas').getContext('webgl2');
    if(!gl.getExtension('EXT_color_buffer_float'))throw Error('Float GPU target required');
    const shader=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
    const p=gl.createProgram();
    gl.attachShader(p,shader(gl.VERTEX_SHADER,'#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0.,1.);}'));
    gl.attachShader(p,shader(gl.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;\n'+distanceStrokeGLSL+'\nout vec4 color;void main(){color=vec4(distanceStrokeScale(5.,1.),distanceStrokeScale(10.,1.),distanceStrokeScale(20.,1.),distanceStrokeScale(5.,0.));}'));
    gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texStorage2D(gl.TEXTURE_2D,1,gl.RGBA32F,1,1);
    const f=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);
    gl.viewport(0,0,1,1);gl.useProgram(p);gl.drawArrays(gl.TRIANGLES,0,3);const out=new Float32Array(4);gl.readPixels(0,0,1,1,gl.RGBA,gl.FLOAT,out);
    const error=gl.getError();gl.getExtension('WEBGL_lose_context')?.loseContext();return {values:[...out],error};
  })()`);
  assert.equal(distanceMath.error,0);assert.deepEqual(distanceMath.values,[2,1,.5,1]);
  check('GPU distance falloff, per-layer sizing and restored stroke dimensions',distanceMath);
  const count = await evaluate(
    'document.querySelectorAll(".camera-card").length',
  );
  assert.ok(count >= 20);
  const initial = await evaluate(
    'JSON.parse(localStorage.getItem("custom-paint-studio-marks/1"))',
  );
  assert.ok(
    Object.values(initial).every(
      (e) => e.mark.configuration && e.mark.cameraId,
    ),
  );
  check("hardware + source identities", { graphics, count });
  await click("#camera-grid-view");
  await waitCard(0, 4096);
  await waitCard(1, 4096);
  assert.ok(
    await evaluate(
      'document.querySelector(".camera-card-media").clientHeight>=80',
    ),
    "Thumbnails must occupy visible space, not just have decoded pixels",
  );
  assert.ok(
    await evaluate(
      '(()=>{const c=document.querySelector(".camera-card");return c.querySelector(".camera-card-caption").getBoundingClientRect().bottom<=c.getBoundingClientRect().bottom;})()',
    ),
    "The complete image and caption must fit inside the card",
  );
  await screenshot("grid-3-columns");
  check("paint grid thumbnails", {
    count,
    cache: await evaluate("customPaint.animation.gridCacheStats"),
  });
  const pathSummary='customPaint.engine.exportDiagnostics(true)._strokeSummary.filter(s=>s.pass===0&&!customPaint.engine.hiddenLayers.has(s.layer))';
  const originalPaths=await evaluate(pathSummary);
  await click('#calculate-paths');
  await until(()=>evaluate('document.querySelector("#path-status").textContent.startsWith("Paths ready")'), 'calculate geometry for every camera point',600000);
  assert.ok((await evaluate('document.querySelector("#path-status").textContent')).includes(`${count}/${count}`));
  assert.equal(await evaluate('customPaint.animation.geometryCacheStats.writeFailures'),0);
  const prepared=await evaluate('customPaint.animation.geometryCacheStats');
  check('Calculate paths prepares every camera point on the PC',prepared);
  await click('#calculate-paths');
  await until(()=>evaluate('document.querySelector("#path-status").textContent.startsWith("Paths ready")'), 'reuse prepared geometry',300000);
  const reused=await evaluate('customPaint.animation.geometryCacheStats');
  assert.equal(reused.baseCalculations,prepared.baseCalculations);
  assert.equal(reused.seedCalculations,prepared.seedCalculations);
  assert.equal(reused.pathCalculations,prepared.pathCalculations);
  check('second Calculate paths reuses shared artifacts without geometry calculations',reused);
  await click('#camera-timeline');await click('#mark-track button.active');await ready();
  assert.ok(await evaluate('customPaint.engine.pathStats.restores>0'),'Prepared GPU stroke paths must restore in the live renderer');
  assert.deepEqual(await evaluate(pathSummary),originalPaths,'Cached stroke states and paths must be bit-identical');
  check('restored GPU stroke states and paths match the uncached renderer exactly');
  await evaluate('customPaint.projectSync.flush()');await evaluate('window.customPaint=undefined');await cdp('Page.reload');await ready();
  assert.ok(await evaluate('customPaint.animation.geometryCacheStats.pcHits>0&&customPaint.engine.pathStats.restores>0'));
  assert.deepEqual(await evaluate(pathSummary),originalPaths);
  check('a fresh page restores shared PC stroke paths without rebuilding them');
  await click('#camera-grid-view');
  await evaluate(
    'document.querySelector("#camera-columns").value="1";document.querySelector("#camera-columns").dispatchEvent(new Event("change"));',
  );
  await waitCard(0, 4096);
  const fit = await evaluate(
    `(()=>{const c=document.querySelector('.camera-card'),img=c.querySelector('img'),media=c.querySelector('.camera-card-media'),grid=document.querySelector('#camera-grid');return {fit:getComputedStyle(img).objectFit,cardHeight:c.clientHeight,gridHeight:grid.clientHeight,mediaHeight:media.clientHeight,width:img.naturalWidth,height:img.naturalHeight,columns:getComputedStyle(grid).gridTemplateColumns};})()`,
  );
  assert.equal(fit.fit, "contain");
  assert.ok(fit.cardHeight <= fit.gridHeight);
  assert.equal(fit.width, 4096);
  const columnImage=await evaluate('document.querySelector(".camera-card img").src');
  for(const n of [6,2,1]){
    await setInput('#camera-columns',String(n),'change');
    await waitCard(0,4096);
    assert.equal(await evaluate('document.querySelector(".camera-card img").src'),columnImage);
  }
  check('all column sizes retain the same full-resolution raster');
  await screenshot("grid-1-column-fit");
  check("one-column viewport fit", fit);
  const beforeStyle = await evaluate(
    'document.querySelector(".camera-card img").src',
  );
  const imageHash = () =>
    evaluate(
      `(async()=>{const src=document.querySelector('.camera-card img').src;const bytes=await(await fetch(src)).arrayBuffer();return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('');})()`,
    );
  const originalPixels = await imageHash();
  await evaluate(
    `customPaint.set('Red','Seed',27);document.querySelector('input[data-visible="Black"]').click();document.querySelector('#scope').value='POST';document.querySelector('#scope').dispatchEvent(new Event('change'));const n=document.querySelector('[data-post="noise"]');n.value='0.012';n.dispatchEvent(new Event('input'));`,
  );
  await sleep(150);
  await until(
    () =>
      evaluate(
        `document.querySelector('.camera-card').dataset.state==='ready'&&document.querySelector('.camera-card img').src!==${JSON.stringify(beforeStyle)}`,
      ),
    "style-invalidated raster",
  );
  assert.notEqual(await imageHash(), originalPixels);
  check("edited style invalidates cached paint pixels");
  const source = await evaluate(
    `Object.values(JSON.parse(localStorage.getItem('custom-paint-studio-marks/1'))).find(e=>e.preset.layers.Red.Seed===27).preset`,
  );
  assert.ok(source.hiddenLayers.includes("Black"));
  assert.equal(source.post.noise, 0.012);
  await click("#camera-copy");
  await until(
    () =>
      evaluate(
        'document.querySelector("#camera-style-status").textContent.includes("copied")',
      ),
    "copy button",
  );
  await key("ArrowRight", "ArrowRight");
  await waitIndex(1);
  await click("#camera-paste");
  await until(
    () => evaluate('customPaint.effective("Red").Seed===27'),
    "paste button",
  );
  assert.equal(await evaluate("customPaint.shot.post.noise"), 0.012);
  assert.equal(
    await evaluate('customPaint.engine.hiddenLayers.has("Black")'),
    true,
  );
  check("button copy/paste all layers, post, visibility");
  await evaluate('customPaint.set("Red","Seed",48)');
  await sleep(150);
  await key("c", "KeyC", 2);
  await key("ArrowRight", "ArrowRight");
  await waitIndex(2);
  await key("v", "KeyV", 2);
  await until(
    () => evaluate('customPaint.effective("Red").Seed===48'),
    "keyboard paste",
  );
  check("Ctrl+C/Ctrl+V + arrow navigation");
  await waitCard(2, 4096);
  await evaluate(
    `for(let i=0;i<3;i++)document.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));`,
  );
  await waitIndex(5);
  await evaluate(
    `document.querySelector('#parameter-mark').value='2';document.querySelector('#parameter-mark').dispatchEvent(new Event('change'));`,
  );
  await waitIndex(2);
  assert.equal(await evaluate('customPaint.effective("Red").Seed'), 48);
  check("rapid seeks commit only the requested camera and preserve styles");
  const cached = await evaluate("customPaint.animation.gridCacheStats.renders");
  await click("#camera-timeline");
  await click("#camera-grid-view");
  await waitCard(2, 4096);
  assert.equal(
    await evaluate("customPaint.animation.gridCacheStats.renders"),
    cached,
  );
  check("warm layout switch avoids rerender", { renders: cached });
  await click("#save-settings");
  const bankFile = path.join(directory, "simple-blender-camera-styles.json");
  await until(async () => {
    try {
      return JSON.parse(await fs.readFile(bankFile, "utf8"));
    } catch {
      return null;
    }
  }, "portable camera bank");
  const documentNode = await cdp("DOM.getDocument");
  const input = await cdp("DOM.querySelector", {
    nodeId: documentNode.root.nodeId,
    selector: "#preset-file",
  });
  await cdp("DOM.setFileInputFiles", {
    nodeId: input.nodeId,
    files: [bankFile],
  });
  await until(
    () =>
      evaluate(
        'document.querySelector(".toast")?.textContent.includes("bank loaded")',
      ),
    "load portable bank",
  );
  assert.equal(await evaluate('customPaint.effective("Red").Seed'), 48);
  check("download/upload style bank");
  await evaluate(
    `document.querySelector('#parameter-mark').value='0';document.querySelector('#parameter-mark').dispatchEvent(new Event('change'));`,
  );
  await waitIndex(0);
  await evaluate("customPaint.projectSync.flush()");
  await evaluate("localStorage.clear()");
  await evaluate("window.customPaint=undefined");
  await cdp("Page.reload");
  await ready();
  await waitCard(0, 4096);
  assert.equal(await evaluate('customPaint.effective("Red").Seed'), 27);
  await evaluate("customPaint.projectSync.flush()");
  assert.equal(
    await evaluate('document.querySelector("#storage-status").textContent'),
    "Saved to Drive",
  );
  const savedProject=await(await fetch(new URL('/api/project-state',url))).json();
  assert.ok(Object.entries(savedProject.state.records).some(([key,record])=>key.startsWith('camera/')&&record.value?.preset?.schema==='custom-paint-preset/1'));
  const persisted = await evaluate("customPaint.animation.gridCacheStats");
  assert.ok(persisted.diskHits > 0);
  check("reload restores style and persistent paint cache", persisted);
  // Simulate the re-export boundary only inside this isolated browser. Source
  // assets and the actual artist export remain byte-for-byte untouched. Blender
  // integration separately proves that real retimes produce equivalent configs.
  const review = JSON.parse(
    await fs.readFile("public/camera-review/review.json", "utf8"),
  );
  for (const clip of review.edit) {
    clip.start += 13;
    clip.endExclusive += 13;
    clip.frameStart += 13;
  }
  for (const shot of review.shots) {
    shot.parameterMark.markId =
      "mark-" +
      createHash("sha256")
        .update("recreated:" + shot.parameterMark.markId)
        .digest("hex")
        .slice(0, 20);
    shot.parameterMark.anchorIds = [
      createHash("sha256")
        .update(shot.parameterMark.markId)
        .digest("hex")
        .slice(0, 20),
    ];
  }
  const override = `(()=>{const original=window.fetch;const review=${JSON.stringify(review)};window.fetch=(input,init)=>String(input).endsWith('/camera-review/review.json')?Promise.resolve(new Response(JSON.stringify(review),{headers:{'content-type':'application/json'}})):original(input,init);})();`;
  await cdp("Page.addScriptToEvaluateOnNewDocument", { source: override });
  await evaluate("customPaint.projectSync.flush()");
  await evaluate("window.customPaint=undefined");
  await cdp("Page.reload");
  await ready();
  assert.equal(await evaluate('customPaint.effective("Red").Seed'), 27);
  assert.ok(
    (
      await evaluate('document.querySelector("#mark-info").textContent')
    ).includes("65"),
  );
  await click("#mark-next");
  await waitIndex(1);
  assert.equal(await evaluate('customPaint.effective("Red").Seed'), 48);
  check("retimed edit and recreated anchors retain content-linked styles");
  await screenshot("grid-persisted-style");
  await evaluate(
    'document.querySelector("#camera-columns").value="3";document.querySelector("#camera-columns").dispatchEvent(new Event("change"));',
  );
  await evaluate(
    'document.querySelector("#camera-grid").scrollTop=document.querySelector("#camera-grid").scrollHeight',
  );
  await waitCard(count - 1, 4096);
  await until(
    () =>
      evaluate(
        `(()=>{const root=document.querySelector('#camera-grid').getBoundingClientRect();return [...document.querySelectorAll('.camera-card')].every(c=>{const box=c.getBoundingClientRect();return !(box.bottom<root.top-160||box.top>root.bottom+160)||!c.querySelector('img').hasAttribute('src');});})()`,
      ),
    "offscreen raster release",
  );
  check(
    "lazy bottom-of-grid paint",
    await evaluate("customPaint.animation.gridCacheStats"),
  );
  await evaluate('document.querySelector("#camera-grid").scrollTop=0');
  await waitCard(0, 4096);
  assert.equal(await evaluate('customPaint.animation.selected.id'), 'simple-edit');
  check("grid stays within the full edit");
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await evaluate(
    `document.querySelector('#camera-columns').value='1';document.querySelector('#camera-columns').dispatchEvent(new Event('change'));`,
  );
  await waitCard(0, 4096);
  const phone = await evaluate(
    `({grid:document.querySelector('#camera-grid').clientHeight,card:document.querySelector('.camera-card').clientHeight,fit:getComputedStyle(document.querySelector('.camera-card img')).objectFit})`,
  );
  assert.equal(phone.fit, "contain");
  assert.ok(phone.card <= phone.grid);
  await screenshot("mobile-1-column-fit");
  check("narrow viewport fit (desktop emulation)", phone);
  report.assetCache = await evaluate("customPaint.animation.assetCacheStats");
  await click('#camera-timeline');
  assert.equal(await evaluate("customPaint.animation.active"), true);
  assert.equal(await evaluate("customPaint.engine.suspendPreview"), false);
  assert.equal(
    await evaluate('document.querySelector(".sidebar").hasAttribute("inert")'),
    false,
  );
  assert.equal(
    await evaluate(
      'document.querySelector("#camera-fast-preview").classList.contains("hidden")',
    ),
    true,
  );
  check("timeline restores the Studio controls and renderer");
  await evaluate('customPaint.set("Red","Seed",19);customPaint.projectSync.set("ui/studio",{...customPaint.projectSync.get("ui/studio"),quality:1280,density:"viewport"})');
  await evaluate('customPaint.projectSync.flush()');await evaluate('localStorage.clear();window.customPaint=undefined');await cdp('Page.reload');await ready();
  assert.equal(await evaluate('customPaint.animation.selected.id'),'simple-edit');
  assert.equal(await evaluate('customPaint.effective("Red").Seed'),19);
  assert.equal(await evaluate('customPaint.engine.canvas.width'),4096);
  assert.equal(await evaluate('customPaint.engine.renderQuality'),true);
  check('camera styles restore while old resolution/density preferences upgrade to full render');
  // A layer selection uses the same buttons/shortcuts without replacing the camera style.
  await click('[data-select-layer="Red"]');
  assert.equal(await evaluate('document.querySelector("#camera-copy").textContent'),'Copy layer');
  assert.equal(await evaluate('document.querySelector("[data-select-layer=Red]").getAttribute("aria-pressed")'),'true');
  await evaluate('customPaint.set("Red","Seed",61)');
  const unchanged=await evaluate('({post:structuredClone(customPaint.shot.post),hidden:[...customPaint.engine.hiddenLayers],background:customPaint.effective("Background"),shadow:customPaint.effective("Shadow")})');
  await key('c','KeyC',2);
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("Red layer copied")'),'layer shortcut copy');
  await evaluate('customPaint.set("Red","Seed",62)');
  await click('[data-select-layer="Black"]');
  await click('#camera-paste');
  await until(()=>evaluate('customPaint.effective("Black").Seed===61'),'paste Red properties onto Black');
  assert.equal(await evaluate('customPaint.effective("Red").Seed'),62,'Copy must retain a snapshot of Red');
  assert.deepEqual(await evaluate('({post:structuredClone(customPaint.shot.post),hidden:[...customPaint.engine.hiddenLayers],background:customPaint.effective("Background"),shadow:customPaint.effective("Shadow")})'),unchanged);
  await evaluate('customPaint.set("Black","Seed",77)');
  await click('#camera-copy');
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("Black layer copied")'),'layer button copy');
  await click('[data-select-layer="Red"]');
  await key('v','KeyV',2);
  await until(()=>evaluate('customPaint.effective("Red").Seed===77'),'layer shortcut paste');
  check('layer button/keyboard copy works in both directions without changing other layers, post or visibility');
  // A camera click resets the selection, even when clicking the current point.
  await click('#mark-track button.active');
  await ready();
  assert.equal(await evaluate('document.querySelector("#camera-copy").textContent'),'Copy camera');
  await click('#camera-paste');
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("select a layer")'),'layer/camera clipboard mismatch');
  await click('#camera-copy');
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("Camera style copied")'),'camera copy after layer selection');
  const sourceIndex=await evaluate('customPaint.animation.index');
  await click('#mark-next');await waitIndex(sourceIndex+1);
  await key('v','KeyV',2);
  await until(()=>evaluate('customPaint.effective("Red").Seed===77&&customPaint.effective("Black").Seed===77'),'full camera paste after layer mode');
  await evaluate('customPaint.projectSync.flush()');
  await evaluate('localStorage.clear();window.customPaint=undefined');await cdp('Page.reload');await ready();
  assert.equal(await evaluate('customPaint.effective("Black").Seed'),77);
  assert.equal(await evaluate('customPaint.effective("Red").Seed'),77);
  assert.equal(await evaluate('customPaint.animation.index'),sourceIndex+1);
  check('camera selection restores full-style copy/paste and pasted layer values survive PC reload');
  // Clipboard reads may await OS permission; never paste into a newly selected target.
  await click('[data-select-layer="Red"]');await click('#camera-copy');
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("Red layer copied")'),'layer copy before permission wait');
  await click('[data-select-layer="Black"]');
  await evaluate('Object.defineProperty(navigator,"clipboard",{value:{readText:()=>new Promise(resolve=>window.resolveClipboardRead=resolve)},configurable:true});document.querySelector("#camera-paste").click()');
  await click('[data-select-layer="Red"]');
  await evaluate('window.resolveClipboardRead(JSON.stringify({schema:"custom-paint-layer-clipboard/1",layer:"Black",properties:{Seed:999}}))');
  await until(()=>evaluate('document.querySelector("#camera-style-status").textContent.includes("Selection changed")'),'clipboard permission selection guard');
  assert.equal(await evaluate('customPaint.effective("Black").Seed'),77);
  assert.equal(await evaluate('customPaint.effective("Red").Seed'),77);
  check('asynchronous clipboard permission cannot paste into a changed selection');
  await screenshot('layer-copy-selection');
  }
  assert.equal(browserErrors.length, 0, JSON.stringify(browserErrors));
  check("no browser errors");
  report.passed = true;
} catch (error) {
  report.passed = false;
  report.errors.push(String(error));
  report.browserErrors = browserErrors;
  try {
    report.page = await evaluate(
      '({note:document.querySelector("#stage-note")?.textContent,status:document.querySelector("#camera-style-status")?.textContent,errors:[...document.querySelectorAll(".camera-card[data-state=error]")].map(c=>c.title),loading:document.querySelector("#loading")?.textContent})',
    );
    await screenshot("failure");
  } catch {}
  throw error;
} finally {
  await fs.writeFile(
    path.join(directory, "report.json"),
    JSON.stringify(report, null, 2),
  );
  if (websocket?.readyState === WebSocket.OPEN) {
    try {
      await cdp("Browser.close");
    } catch {}
    websocket.close();
  }
  if (child.exitCode === null) child.kill();
  await log.close();
  console.log("E2E_REPORT", path.join(directory, "report.json"));
}
