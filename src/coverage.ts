import * as T from 'three';
import {fullscreenVertex} from './shaders';
type Reference={coverageMesh:T.Mesh<T.BufferGeometry,T.RawShaderMaterial>;coverageMaterial:T.RawShaderMaterial};
function peelTarget(){const t=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter});t.depthTexture=new T.DepthTexture(1,1,T.UnsignedIntType);return t;}
/** Native coverage traces four intersections through each reference, including
 * transparent brush texels. This deliberately differs from final paint alpha. */
export class CoveragePeeler{
 lastTarget:T.WebGLRenderTarget|null=null;
 private peels=[peelTarget(),peelTarget()];
 private totals=[0,1].map(()=>new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter,depthBuffer:false}));
 private scene=new T.Scene();private camera=new T.Camera();
 private union=new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader:`precision highp float;in vec2 vUv;uniform sampler2D uPrevious,uMask;out vec4 outColor;void main(){float a=texture(uPrevious,vUv).a,b=texture(uMask,vUv).a;outColor=vec4(0,0,0,1.-(1.-a)*(1.-b));}`,uniforms:{uPrevious:{value:null},uMask:{value:null}}});
 measure(renderer:T.WebGLRenderer,references:Reference[],aspect:number,detail:number,passIndex:number,pass:(m:T.RawShaderMaterial,t:T.WebGLRenderTarget)=>void){
  const spacing=Math.max(aspect,1)/(detail-1),size=new T.Vector2(Math.ceil(aspect/spacing)+1,Math.ceil(1/spacing)+1);
  for(const t of [...this.peels,...this.totals])t.setSize(size.x,size.y);
  renderer.setRenderTarget(this.totals[0]);renderer.setClearColor(0,0);renderer.clear();let total=0;
  for(const ref of references){
   const mesh=ref.coverageMesh,parent=mesh.parent,paint=mesh.material,cover=ref.coverageMaterial;
   this.scene.add(mesh);mesh.material=cover;
   cover.uniforms.uCoverageSize.value=size;cover.uniforms.uCoverageSpacing.value=spacing;cover.uniforms.uCoveragePassIndex.value=passIndex;
   for(let peel=0;peel<4;peel++){
    cover.uniforms.uPreviousDepth.value=this.peels[1-peel%2].depthTexture;cover.uniforms.uPeelNumber.value=peel;
    renderer.setRenderTarget(this.peels[peel%2]);renderer.render(this.scene,this.camera);
    this.union.uniforms.uPrevious.value=this.totals[total].texture;this.union.uniforms.uMask.value=this.peels[peel%2].texture;
    pass(this.union,this.totals[1-total]);total=1-total;
   }
   mesh.material=paint;this.scene.remove(mesh);parent?.add(mesh);
  }
  this.lastTarget=this.totals[total];return this.totals[total].texture;
 }
 dispose(){[...this.peels,...this.totals].forEach(t=>t.dispose());this.union.dispose();}
}
