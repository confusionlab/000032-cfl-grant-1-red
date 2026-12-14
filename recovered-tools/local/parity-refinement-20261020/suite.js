export async function runSuite(){
 const status=document.querySelector('#qa-status'),engine=window.customPaint.engine;
 const wait=async(test)=>{const started=Date.now();while(!test()){if(Date.now()-started>120000)throw Error('Timed out waiting for pose');await new Promise(r=>setTimeout(r,100));}};
 const jobs=[['dance',1,false],['dance',25,false],['dance',80,false],['hug',67,true],['hug',94,false],['hug',94,true],['hug',120,true],['hug',137,true]];
 engine.suspendPreview=true;
 try{
  for(const [scene,frame,sphere] of jobs){
   const select=document.querySelector('#demo-scene');if(select.value!==scene){select.value=scene;select.dispatchEvent(new Event('change'));await wait(()=>!document.querySelector('#export').disabled);}
   const field=document.querySelector('#source-frame');if(Number(field.value)!==frame){field.value=String(frame);field.dispatchEvent(new Event('change'));await wait(()=>!document.querySelector('#export').disabled&&Number(field.value)===frame);}
   const toggle=document.querySelector('#pigment-enabled');if(toggle.checked!==sphere){toggle.checked=sphere;toggle.dispatchEvent(new Event('change'));}
   for(const finite of [false,true]){
    engine.originalResolveMaterial.uniforms.uUseTransmission.value=finite?1:0;engine.requestRender();
    const name=`suite-${finite?'finite':'stable'}-${scene}-${frame}-${sphere?'sphere':'base'}`;status.textContent='Rendering '+name;
    const blob=await engine.exportPng(2770,64,false);const response=await fetch('http://127.0.0.1:5178/'+name+'.png',{method:'POST',body:blob});if(!response.ok)throw Error('Save failed');
    const meta={name,scene,frame,sphere,finite,samples:64,graphics:engine.graphicsInfo(),settings:Object.fromEntries(window.customPaint.shot.layers.map(l=>[l.name,window.customPaint.effective(l.name)])),diagnostics:engine.exportDiagnostics(true)};
    await fetch('http://127.0.0.1:5178/'+name+'.json',{method:'POST',body:JSON.stringify(meta)});status.textContent='Saved '+name;
   }
  }
  status.textContent='Parity suite complete';
  await fetch('http://127.0.0.1:5178/suite-complete.json',{method:'POST',body:JSON.stringify({completed:new Date().toISOString(),jobs})});
 }catch(error){status.textContent=String(error);await fetch('http://127.0.0.1:5178/suite-error.json',{method:'POST',body:JSON.stringify({error:String(error)})});throw error;}
 finally{engine.originalResolveMaterial.uniforms.uUseTransmission.value=1;engine.suspendPreview=false;engine.resize(1920);}
}
