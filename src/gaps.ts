import * as T from 'three';
import {common,fullscreenVertex} from './shaders';
const header=common+`in vec2 vUv;uniform sampler2D uLabels,uCoverage,uInput;uniform vec2 uSize;uniform float uSpacing,uAspect,uLayer,uPass,uOpacity,uJump;out vec4 color;
vec2 point(vec2 uv){return ((uv*uSize-.5)+vec2(.37,.61)*uPass)*uSpacing;}`;
const seed=header+`void main(){vec2 p=point(vUv),uv=p/vec2(uAspect,1);float label=floor(textureLod(uLabels,clamp(uv,0.,1.),0.).r*255.+.5);bool visible=all(greaterThanEqual(uv,vec2(0)))&&all(lessThanEqual(uv,vec2(1)))&&label==uLayer;float coverage=texelFetch(uCoverage,ivec2(gl_FragCoord.xy),0).a;color=visible&&coverage<=uOpacity*.92?vec4(p,1,coverage):vec4(0,0,0,0);}`;
const jump=header+`void main(){vec2 p=point(vUv);vec4 best=textureLod(uInput,vUv,0.);float dist=best.z>.5?dot(p-best.xy,p-best.xy):1e9;for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec2 uv=vUv+vec2(x,y)*uJump/uSize;if(any(lessThan(uv,vec2(0)))||any(greaterThan(uv,vec2(1))))continue;vec4 q=textureLod(uInput,uv,0.);float d=dot(p-q.xy,p-q.xy);if(q.z>.5&&d<dist){best=q;dist=d;}}color=best;}`;
const target=()=>new T.WebGLRenderTarget(1,1,{type:T.FloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter,depthBuffer:false});
/** Fine probes find gaps first; brush-sized cells then select one real gap.
 * This is bounded adaptive repair, rather than a uniform density increase. */
export class GapSelector{
 raw=target();nearest=[target(),target()];result=this.nearest[0];size=new T.Vector2();spacing=1;
 private uniforms={uLabels:{value:null as T.Texture|null},uCoverage:{value:null as T.Texture|null},uInput:{value:null as T.Texture|null},uSize:{value:this.size},uSpacing:{value:1},uAspect:{value:1},uLayer:{value:1},uPass:{value:0},uOpacity:{value:1},uJump:{value:1}};
 private materials=[seed,jump].map(fragmentShader=>new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader,uniforms:this.uniforms}));
 update(labels:T.Texture,coverage:T.Texture,aspect:number,detail:number,layer:number,passIndex:number,opacity:number,pass:(m:T.RawShaderMaterial,t:T.WebGLRenderTarget)=>void){
  this.spacing=Math.max(aspect,1)/(detail-1);this.size.set(Math.ceil(aspect/this.spacing)+1,Math.ceil(1/this.spacing)+1);
  for(const t of [this.raw,...this.nearest])t.setSize(this.size.x,this.size.y);
  Object.assign(this.uniforms,{uLabels:{value:labels},uCoverage:{value:coverage},uInput:{value:null},uSize:{value:this.size},uSpacing:{value:this.spacing},uAspect:{value:aspect},uLayer:{value:layer},uPass:{value:passIndex},uOpacity:{value:opacity},uJump:{value:1}});
  pass(this.materials[0],this.raw);let input=this.raw;
  let front=0;for(let step=2**Math.ceil(Math.log2(Math.max(this.size.x,this.size.y)));step>=1;step/=2){this.uniforms.uInput.value=input.texture;this.uniforms.uJump.value=step;pass(this.materials[1],this.nearest[front]);input=this.nearest[front];front=1-front;}
  this.result=input;
 }
 dispose(){[this.raw,...this.nearest].forEach(t=>t.dispose());this.materials.forEach(m=>m.dispose());}
}
