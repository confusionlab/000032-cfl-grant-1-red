// Test-only capture: observes the app's completed original PNG exports unchanged.
const seen=new Set();
setInterval(async()=>{
 const a=document.querySelector('#export-download');
 if(!a||a.classList.contains('hidden')||!a.href.startsWith('blob:')||seen.has(a.href))return;
 const href=a.href,name=a.download;seen.add(href);
 try{
  const bytes=await(await fetch(href)).blob();const saved=await fetch('http://127.0.0.1:5178/'+name,{method:'POST',body:bytes});if(!saved.ok)throw Error('Capture save failed');
  const p=window.customPaint,meta={capturedUtc:new Date().toISOString(),filename:name,graphics:p.engine.graphicsInfo(),dimensions:[p.engine.canvas.width,p.engine.canvas.height],status:document.querySelector('#stage-note').textContent,scene:document.querySelector('#demo-scene').value,frame:Number(document.querySelector('#source-frame').value),post:p.shot.post,settings:Object.fromEntries(p.shot.layers.map(l=>[l.name,p.effective(l.name)])),diagnostics:p.engine.exportDiagnostics(true)};
  await fetch('http://127.0.0.1:5178/'+name.replace('.png','.json'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(meta)});
  document.documentElement.dataset.parityCapture=name;
 }catch(e){document.documentElement.dataset.parityCaptureError=String(e);console.error('Parity capture',e);}
},500);
