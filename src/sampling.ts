import {STUDIO_RENDER_SAMPLES} from './render-policy';
import * as T from 'three';
import {fullscreenVertex} from './shaders';
export function subpixelSamples(count=STUDIO_RENDER_SAMPLES){
 const radical=(index:number,base:number)=>{let value=0,scale=1;while(index>0){scale/=base;value+=(index%base)*scale;index=Math.floor(index/base);}return value;};
 // A bounded pixel filter, independent of brush density or scene dimensions.
 return Array.from({length:count},(_,i)=>new T.Vector2(((radical(i+1,2)+.5)%1)-.5,((radical(i+1,3)+2/3)%1)-.5));
}
export function accumulationMaterial(){return new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader:`precision highp float;in vec2 vUv;uniform sampler2D uCurrent,uPrevious;uniform float uWeight;uniform vec2 uFilmOffset;out vec4 outColor;void main(){vec4 current=vec4(0);float total=0.;vec2 pixel=1./vec2(textureSize(uCurrent,0));for(int y=-2;y<=2;y++)for(int x=-2;x<=2;x++){vec2 d=vec2(x,y)-uFilmOffset;float r=dot(d,d)/2.25;if(r<1.){float w=exp(-.5/(.284*.284)*r);current+=texture(uCurrent,vUv+vec2(x,y)*pixel)*w;total+=w;}}current/=max(1e-8,total);outColor=uWeight>.999?current:mix(texture(uPrevious,vUv),current,uWeight);}`,uniforms:{uCurrent:{value:null},uPrevious:{value:null},uWeight:{value:1},uFilmOffset:{value:new T.Vector2()}}});}
export function accumulationTargets(width:number,height:number){return [0,1].map(()=>new T.WebGLRenderTarget(width,height,{type:T.HalfFloatType,depthBuffer:false}));}

