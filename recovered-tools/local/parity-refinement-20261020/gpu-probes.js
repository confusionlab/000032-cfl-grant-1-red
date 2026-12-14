import * as T from '/node_modules/three/build/three.module.js';
import {accumulationMaterial} from '/src/sampling.ts';
export async function probeFilm(engine){
 const target=[0,1].map(()=>new T.WebGLRenderTarget(1,1,{type:T.FloatType,depthBuffer:false})),blend=accumulationMaterial(),results={};
 const texture=(x)=>{const t=new T.DataTexture(new Float32Array([x,x,x,1]),1,1,T.RGBAFormat,T.FloatType);t.needsUpdate=true;return t;},bright=texture(2),dark=texture(0);
 for(const native of [false,true]){
  blend.uniforms.uNativeFilm.value=native?1:0;blend.uniforms.uFilmOffset.value.set(0,0);blend.uniforms.uCurrent.value=bright;blend.uniforms.uPrevious.value=target[1].texture;blend.uniforms.uWeight.value=1;engine.pass(blend,target[0]);
  blend.uniforms.uCurrent.value=dark;blend.uniforms.uPrevious.value=target[0].texture;blend.uniforms.uWeight.value=.5;engine.pass(blend,target[1]);const value=new Float32Array(4);engine.renderer.readRenderTargetPixels(target[1],0,0,1,1,value);results[native?'native':'legacy']=Array.from(value);
 }
 if(Math.abs(results.native[0]-.5)>1e-5)throw Error('Native film should give .5 for [2,0]');if(Math.abs(results.legacy[0]-1)>1e-5)throw Error('Legacy film changed');
 await fetch('http://127.0.0.1:5178/gpu-film-verification.json',{method:'POST',body:JSON.stringify(results)});target.forEach(t=>t.dispose());blend.dispose();bright.dispose();dark.dispose();engine.requestRender();return results;
}
