import {STUDIO_RENDER_SAMPLES} from './render-policy';
import * as T from 'three';
import {loadBlenderDisplay} from './display';
import {subpixelSamples,accumulationMaterial,accumulationTargets} from './sampling';
import {EXRLoader} from 'three/addons/loaders/EXRLoader.js';
import {common, fullscreenVertex, postFragment, nativeOilFragment} from './shaders';

const canvas=document.querySelector<HTMLCanvasElement>('#canvas')!;
const renderer=new T.WebGLRenderer({canvas,preserveDrawingBuffer:true,antialias:true});
renderer.outputColorSpace=T.LinearSRGBColorSpace;
renderer.toneMapping=T.NoToneMapping;
renderer.setSize(4096,2160,false);
const exr=new EXRLoader().setDataType(T.HalfFloatType);
const [meta,shot,brush,color]=await Promise.all([
 fetch('/calibration/calibration.json').then(r=>r.json()),
 fetch('/shot/shot.json').then(r=>r.json()),
 exr.loadAsync('/shot/oil-atlas.exr'),exr.loadAsync('/shot/source.exr')
]);
for(const tex of [brush,color]){tex.colorSpace=T.LinearSRGBColorSpace;tex.minFilter=T.LinearFilter;tex.magFilter=T.LinearFilter;}
brush.generateMipmaps=true;brush.minFilter=T.LinearMipmapLinearFilter;brush.anisotropy=renderer.capabilities.getMaxAnisotropy();
const scene=new T.Scene(),camera=new T.Camera();
const alphaSample={value:0};const debug={value:0},jitter={value:new T.Vector2()};
const projection=new T.Vector2(meta.projection[0],meta.projection[5]);
for(const layer of meta.layers){
 const [vertices,indices]=await Promise.all([fetch('/calibration/'+layer.vertices).then(r=>r.arrayBuffer()),fetch('/calibration/'+layer.indices).then(r=>r.arrayBuffer())]);
 const buffer=new T.InterleavedBuffer(new Float32Array(vertices),16),geometry=new T.BufferGeometry();
 for(const [name,size,offset] of [['position',2,0],['aDepth',1,2],['uv',2,3],['aAnchor',3,5],['aRandom',3,8],['aHSV',4,11],['aOpacity',1,15]] as [string,number,number][])
  geometry.setAttribute(name,new T.InterleavedBufferAttribute(buffer,size,offset));
 geometry.setIndex(new T.BufferAttribute(new Uint32Array(indices),1));
 geometry.setAttribute('aWorld',new T.BufferAttribute(new Float32Array(await (await fetch('/calibration/'+layer.worldPositions)).arrayBuffer()),3));
 const material=new T.RawShaderMaterial({glslVersion:T.GLSL3,side:T.DoubleSide,transparent:true,depthWrite:true,vertexShader:common+`
 in vec3 aWorld;uniform mat4 uView,uProjectionMatrix;in vec2 position,uv;in float aDepth,aOpacity;in vec3 aAnchor,aRandom;in vec4 aHSV;
 uniform vec2 uProjection,uJitter;out vec2 vBrushUV;out vec3 vPosition,vAnchorPosition,vRandom;out vec4 vHSV;out float vOpacity;
 void main(){vBrushUV=uv;vPosition=vec3(position/uProjection*aDepth,-aDepth);vAnchorPosition=aAnchor;vRandom=aRandom;vHSV=aHSV;vOpacity=aOpacity;vec4 view=uView*vec4(aWorld,1);vPosition=view.xyz;gl_Position=uProjectionMatrix*view;gl_Position.xy+=uJitter*gl_Position.w;}
 `,fragmentShader:nativeOilFragment,uniforms:{uView:{value:new T.Matrix4().fromArray(meta.cameraInverse)},uProjectionMatrix:{value:new T.Matrix4().fromArray(meta.projection)},uBrush:{value:brush},uColor:{value:color},uProjection:{value:projection},uJitter:jitter,uContrast:{value:0.5},uDebug:debug,uAlphaSample:alphaSample,uFirmness:{value:1}}});
 const mesh=new T.Mesh(geometry,material);mesh.frustumCulled=false;scene.add(mesh);
}
const target=new T.WebGLRenderTarget(4096,2160,{type:T.HalfFloatType});
const quadScene=new T.Scene();
const quad=new T.Mesh(new T.PlaneGeometry(2,2),new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader:'precision highp float;in vec2 vUv;uniform sampler2D uImage;uniform vec2 uJitter;out vec4 outColor;void main(){outColor=texture(uImage,vUv-uJitter*.5);}',uniforms:{uImage:{value:color},uJitter:jitter}}));
quadScene.add(quad);const copyMaterial=quad.material;
quad.material=new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader:postFragment(T.ShaderChunk.tonemapping_pars_fragment),uniforms:{uImage:{value:target.texture},uPixel:{value:new T.Vector2(1/4096,1/2160)},uEmboss:{value:0},uAngle:{value:0},uAberration:{value:0},uNoise:{value:0},uChromaNoise:{value:0},uApplyAgx:{value:1},toneMappingExposure:{value:1}}});
Object.assign(quad.material.uniforms,await loadBlenderDisplay());
const outputMaterial=quad.material;
const accumulation=accumulationTargets(4096,2160),blend=accumulationMaterial();
async function render(){
 document.querySelector<HTMLAnchorElement>("#download")!.style.display="none";document.querySelector<HTMLButtonElement>("#export")!.disabled=true;document.querySelector<HTMLSelectElement>("#diagnostic")!.disabled=true;
 const samples=subpixelSamples(STUDIO_RENDER_SAMPLES);
 for(let i=0;i<samples.length;i++){
  document.querySelector("#status")!.textContent=`Sampling ${i+1}/${samples.length}`;await new Promise(resolve=>setTimeout(resolve,0));
  alphaSample.value=i;jitter.value.set(samples[i].x*2/4096,samples[i].y*2/2160);blend.uniforms.uFilmOffset.value.copy(samples[i]);
  quad.material=copyMaterial;renderer.setRenderTarget(target);renderer.render(quadScene,camera);renderer.autoClear=false;renderer.clearDepth();renderer.render(scene,camera);renderer.autoClear=true;
  blend.uniforms.uCurrent.value=target.texture;blend.uniforms.uPrevious.value=accumulation[1-i%2].texture;blend.uniforms.uWeight.value=1/(i+1);quad.material=blend;renderer.setRenderTarget(accumulation[i%2]);renderer.render(quadScene,camera);
 }
 jitter.value.set(0,0);outputMaterial.uniforms.uImage.value=accumulation[(samples.length-1)%2].texture;quad.material=outputMaterial;renderer.setRenderTarget(null);renderer.render(quadScene,camera);
 document.querySelector("#status")!.textContent="Rendered 4096 x 2160";document.querySelector<HTMLButtonElement>("#export")!.disabled=false;document.querySelector<HTMLSelectElement>("#diagnostic")!.disabled=false;
}
await render();
document.querySelector<HTMLSelectElement>('#diagnostic')!.onchange=async e=>{debug.value=Number((e.target as HTMLSelectElement).value);outputMaterial.uniforms.uApplyAgx.value=debug.value===3?0:1;await render();document.querySelector<HTMLImageElement>('#reference')!.src='/calibration/'+(debug.value===1?'reference-factor.png':debug.value===2?'reference-source-sample.png':debug.value===3?'reference-atlas.png':'reference-prepost.png');};

document.querySelector<HTMLInputElement>('#compare')!.onchange=e=>{const yes=(e.target as HTMLInputElement).checked;canvas.style.display=yes?'none':'block';document.querySelector<HTMLImageElement>('#reference')!.style.display=yes?'block':'none';};
document.querySelector<HTMLButtonElement>('#export')!.onclick=()=>canvas.toBlob(blob=>{if(!blob)return;const link=document.querySelector<HTMLAnchorElement>('#download')!;if(link.href.startsWith('blob:'))URL.revokeObjectURL(link.href);link.href=URL.createObjectURL(blob);link.style.display='inline';},'image/png');
