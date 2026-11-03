import {compactGaps} from './repair';
import {SourceSurfaces} from './surfaces';
import * as T from "three";
import { GLTFLoader, type GLTF } from "three/addons/loaders/GLTFLoader.js";
import { EXRLoader } from "three/addons/loaders/EXRLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import {
  fullscreenVertex,
  stateFragment,
  originalStateFragment,
  originalPathFragment,
  originalResampleFragment,originalBlurFragment,
  strokeVertex,
  pathFragment,pathFrameFragment,coverageFragment,
  strokeFragment,
  oilDepthFragment,
  originalResolveFragment,
  postFragment,
} from "./shaders";
import {
  type Shot,
  type Layer,
  type Settings,
  number as num,
  flag,
} from "./model";
import { FlowGuide } from "./flow";
import {screenSeeds,strokeRandom,ribbonRandom,sourceMeshSeeds,type ScreenSeed} from "./blenderRandom";
import {GapSelector} from "./gaps";
import {CoveragePeeler} from "./coverage";
import {loadBlenderDisplay} from "./display";
import {subpixelSamples,accumulationMaterial,accumulationTargets} from "./sampling";
import {yieldTask,waitForGpu} from './tasks';
import {PigmentField} from './pigmentField';
import type {SequenceFrame} from './sequences';
import {meshContourSamples,sourceCornerSelection,SourceVisibility,type SourceTopology,type ContourSample} from './nativeContours';
import type {PreparedGeometry} from './geometry-data';
import {encodeGeometry} from './geometry-data';
import {appearanceOnly,decodeStrokePaths} from './stroke-path-cache';
import {STUDIO_RENDER_SAMPLES} from './render-policy';
import {isBlackMainCharacter} from './paint-roles';
import {handBleedAt,type HandBleed} from './hand-bleed';

type Uniforms = Record<string, T.IUniform>;
const uniform = (value: unknown) => ({ value });
const v4 = (...v: number[]) =>
  new T.Vector4(...(v as [number, number, number, number]));
function rng(i: number) {
  let x = i | 0;
  x = Math.imul(x ^ (x >>> 16), 0x7feb352d);
  x = Math.imul(x ^ (x >>> 15), 0x846ca68b);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}
function material(
  vertexShader: string,
  fragmentShader: string,
  uniforms: Uniforms,
) {
  return new T.RawShaderMaterial({
    glslVersion: T.GLSL3,
    vertexShader,
    fragmentShader,
    uniforms,
  });
}
const copyFragment = `precision highp float;in vec2 vUv;uniform sampler2D uImage,uCanvasMap,uSourceLabels;uniform vec2 uJitter,uCanvasProjection;uniform float uOriginalCanvas,uCanvasScale,uCanvasBump,uCanvasDepth,uAspect;out vec4 color;
void main(){vec2 uv=vUv-uJitter*.5;color=texture(uImage,uv);if(uOriginalCanvas>.5){
 vec2 p=(uv*vec2(1.,1./uAspect)+1.)*uCanvasScale,dx=dFdx(p),dy=dFdy(p);vec3 weights=vec3(.2126,.7152,.0722);
 float value=dot(textureGrad(uCanvasMap,p,dx,dy).rgb,weights),height=value*uCanvasBump;
 vec2 dh=vec2(dot(textureGrad(uCanvasMap,p+dx*.1,dx,dy).rgb,weights),dot(textureGrad(uCanvasMap,p+dy*.1,dx,dy).rgb,weights))*uCanvasBump-height;
 vec2 ray=(uv*2.-1.)/uCanvasProjection;vec3 P=vec3(ray*uCanvasDepth,-uCanvasDepth),N=normalize(vec3(-ray,1.));
 vec3 Rx=cross(dFdy(P),N),Ry=cross(N,dFdx(P));float det=dot(dFdx(P),Rx);
 vec3 bump=normalize(.1*abs(det)*N-.001*sign(det)*(dh.x*Rx+dh.y*Ry));bump=normalize(mix(N,bump,.5));
 float light=dot(bump,vec3(0,.8,.6)),gray=.5+clamp(light,0.,1.)+.5*clamp((light-.8)/.2,0.,1.);
 color=vec4(vec3(value*gray),1);
}}`;

class StrokeLayer {
  state: T.WebGLRenderTarget;
  paths=[0,1].map(()=>new T.WebGLRenderTarget(1,1,{type:T.FloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter,depthBuffer:false}));
  pathMaterials:T.RawShaderMaterial[]=[];
  private nativeCurveTargets=[0,1].map(()=>new T.WebGLRenderTarget(1,1,{type:T.FloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter,depthBuffer:false}));
  private nativeCurveMaterials:T.RawShaderMaterial[]=[];
  coverageMaterial:T.RawShaderMaterial;
  coverageMesh:T.Mesh<T.InstancedBufferGeometry,T.RawShaderMaterial>;
  seeds: T.DataTexture;
  randomTextures: T.DataTexture[] = [];
  seedIds: number[]=[];
  stateMaterial: T.RawShaderMaterial;
  mesh: T.Mesh<T.InstancedBufferGeometry, T.RawShaderMaterial>;
  uniforms: Uniforms;
  count = 0;
  size = 1;
  private seedKey = "";
  private detail = 0;
  private originalVariant=false;
  private cachedTextures:T.DataTexture[]=[];
  cachedPathData:ReturnType<typeof decodeStrokePaths>|undefined;
  get pathSegments(){return this.detail;}
  depthMaterial:T.RawShaderMaterial;
  nativeBatches:{attribute:T.InterleavedBufferAttribute;count:number}[]=[];
  constructor(
    public description: Layer,
    private engine: PaintEngine,
    public coveragePass = 0,
  ) {
    this.state = new T.WebGLRenderTarget(1, 1, {
      type: T.FloatType,
      format: T.RGBAFormat,
      count: 4,
      minFilter: T.NearestFilter,
      magFilter: T.NearestFilter,
      depthBuffer: false,
    });
    this.seeds = new T.DataTexture(
      new Float32Array(4),
      1,
      1,
      T.RGBAFormat,
      T.FloatType,
    );
    this.uniforms = {
      uSeeds: uniform(this.seeds),
      uSeedShape: uniform(null),
      uSeedStyle: uniform(null),
      uLabels: uniform(null),
      uOwnMask:uniform(null),uHasOwnMask:uniform(0),
      uOwnBVH:uniform(null),uSceneBVH:uniform(null),uUseSurface:uniform(0),
      uColor: uniform(null),
      uNormals: uniform(null),
      uCoverage: uniform(null),
      uLayer: uniform(description.id),
      uAspect: uniform(engine.aspect),
      uSeed: uniform(0),
      uFrame: uniform(0),
      uUseCoverage: uniform(coveragePass > 0 ? 1 : 0),
      uOriginal:uniform(0),uGuide:uniform(engine.flow.target.texture),uGuideSurface:uniform(engine.flow.surface.texture),uGuideSize:uniform(engine.flow.size),
      uSourceDepth:uniform(engine.sourceDepthTarget.texture),
      uNativeSeedDepth:uniform(0),
      uDepthRange:uniform(new T.Vector2(.1,1000)),uWrapping:uniform(.5),
      uGapRaw: uniform(null),uGapNearest:uniform(null),uGapSize:uniform(new T.Vector2()),uCellSize:uniform(new T.Vector2()),uGapSpacing:uniform(1),
      uSourceProjection:uniform(new T.Vector2(engine.shot.camera.projection[0],engine.shot.camera.projection[5])),
      uStateSize: uniform(new T.Vector2(1, 1)),
      uLengths: uniform(v4()),
      uWidths: uniform(v4()),
      uOpacity: uniform(v4()),
      uDirection: uniform(v4()),
      uFit: uniform(v4()),
      uContours: uniform(v4()),
      uContourExtra: uniform(v4()),
      uColorVariation: uniform(v4()),
      uThreshold: uniform(0.5),
      uDistanceScale: uniform(0),
      uMinMax: uniform(0.2),
      uStraighten: uniform(0),
      uCoveragePass: uniform(coveragePass),
    };
    this.stateMaterial = material(
      fullscreenVertex,
      stateFragment,
      this.uniforms,
    );
    const geometry = new T.InstancedBufferGeometry();
    const segments = 10;
    const pos: number[] = [],
      uv: number[] = [],
      indices: number[] = [];
    for (let j = 0; j <= segments; j++)
      for (let i = 0; i < 5; i++) {
        pos.push(i / 4, j / segments, 0);
        uv.push(i / 4, j / segments);
      }
    for (let j = 0; j < segments; j++)
      for (let i = 0; i < 4; i++) {
        const a = j * 5 + i;
        indices.push(a, a + 1, a + 6, a, a + 6, a + 5);
      }
    geometry.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
    geometry.setAttribute("uv", new T.Float32BufferAttribute(uv, 2));
    geometry.setIndex(indices);
    const uniforms: Uniforms = {
      ...engine.handBleedUniforms,
      uState0: uniform(this.state.textures[0]),
      uOriginal:this.uniforms.uOriginal,
      uNativeNear:uniform(.1),
      uNativeClip:uniform(new T.Vector2(-1,-.2)),
      uWinner:uniform(engine.originalWinnerTarget.texture),uUseWinner:uniform(0),
      uSeedStyle: this.uniforms.uSeedStyle,
      uColor:this.uniforms.uColor,
      uState1: uniform(this.state.textures[1]),
      uState2: uniform(this.state.textures[2]),
      uState3: uniform(this.state.textures[3]),
      uStateSize: this.uniforms.uStateSize,
      uCoverageMode:uniform(0),uCoverageSize:uniform(new T.Vector2()),uCoverageSpacing:uniform(1),uCoveragePassIndex:uniform(0),
      uPath:uniform(this.paths[1].texture),uCurvePositions:uniform(this.paths[0].texture),uPathPoints:uniform(11),
      uLabels: this.uniforms.uLabels,
      uNormals: this.uniforms.uNormals,
      uAspect: this.uniforms.uAspect,
      uLayer: this.uniforms.uLayer,
      uCoveragePass:this.uniforms.uCoveragePass,
      uContours: this.uniforms.uContours,
      uContourExtra: this.uniforms.uContourExtra,
      uStraighten: this.uniforms.uStraighten,
      uDirection:this.uniforms.uDirection,
      uWrapping:this.uniforms.uWrapping,
      uNativePrevious:uniform(null),uNativeIteration:uniform(0),uNativeSteps:uniform(5),uNativeSmooth:uniform(1),
      uNativeSpiralBasis:uniform(new T.Vector4(1,0,0,1)),
      uNativePreferred:uniform(new T.Vector2(0,1)),
      uGuide: uniform(engine.flow.target.texture),
      uGuideSize: uniform(engine.flow.size),
      uGuideSurface: uniform(engine.flow.surface.texture),
      uBoundary: uniform(engine.flow.boundary.texture),
      uProjection: uniform(new T.Vector2(engine.shot.camera.projection[0],engine.shot.camera.projection[5])),
      uJitter:uniform(engine.jitter),
      uBrush: uniform(null),
      uContrast: uniform(0.5),
      uDebug:uniform(0),uAlphaSample:uniform(0),uHashCamera:uniform(new T.Vector3()),uHashRotation:uniform(new T.Matrix3()),uNativeView:uniform(new T.Matrix4()),
      uFirmness: uniform(1),
      uBump: uniform(1),
      uCanvas: uniform(0),
      uPass: uniform(0),
      uPixel: uniform(new T.Vector2()),
      uColorVariation: this.uniforms.uColorVariation,
    };
    this.pathMaterials=[material(fullscreenVertex,pathFragment,uniforms),material(fullscreenVertex,pathFrameFragment,uniforms)];
    this.nativeCurveMaterials=[material(fullscreenVertex,originalResampleFragment,uniforms),material(fullscreenVertex,originalBlurFragment,uniforms)];
    const paintMaterial = material(strokeVertex, strokeFragment, uniforms);
    this.depthMaterial=material(strokeVertex,oilDepthFragment,uniforms);this.depthMaterial.side=T.DoubleSide;this.depthMaterial.depthWrite=true;this.depthMaterial.depthFunc=T.LessEqualDepth;
    this.coverageMaterial=material("#define COVERAGE_GEOMETRY\n"+strokeVertex,coverageFragment,{...uniforms,uCoverageMode:uniform(1),uPreviousDepth:uniform(null),uPeelNumber:uniform(0)});
    this.coverageMesh=new T.Mesh(new T.InstancedBufferGeometry(),this.coverageMaterial);this.coverageMesh.frustumCulled=false;
    this.coverageMaterial.side=T.DoubleSide;this.coverageMaterial.depthWrite=true;this.coverageMaterial.blending=T.NoBlending;
    paintMaterial.transparent = true;
    paintMaterial.depthWrite = true;
    paintMaterial.depthTest = true;
    paintMaterial.side = T.DoubleSide;
    this.mesh = new T.Mesh(geometry, paintMaterial);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder =
      description.name === "Background"
        ? 0
        : description.name === "Shadow"
          ? 1
          : 2;
    this.reseed(description.settings);
  }
  reseed(s: Settings) {
    const density = num(
        s,
        this.engine.renderQuality ? "Render Density" : "Viewport Density",
        12,
      ),
      threshold = num(s, "Density Threshold", 0.5),
      seed =
        num(s, "Seed") +
        (flag(s, "Random Seed Per Frame")
          ? Math.floor(this.engine.time * this.engine.shot.fps)
          : 0)+(flag(s,'Original Demo')?(flag(s,'Random Seed Per Frame')?2:4):0);
    const key = JSON.stringify([
      density,
      threshold,
      seed,
      flag(s,'Original Demo'),this.engine.nativeSeedRevision,this.engine.aspect,this.engine.camera.projectionMatrix.elements[5],
      num(s,"Contour Resolution",160),
      this.engine.layerBounds.get(this.description.id),
      ...(this.coveragePass>0?[
        "Coverage Detail",
        "Min Stroke Width",
        "Max Stroke Width",
        "Min Stroke Length",
        "Max Stroke Length",
        "Fill Coverage",
        "Curve Detail Level",
        "Max Stroke Opacity",
      ].map((k) => s[k]):[num(s,'Curve Detail Level',5),num(s,'Max Stroke Opacity',1)>0]),
    ]);
    if (key === this.seedKey) return;
    this.seedKey = key;
    this.engine.geometryStats.seedUploads++;
    const original=flag(s,'Original Demo'),guideWidth=original?256:Math.min(192,Math.max(64,Math.round(num(s,"Contour Resolution",160))));
    const budget=Math.min(1000000,Math.floor(this.engine.renderer.capabilities.maxTextureSize/(2*num(s,'Curve Detail Level',5)+(original?2:1)))**2);
    const projectedDensity=original?Math.min(budget/(1.44*this.engine.aspect),density*2**density*4/Math.max(.0001,this.engine.camera.projectionMatrix.elements[5]**2)):density*density*40;
    const meshCloud=original?this.engine.assignedSourceSeeds(this.description.id,density,threshold,seed):null;this.uniforms.uNativeSeedDepth.value=meshCloud?2:0;
    let cloud=this.coveragePass>0||num(s,'Max Stroke Opacity',1)<=0?[]:meshCloud??screenSeeds(this.engine.aspect,guideWidth,Math.max(32,Math.round(guideWidth/this.engine.aspect)),projectedDensity*2*threshold,seed);
    if(original&&cloud.length>budget)cloud=cloud.slice(0,budget);
    let count=cloud.length;
    let candidates: number[] = [];
    if (this.coveragePass > 0) {
      const detail=num(s,"Coverage Detail",512),bounds=this.engine.layerBounds.get(this.description.id)??[0,0,1,1];
      const spacing=Math.max(this.engine.aspect,1)/(detail-1);
      const cx=Math.max(spacing,(num(s,"Min Stroke Width")+num(s,"Max Stroke Width",1))*.005*.45);
      const cy=Math.max(spacing,(num(s,"Min Stroke Length")+num(s,"Max Stroke Length",1))*.05*.35);
      (this.uniforms.uCellSize.value as T.Vector2).set(cx,cy);
      const shift=(this.coveragePass-1)*.381966;
      count = flag(s, "Fill Coverage") ? candidates.length / 4 : 0;
    }
    this.size = Math.max(1, Math.ceil(Math.sqrt(count)));
    const data = new Float32Array(this.size * this.size * 4);
    if (this.coveragePass > 0) data.set(candidates.slice(0, count * 4));
    else for(let i=0;i<count;i++){data[i*4]=cloud[i].x;data[i*4+1]=cloud[i].y;data[i*4+2]=cloud[i].id;data[i*4+3]=1;}
    const shape=new Float32Array(this.size*this.size*4),style=new Float32Array(this.size*this.size*4);
    this.seedIds=[];
    for(let i=0;i<count;i++){
      const id=this.coveragePass>0?candidates[i*4+2]:cloud[i].id;
      this.seedIds.push(id);
      const values=strokeRandom(id,seed);shape.set(original?[...ribbonRandom(id),0]:values.shape,i*4);style.set(values.style,i*4);
      data[i*4+2]=this.coveragePass>0?i:Math.fround(id|0);
      const mod=((Math.fround(id|0)%1021)+1021)%1021;data[i*4+3]=meshCloud?(cloud[i].depth??0)+.5:1+Math.fround(Math.fround(mod*Math.fround(.61803398875))%1);
    }
    this.randomTextures.forEach(t=>t.dispose());this.randomTextures=[shape,style].map(values=>{const texture=new T.DataTexture(values,this.size,this.size,T.RGBAFormat,T.FloatType);texture.needsUpdate=true;return texture;});
    this.uniforms.uSeedShape.value=this.randomTextures[0];this.uniforms.uSeedStyle.value=this.randomTextures[1];
    this.count = count;
    this.seeds.dispose();
    this.seeds = new T.DataTexture(
      data,
      this.size,
      this.size,
      T.RGBAFormat,
      T.FloatType,
    );
    this.seeds.needsUpdate = true;
    this.uniforms.uSeeds.value = this.seeds;
    this.state.setSize(this.size, this.size);
    (this.uniforms.uStateSize.value as T.Vector2).set(this.size, this.size);
    this.mesh.geometry.setAttribute(
      "aIndex",
      new T.InstancedBufferAttribute(
        Float32Array.from({ length: count }, (_, i) => i),
        1,
      ),
    );
    this.mesh.geometry.instanceCount = count;
  }
  coverageSeeds(g:GapSelector,s:Settings){
    const raw=new Float32Array(g.raw.width*g.raw.height*4);this.engine.renderer.readRenderTargetPixels(g.raw,0,0,g.raw.width,g.raw.height,raw);
    const cell=this.uniforms.uCellSize.value as T.Vector2;
    const selected=flag(s,"Fill Coverage")?compactGaps(raw,cell.x,cell.y,num(s,"Directional Flow"),this.coveragePass-1,g.spacing):[];
    this.count=selected.length;this.size=Math.max(1,Math.ceil(Math.sqrt(this.count)));const data=new Float32Array(this.size*this.size*4);
    selected.forEach((c,i)=>data.set([c.x/this.engine.aspect,c.y,0,1],i*4));
    this.seeds.dispose();this.seeds=new T.DataTexture(data,this.size,this.size,T.RGBAFormat,T.FloatType);this.seeds.needsUpdate=true;this.uniforms.uSeeds.value=this.seeds;
    this.state.setSize(this.size,this.size);(this.uniforms.uStateSize.value as T.Vector2).set(this.size,this.size);
    this.mesh.geometry.setAttribute('aIndex',new T.InstancedBufferAttribute(Float32Array.from({length:this.count},(_,i)=>i),1));this.mesh.geometry.instanceCount=this.count;
  }
  clear(){this.count=0;this.mesh.geometry.instanceCount=0;this.coverageMesh.geometry.instanceCount=0;}
  updateAppearance(s:Settings){
    const p=this.mesh.material.uniforms;p.uBump.value=num(s,"Bump Strength",1);p.uCanvas.value=num(s,"Canvas Strength");p.uColorVariation.value=v4(num(s,"Hue Vairation"),num(s,"Saturation Variation"),num(s,"Value Variation"),0);
  }
  update(s: Settings) {
    this.cachedTextures.forEach(t=>t.dispose());this.cachedTextures=[];this.cachedPathData=undefined;
    for(let i=0;i<4;i++)this.mesh.material.uniforms['uState'+i].value=this.state.textures[i];
    this.mesh.material.uniforms.uPath.value=this.paths[1].texture;
    this.reseed(s);
    const segments = Math.max(
      2,
      Math.round(num(s, "Curve Detail Level", 5) * 2)+(flag(s,'Original Demo')?1:0),
    );
    if (segments !== this.detail) {
      this.detail = segments;
      const pos: number[] = [],
        uv: number[] = [],
        indices: number[] = [];
      for (let j = 0; j <= segments; j++)
        for (let i = 0; i < 5; i++) {
          pos.push(i / 4, j / segments, 0);
          uv.push(i / 4, j / segments);
        }
      for (let j = 0; j < segments; j++)
        for (let i = 0; i < 4; i++) {
          const a = j * 5 + i;
          indices.push(a, a + 1, a + 6, a, a + 6, a + 5);
        }
      this.mesh.geometry.setAttribute(
        "position",
        new T.Float32BufferAttribute(pos, 3),
      );
      this.mesh.geometry.setAttribute(
        "uv",
        new T.Float32BufferAttribute(uv, 2),
      );
      this.mesh.geometry.setIndex(indices);
    }
    const u = this.uniforms;
    u.uAspect.value=this.engine.aspect;
    const original=flag(s,'Original Demo');u.uOriginal.value=original?1:0;
    const range=this.engine.nativeDepthRanges.get(this.description.id)??[.1,1000];(u.uDepthRange.value as T.Vector2).set(...range);u.uWrapping.value=num(s,'Wrapping',.5);
    if(original!==this.originalVariant){this.originalVariant=original;this.stateMaterial.dispose();this.stateMaterial=material(fullscreenVertex,original?originalStateFragment:stateFragment,this.uniforms);this.pathMaterials[0].dispose();this.pathMaterials[0]=material(fullscreenVertex,original?originalPathFragment:pathFragment,this.mesh.material.uniforms);}
    (u.uSourceProjection.value as T.Vector2).set(this.engine.camera.projectionMatrix.elements[0],this.engine.camera.projectionMatrix.elements[5]);
    (this.mesh.material.uniforms.uProjection.value as T.Vector2).copy(u.uSourceProjection.value);
    (this.mesh.material.uniforms.uNativeClip.value as T.Vector2).set(this.engine.camera.projectionMatrix.elements[10],this.engine.camera.projectionMatrix.elements[14]);
    if(this.coveragePass>0){
      const g=this.engine.gaps;g.update(this.engine.labels!,this.engine.coverageTexture??this.engine.coverageTarget.texture,this.engine.aspect,num(s,"Coverage Detail",512),this.description.id,this.coveragePass-1,num(s,"Max Stroke Opacity",1),(m,t)=>this.engine.pass(m,t));
      this.coverageSeeds(g,s);
      u.uGapRaw.value=g.raw.texture;u.uGapNearest.value=g.result.texture;u.uGapSize.value=g.size;u.uGapSpacing.value=g.spacing;
    }
    const surface=this.engine.surfaces.get(this.description.id,this.engine.sourceMode==="plate");u.uOwnBVH.value=surface.own;u.uSceneBVH.value=surface.all;u.uUseSurface.value=!original&&surface.all?1:0;
    this.coverageMesh.geometry.dispose();const flat=this.mesh.geometry.toNonIndexed(),coverGeometry=new T.InstancedBufferGeometry();coverGeometry.setAttribute('position',flat.getAttribute('position'));coverGeometry.setAttribute('uv',flat.getAttribute('uv'));coverGeometry.setAttribute('aIndex',this.mesh.geometry.getAttribute('aIndex'));coverGeometry.instanceCount=this.count;this.coverageMesh.geometry=coverGeometry;
    u.uLabels.value = this.engine.labels;
    u.uOwnMask.value=this.engine.sourceMode==="plate"?this.engine.plateMasks.get(this.description.id):this.engine.ownTargets.get(this.description.id)?.texture;u.uHasOwnMask.value=u.uOwnMask.value?1:0;
    u.uColor.value = this.engine.pigmentColor??this.engine.sourceColor;
    u.uNormals.value = this.engine.normals;
    u.uCoverage.value = this.engine.coverageTarget.texture;
    u.uLengths.value = v4(
      num(s, "Min Stroke Length"),
      num(s, "Max Stroke Length", 1),
      num(s, "Length Threshold", 0.5),
      0,
    );
    u.uWidths.value = v4(
      num(s, "Min Stroke Width"),
      num(s, "Max Stroke Width", 1),
      num(s, "Width Threshold", 0.5),
      0,
    );
    u.uOpacity.value = v4(
      num(s, "Min Stroke Opacity", 1),
      num(s, "Max Stroke Opacity", 1),
      num(s, "Opacity Threshold", 0.5),
      0,
    );
    u.uDirection.value = v4(
      num(s, "Directional Flow"),
      num(s, "Direction Factor"),
      flag(s, "Align Curve Direction") ? 1 : 0,
      0,
    );
    u.uFit.value = v4(
      num(s, "Feature Fit", 1),
      num(s, "Spill Balance", 0.25),
      0,
      0,
    );
    u.uContours.value = v4(
      flag(s, "Contour Guide") ? 1 : 0,
      num(s, "Contour Strength", 0.85),
      num(s, "Contour Radius", 0.12),
      num(s, "Surface Flow", 0.25),
    );
    u.uMinMax.value = num(s, "Min/Max Threshold", 0.2);
    u.uDistanceScale.value = num(s, "Distance Stroke Scale");
    u.uStraighten.value = num(s, "Straighten");
    u.uSeed.value = num(s, "Seed");
    u.uContourExtra.value = v4(
      num(s, "Contour Clearance", 0.015),
      num(s, "Contour Avoidance"),
      num(s, "Contour Resolution", 160),
      num(s, "Spill Balance", 0.25),
    );
    const p = this.mesh.material.uniforms;
    p.uBrush.value = this.engine.brush;
    p.uContrast.value = num(s, "Brush Contrast", 0.5);
    p.uFirmness.value = num(s, "Oil Edge Firmness", 1);
    p.uBump.value = num(s, "Bump Strength", 1);
    (p.uHashCamera.value as T.Vector3).copy(this.engine.camera.position);
    (p.uHashRotation.value as T.Matrix3).setFromMatrix4(this.engine.camera.matrixWorld);
    (p.uNativeView.value as T.Matrix4).copy(this.engine.camera.matrixWorldInverse);
    p.uCanvas.value = num(s, "Canvas Strength");
    (p.uPixel.value as T.Vector2).set(
      1 / this.engine.canvas.width,
      1 / this.engine.canvas.height,
    );
    u.uColorVariation.value = v4(
      num(s, "Hue Vairation"),
      num(s, "Saturation Variation"),
      num(s, "Value Variation"),
      0,
    );
    u.uFrame.value = flag(s, "Random Seed Per Frame")
      ? Math.floor(this.engine.time * this.engine.shot.fps)
      : 0;
    const guide=original?this.engine.originalFlows[this.description.id===2?1:0].textures(false,1024):this.engine.flow.textures(this.engine.sourceMode==='plate',num(s,"Contour Resolution",160));
    u.uGuide.value=guide.contour;u.uGuideSurface.value=guide.surface;u.uGuideSize.value=guide.size;
    p.uGuide.value=guide.contour;p.uBoundary.value=guide.actor;p.uGuideSurface.value=guide.surface;p.uGuideSize.value=guide.size;
    const cached=this.engine.cachedPaths.get(this.description.name);
    if(!this.coveragePass&&cached&&cached.size===this.size&&cached.count===this.count&&cached.detail===segments&&this.engine.pathCacheMatches(cached)){
      const p=this.mesh.material.uniforms;this.cachedPathData=cached;
      for(const name of ['state0','state1','state2','state3','path']){
        const texture=new T.DataTexture(cached.arrays[name] as Float32Array,this.size,name==='path'?this.size*(segments+1):this.size,T.RGBAFormat,T.FloatType);texture.minFilter=T.NearestFilter;texture.magFilter=T.NearestFilter;texture.needsUpdate=true;this.cachedTextures.push(texture);p[name==='path'?'uPath':'uState'+name.at(-1)].value=texture;
      }
      p.uPathPoints.value=segments+1;
      const indices=cached.arrays.indices as Float32Array,indexBuffer=new T.InstancedInterleavedBuffer(indices,1);
      this.nativeBatches=[];for(let i=0;i<indices.length;i+=512)this.nativeBatches.push({attribute:new T.InterleavedBufferAttribute(indexBuffer,1,i),count:Math.min(512,indices.length-i)});
      this.mesh.geometry.setAttribute('aIndex',new T.InterleavedBufferAttribute(indexBuffer,1,0));this.mesh.geometry.instanceCount=indices.length;
      this.engine.pathStats.restores++;return;
    }
    this.engine.pathStats.calculations++;
    this.engine.pass(this.stateMaterial, this.state);
    if(original){
      // Seed candidates cover the camera plane, but only the visible source
      // contributes strokes. Do not submit millions of rejected ribbon vertices.
      const shapes=new Float32Array(this.size*this.size*4);
      this.engine.renderer.readRenderTargetPixels(this.state,0,0,this.size,this.size,shapes,undefined,0);
      const visible:number[]=[];for(let i=0;i<this.count;i++)if(shapes[i*4+2]>0)visible.push(i);
      // Keep IDs and geometry unchanged; submit near strokes first so hidden
      // fragments fail depth testing before expensive alpha/texture work.
      const styles=new Float32Array(shapes.length);this.engine.renderer.readRenderTargetPixels(this.state,0,0,this.size,this.size,styles,undefined,1);
      visible.sort((a,b)=>styles[a*4+1]-styles[b*4+1]||a-b);
      const indexBuffer=new T.InstancedInterleavedBuffer(Float32Array.from(visible),1);
      // Retain the exact front-to-back instance order while amortizing render
      // traversal and command submission for close-up shots with 40k strokes.
      const batchSize=512;
      this.nativeBatches=[];for(let i=0;i<visible.length;i+=batchSize)this.nativeBatches.push({attribute:new T.InterleavedBufferAttribute(indexBuffer,1,i),count:Math.min(batchSize,visible.length-i)});
      this.mesh.geometry.setAttribute('aIndex',new T.InterleavedBufferAttribute(indexBuffer,1,0));this.mesh.geometry.instanceCount=visible.length;
    }
    p.uPathPoints.value=segments+1;for(const target of this.paths)target.setSize(this.size,this.size*(segments+1));
    if(original){const steps=Math.round(num(s,'Curve Detail Level',5));const normal=new T.Vector3(0,0,-1).applyQuaternion(this.engine.camera.quaternion),preferred=normal.clone().cross(new T.Vector3(0,0,1)).applyAxisAngle(normal,num(s,'Directional Flow')).applyQuaternion(this.engine.camera.quaternion.clone().invert());(p.uNativePreferred.value as T.Vector2).set(preferred.x,preferred.y);p.uNativeSteps.value=steps;p.uNativeSmooth.value=num(s,'Smooth Iterations',1);const cameraQ=this.engine.camera.quaternion,spiralQ=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,0,1),new T.Vector3(0,0,-1).applyQuaternion(cameraQ)),inverseCamera=cameraQ.clone().invert(),sx=new T.Vector3(1,0,0).applyQuaternion(spiralQ).applyQuaternion(inverseCamera),sy=new T.Vector3(0,1,0).applyQuaternion(spiralQ).applyQuaternion(inverseCamera);(p.uNativeSpiralBasis.value as T.Vector4).set(sx.x,sx.y,sy.x,sy.y);for(const target of this.nativeCurveTargets)target.setSize(this.size,this.size*(segments+1));
      for(let iteration=0;iteration<=steps;iteration++){p.uNativeIteration.value=iteration;p.uNativePrevious.value=this.nativeCurveTargets[1-iteration%2].texture;this.engine.pass(this.pathMaterials[0],this.nativeCurveTargets[iteration%2]);}
      p.uCurvePositions.value=this.nativeCurveTargets[steps%2].texture;this.engine.pass(this.nativeCurveMaterials[0],this.paths[0]);
      const smoothing=Math.max(0,Math.min(12,Math.round(num(s,'Smooth Iterations',1))));let positions=this.paths[0].texture;
      for(let i=0;i<smoothing;i++){p.uCurvePositions.value=positions;const target=this.nativeCurveTargets[i%2];this.engine.pass(this.nativeCurveMaterials[1],target);positions=target.texture;}
      p.uCurvePositions.value=positions;this.engine.pass(this.pathMaterials[1],this.paths[1]);p.uCurvePositions.value=this.paths[0].texture;
    }else{this.engine.pass(this.pathMaterials[0],this.paths[0]);this.engine.pass(this.pathMaterials[1],this.paths[1]);}
  }
  dispose() {
    this.cachedTextures.forEach(t=>t.dispose());
    this.coverageMaterial.dispose();this.coverageMesh.geometry.dispose();
    this.paths.forEach(t=>t.dispose());this.pathMaterials.forEach(m=>m.dispose());
    this.nativeCurveTargets.forEach(t=>t.dispose());this.nativeCurveMaterials.forEach(m=>m.dispose());
    this.state.dispose();
    this.seeds.dispose();
    this.randomTextures.forEach(t=>t.dispose());
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
    this.depthMaterial.dispose();
    this.stateMaterial.dispose();
  }
}

export class PaintEngine {
  handBleed:HandBleed|undefined;
  handBleedPreviewFrame:number|undefined;
  readonly handBleedUniforms={uBleedLabels:uniform(null),uBleedCenter:uniform(new T.Vector3()),uBleedRadius:uniform(0),uBleedFeather:uniform(1),uBleedStrength:uniform(0),uBleedArm:uniform(Array.from({length:6},()=>new T.Vector4())),uBleedArmFeather:uniform(0)};
  setHandBleedPreviewFrame(frame?:number){
    if(frame!==undefined&&!Number.isFinite(frame))throw Error('Invalid hand-bleed preview frame.');
    this.handBleedPreviewFrame=frame;this.requestRender();
  }
  private syncHandBleed(){
    const u=this.handBleedUniforms,effect=this.handBleed;
    u.uBleedLabels.value=this.labels;
    if(!effect){u.uBleedStrength.value=0;return;}
    const phase=handBleedAt(effect,this.handBleedPreviewFrame??effect.sourceFrame);
    (u.uBleedCenter.value as T.Vector3).fromArray(effect.center).applyMatrix4(this.camera.matrixWorldInverse);
    u.uBleedRadius.value=phase.radius;u.uBleedFeather.value=phase.feather;u.uBleedStrength.value=phase.strength;
    u.uBleedArmFeather.value=effect.arm?effect.armFeather!:0;
    effect.arm?.forEach((capsule,i)=>{
      for(const [j,point] of [capsule.start,capsule.end].entries()){
        const p=new T.Vector3().fromArray(point).applyMatrix4(this.camera.matrixWorldInverse);
        (u.uBleedArm.value as T.Vector4[])[i*2+j].set(p.x,p.y,p.z,capsule.radius);
      }
    });
  }
  readonly geometryStats={preparedFrames:0,contourBuilds:0,seedBuilds:0,seedUploads:0};
  readonly pathStats={calculations:0,restores:0};
  cachedPaths=new Map<string,ReturnType<typeof decodeStrokePaths>>();
  pathCacheMatches(cached:ReturnType<typeof decodeStrokePaths>){return cached.width===this.canvas.width&&cached.height===this.canvas.height&&cached.quality===Number(this.renderQuality);}
  useCachedPaths(buffers:Map<string,ArrayBuffer>){this.cachedPaths=new Map([...buffers].map(([name,buffer])=>[name,decodeStrokePaths(buffer)]));}
  captureStrokePaths(){
    const buffers=new Map<string,ArrayBuffer>();
    for(const layer of this.layers){
      if(this.hiddenLayers.has(layer.description.name))continue;
      const arrays:Record<string,Float32Array|Float64Array>={meta:new Float64Array([layer.size,layer.count,layer.pathSegments,this.canvas.width,this.canvas.height,Number(this.renderQuality)])};
      if(layer.cachedPathData){for(const name of ['state0','state1','state2','state3','path','indices'])arrays[name]=layer.cachedPathData.arrays[name] as Float32Array;}
      else{
        for(let i=0;i<4;i++){const data=new Float32Array(layer.size*layer.size*4);this.renderer.readRenderTargetPixels(layer.state,0,0,layer.size,layer.size,data,undefined,i);arrays['state'+i]=data;}
        const points=layer.mesh.material.uniforms.uPathPoints.value as number,data=new Float32Array(layer.size*layer.size*points*4);this.renderer.readRenderTargetPixels(layer.paths[1],0,0,layer.size,layer.size*points,data);arrays.path=data;
        const attribute=layer.mesh.geometry.getAttribute('aIndex');arrays.indices=Float32Array.from({length:layer.mesh.geometry.instanceCount},(_,i)=>attribute.getX(i));
      }
      buffers.set(layer.description.name,encodeGeometry(arrays));
    }return buffers;
  }
  nativeSeedRevision=0;
  private nativeSeedSource:{data:Float32Array;triangles:Uint32Array;parts:SequenceFrame['parts'];selection?:Uint8Array}|null=null;
  private nativeSeedCache=new Map<string,ScreenSeed[]>();
  private nativeVisibility:SourceVisibility|null=null;
  nativeDepthRanges=new Map<number,[number,number]>();
  renderQuality = true;
  suspendPreview=false;previewSampleCount=0;readonly previewSampleLimit=STUDIO_RENDER_SAMPLES;
  previewRevision=0;
  previewEditPending=false;
  readonly previewStats={sampleDraws:0,displayDraws:0};
  get previewSettled(){return !this.previewEditPending&&!this.exporting&&!this.sourcePreview&&!this.stateDirty&&!this.dirty&&this.renderMode==='paint'&&this.previewSampleCount===this.previewSampleLimit;}
  private previewFilm:T.WebGLRenderTarget[]=[];private previewBlend=accumulationMaterial();private previewOffsets=subpixelSamples(STUDIO_RENDER_SAMPLES);
  jitter=new T.Vector2();
  guideVersion = 1;
  flow = new FlowGuide();
  originalFlows=[new FlowGuide(),new FlowGuide()];
  private nativeTopology:SourceTopology[]|null=null;private nativeContourCache=new Map<number,ContourSample[]>();private nativeSourceHeight=1080;
  gaps = new GapSelector();
  coverage=new CoveragePeeler();coverageTexture:T.Texture|null=null;
  renderer: T.WebGLRenderer;
  camera: T.PerspectiveCamera;
  controls: OrbitControls;
  aspect: number;
  scene = new T.Scene();
  paintScene = new T.Scene();
  quadScene = new T.Scene();
  quad: T.Mesh;
  screenCamera = new T.Camera();
  colorTarget: T.WebGLRenderTarget;
  labelTarget: T.WebGLRenderTarget;
  normalTarget: T.WebGLRenderTarget;
  sourceDepthTarget=new T.WebGLRenderTarget(1,1,{type:T.FloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter});
  originalWinnerTarget=new T.WebGLRenderTarget(1,1,{type:T.FloatType,count:4,minFilter:T.NearestFilter,magFilter:T.NearestFilter});
  private originalResolveMaterial=material(fullscreenVertex,originalResolveFragment,{...this.handBleedUniforms,uNative0:uniform(this.originalWinnerTarget.textures[0]),uNative1:uniform(this.originalWinnerTarget.textures[1]),uNative2:uniform(this.originalWinnerTarget.textures[2]),uNative3:uniform(this.originalWinnerTarget.textures[3]),uColor:uniform(null),uBrush:uniform(null),uNativeVariation:uniform(Array.from({length:4},()=>new T.Vector4())),uNativeAppearance:uniform(Array.from({length:4},()=>new T.Vector4())),uProjection:uniform(new T.Vector2()),uJitter:uniform(this.jitter),uResolution:uniform(new T.Vector2()),uDebug:uniform(0),uAlphaSample:uniform(0)});
  private sourceDepthMaterial=new T.ShaderMaterial({vertexShader:'varying float z;void main(){vec4 p=modelViewMatrix*vec4(position,1.);z=-p.z;gl_Position=projectionMatrix*p;}',fragmentShader:'varying float z;void main(){gl_FragColor=vec4(z,0.,0.,1.);}',side:T.DoubleSide});
  paintTarget: T.WebGLRenderTarget;
  coverageTarget: T.WebGLRenderTarget;
  sourceColor: T.Texture | null = null;
  pigmentColor:T.Texture|null=null;
  pigmentField=new PigmentField();
  labels: T.Texture | null = null;
  normals: T.Texture | null = null;
  brush: T.Texture | null = null;
  surfaces=new SourceSurfaces();
  plateMasks=new Map<number,T.Texture>();
  ownTargets=new Map<number,T.WebGLRenderTarget>();
  maskMaterial=new T.MeshBasicMaterial({color:0xffffff,toneMapped:false,side:T.DoubleSide});
  plateColor: T.Texture | null = null;
  plateLabels: T.Texture | null = null;
  plateNormals: T.Texture | null = null;
  layers: StrokeLayer[] = [];
  fills: StrokeLayer[][] = [];
  fillScene = new T.Scene();
  coverageScene = new T.Scene();
  layerBounds = new Map<number, number[]>();
  plateBounds = new Map<number, number[]>();
  copyMaterial: T.RawShaderMaterial;
  postMaterial: T.RawShaderMaterial;
  gltf: GLTF | null = null;
  mixer: T.AnimationMixer | null = null;
  sourceMode: "plate" | "gltf" = "plate";
  renderMode: "paint" | "source" = "paint";
  playing = false;
  time = 0;
  dirty = true;
  ready = false;
  lastMs = 0;
  generationMs = 0;
  lastFrame = performance.now();
  frameHandle = 0;
  roleMap = new Map<T.Mesh, number>();
  originalMaterials = new Map<T.Mesh, T.Material | T.Material[]>();
  private settings = new Map<string, Settings>();
  private changedLayers = new Set<string>();
  private frameListeners = new Set<() => void>();
  private stateDirty = true;
  private liveSourceDirty = true;
  private labelMaterials = new Map<number, T.MeshBasicMaterial>();
  private normalMaterial = new T.MeshNormalMaterial();
  private sequenceGroup = new T.Group();
  private sequenceLighting:T.Texture|null=null;
  private sequencePigmentLighting:T.Texture|null=null;
  private sequenceTransmissionLighting:T.Texture|null=null;
  private sequenceRestore:{camera:T.Matrix4;projection:T.Matrix4;aspect:number;fps:number;time:number;roles:Map<T.Mesh,number>;materials:Map<T.Mesh,T.Material|T.Material[]>}|null=null;
  private exporting=false;
  graphicsInfo(){const gl=this.renderer.getContext(),extension=gl.getExtension('WEBGL_debug_renderer_info');return String(extension?gl.getParameter(extension.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER));}
  private canvasMap:T.Texture|null=null;
  private lastPass='initialization';
  private pigmentDirty=false;
  constructor(
    public canvas: HTMLCanvasElement,
    public shot: Shot,
  ) {
    this.aspect = shot.resolution[0] / shot.resolution[1];
    const rendererOptions:T.WebGLRendererParameters={
      canvas,
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    };
    let contextError='';const creationError=(event:Event)=>{contextError=(event as WebGLContextEvent).statusMessage;};canvas.addEventListener('webglcontextcreationerror',creationError);
    try{try{this.renderer=new T.WebGLRenderer(rendererOptions);}catch(e){if(/blocked|disabled/i.test(contextError))throw e;this.renderer=new T.WebGLRenderer({...rendererOptions,antialias:false,powerPreference:'default'});}}
    catch(e){throw new Error(`${String(e)} ${contextError}`.trim());}finally{canvas.removeEventListener('webglcontextcreationerror',creationError);}
    this.originalWinnerTarget.depthTexture=new T.DepthTexture(1,1,T.FloatType);
    this.renderer.setPixelRatio(1);
    this.renderer.outputColorSpace = T.LinearSRGBColorSpace;
    this.renderer.toneMapping = T.NoToneMapping;
    this.renderer.debug.onShaderError = (gl, program, vs, fs) => {
      console.error(
        "Custom Paint GLSL",this.lastPass,'context lost',gl.isContextLost(),
        gl.getProgramInfoLog(program),
        gl.getShaderInfoLog(vs),
        gl.getShaderInfoLog(fs),
      );
      throw new Error("Paint shader failed to compile in "+this.lastPass+': '+(gl.isContextLost()?'graphics context lost':gl.getShaderInfoLog(fs)));
    };
    this.camera = new T.PerspectiveCamera();
    this.camera.near = shot.camera.near;
    this.camera.far = shot.camera.far;
    this.camera.aspect = this.aspect;
    this.camera.fov =
      (2 * Math.atan(1 / shot.camera.projection[5]) * 180) / Math.PI;
    const conversion = new T.Matrix4().makeRotationX(-Math.PI / 2),
      world = conversion.multiply(
        new T.Matrix4().fromArray(shot.camera.matrixWorld),
      );
    world.decompose(
      this.camera.position,
      this.camera.quaternion,
      this.camera.scale,
    );
    this.camera.updateMatrixWorld();
    this.camera.projectionMatrix.fromArray(shot.camera.projection);
    this.camera.projectionMatrixInverse
      .copy(this.camera.projectionMatrix)
      .invert();
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.target.set(0, 0.9, 0);
    this.controls.enableDamping = false;
    this.controls.addEventListener("change", () => {
      if (this.sourceMode === "gltf") {
        this.liveSourceDirty = true;
        this.stateDirty = true;
        this.requestRender();
      }
    });
    this.controls.enabled = false;
    // OrbitControls' constructor looks at the origin. Restore the exported shot
    // rotation and derive a target on its optical axis, preserving framing.
    world.decompose(
      this.camera.position,
      this.camera.quaternion,
      this.camera.scale,
    );
    this.controls.target
      .copy(this.camera.position)
      .addScaledVector(
        new T.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion),
        this.camera.position.length(),
      );
    this.controls.update();
    this.camera.updateMatrixWorld();
    this.scene.background = new T.Color(0.88, 0.88, 0.88);
    this.scene.add(new T.HemisphereLight(0xffffff, 0xb6b8ba, 2.5));
    for (const [position, power] of [
      [[-3, 5, 4], 5],
      [[4, 3, 2], 3],
      [[1, 4, -3], 2],
    ] as [number[], number][]) {
      const l = new T.DirectionalLight(0xffffff, power);
      l.position.fromArray(position);
      this.scene.add(l);
    }
    this.colorTarget = new T.WebGLRenderTarget(1, 1, { type: T.HalfFloatType });
    this.labelTarget = new T.WebGLRenderTarget(1, 1, {
      type: T.UnsignedByteType,
      minFilter: T.NearestFilter,
      magFilter: T.NearestFilter,
    });
    this.normalTarget = new T.WebGLRenderTarget(1, 1, {
      type: T.HalfFloatType,
    });
    this.paintTarget = new T.WebGLRenderTarget(1, 1, { type: T.HalfFloatType,samples:Math.min(4,this.renderer.capabilities.maxSamples) });
    this.coverageTarget = new T.WebGLRenderTarget(1, 1, {
      type: T.HalfFloatType,
    });
    this.copyMaterial = material(fullscreenVertex, copyFragment, {
      uImage: uniform(null),
      uJitter:uniform(this.jitter),
      uCanvasMap:uniform(null),uSourceLabels:uniform(null),uOriginalCanvas:uniform(0),uCanvasScale:uniform(2.31),uCanvasBump:uniform(1),uCanvasDepth:uniform(.1483),uCanvasProjection:uniform(new T.Vector2(1,1)),uAspect:uniform(this.aspect),
    });
    const tone = T.ShaderChunk.tonemapping_pars_fragment;
    this.postMaterial = material(fullscreenVertex, postFragment(tone), {
      uImage: uniform(this.paintTarget.texture),
      uPixel: uniform(new T.Vector2()),
      uEmboss: uniform(shot.post.embossStrength),
      uAngle: uniform((shot.post.embossDirection * Math.PI) / 180),
      uAberration: uniform(shot.post.aberration),
      uNoise: uniform(shot.post.noise),
      uChromaNoise: uniform(shot.post.chromaNoise),
      toneMappingExposure: uniform(1),
      uApplyAgx: uniform(1),
    });
    this.quad = new T.Mesh(new T.PlaneGeometry(2, 2), this.copyMaterial);
    this.quad.frustumCulled = false;
    this.quadScene.add(this.quad);
    this.resize(1920);
    for (const l of shot.layers)
      this.settings.set(l.name, structuredClone(l.settings));
    canvas.addEventListener('webglcontextrestored',this.onContextRestored);
  }
  private onContextRestored=()=>{this.liveSourceDirty=true;this.pigmentDirty=true;this.stateDirty=true;this.changedLayers.clear();this.guideVersion++;this.requestRender();};
  async load(onProgress: (message: string) => void) {
    onProgress("Loading the original oil brush and Blender shot buffers…");
    await this.flow.loadNative();
    await this.surfaces.load(this.shot);
    Object.assign(this.postMaterial.uniforms,await loadBlenderDisplay());
    const textureLoader = new T.TextureLoader(),
      exr = new EXRLoader().setDataType(T.FloatType);
    const fullPrecision = this.shot.brush.endsWith(".exr");
    const [brush, color, labels, normals, gltf] = await Promise.all([
      fullPrecision
        ? new EXRLoader()
            .setDataType(T.HalfFloatType)
            .loadAsync("/shot/" + this.shot.brush)
        : textureLoader.loadAsync("/shot/" + this.shot.brush),
      exr.loadAsync("/shot/" + this.shot.sourceColor),
      textureLoader.loadAsync("/shot/" + this.shot.sourceLabels),
      exr.loadAsync("/shot/" + this.shot.sourceNormal),
      new GLTFLoader().loadAsync("/shot/" + this.shot.scene),
    ]);
    brush.colorSpace = fullPrecision
      ? T.LinearSRGBColorSpace
      : T.SRGBColorSpace;
    brush.generateMipmaps = true;
    brush.minFilter = T.LinearMipmapLinearFilter;
    brush.magFilter = T.LinearFilter;
    brush.anisotropy = Math.min(
      8,
      this.renderer.capabilities.getMaxAnisotropy(),
    );
    this.brush = brush;
    await Promise.all(this.shot.layers.filter(l=>l.sourceMask&&!l.sourceSurface).map(async l=>{const mask=await textureLoader.loadAsync("/shot/"+l.sourceMask);mask.colorSpace=T.NoColorSpace;mask.minFilter=T.NearestFilter;mask.magFilter=T.NearestFilter;mask.generateMipmaps=false;this.plateMasks.set(l.id,mask);}));
    labels.colorSpace = T.NoColorSpace;
    labels.minFilter = T.NearestFilter;
    labels.magFilter = T.NearestFilter;
    labels.generateMipmaps = false;
    color.colorSpace = T.LinearSRGBColorSpace;
    normals.colorSpace = T.NoColorSpace;
    const probe = document.createElement("canvas");
    probe.width = 512;
    probe.height = Math.round(512 / this.aspect);
    const context = probe.getContext("2d")!;
    context.imageSmoothingEnabled = false;
    context.drawImage(labels.image, 0, 0, probe.width, probe.height);
    const pixels = context.getImageData(0, 0, probe.width, probe.height).data;
    for (const layer of this.shot.layers) {
      let x0 = 1,
        y0 = 1,
        x1 = 0,
        y1 = 0;
      for (let y = 0; y < probe.height; y++)
        for (let x = 0; x < probe.width; x++)
          if (pixels[(y * probe.width + x) * 4] === layer.id) {
            x0 = Math.min(x0, x / probe.width);
            x1 = Math.max(x1, (x + 1) / probe.width);
            y0 = Math.min(y0, 1 - (y + 1) / probe.height);
            y1 = Math.max(y1, 1 - y / probe.height);
          }
      this.layerBounds.set(layer.id, [x0, y0, x1, y1]);
    }
    this.plateBounds = new Map(this.layerBounds);
    this.plateColor = color;
    this.plateLabels = labels;
    this.plateNormals = normals;
    this.sourceColor = color;
    this.labels = labels;
    this.normals = normals;
    this.setGltf(gltf);
    onProgress("Compiling GPU stroke generation…");
    for (const layer of this.shot.layers) {
      const item = new StrokeLayer(layer, this);
      this.layers.push(item);
      this.paintScene.add(item.mesh);
    }
    for (let pass = 1; pass <= 3; pass++)
      this.fills.push(
        this.shot.layers.map((layer) => new StrokeLayer(layer, this, pass)),
      );
    this.ready = true;
    this.stateDirty = true;
    this.render();
    this.tick();
    onProgress("Ready");
  }
  async loadOriginalCanvas(){
    if(this.canvasMap)return;
    const texture=await new EXRLoader().setDataType(T.HalfFloatType).loadAsync('/animation/original/stucco.exr');texture.wrapS=texture.wrapT=T.RepeatWrapping;texture.minFilter=T.LinearFilter;texture.magFilter=T.LinearFilter;texture.colorSpace=T.NoColorSpace;this.canvasMap=texture;
  }
  setGltf(gltf: GLTF) {
    this.clearSequence();
    if (this.gltf) {
      this.mixer?.stopAllAction();
      this.mixer?.uncacheRoot(this.gltf.scene);
      this.scene.remove(this.gltf.scene);
      const geometry = new Set<T.BufferGeometry>(),
        materials = new Set<T.Material>(),
        skeletons = new Set<T.Skeleton>();
      this.gltf.scene.traverse((o) => {
        if ((o as T.Mesh).isMesh) {
          const m = o as T.Mesh;
          geometry.add(m.geometry);
          for (const material of Array.isArray(m.material)
            ? m.material
            : [m.material])
            materials.add(material);
          if ((m as T.SkinnedMesh).isSkinnedMesh)
            skeletons.add((m as T.SkinnedMesh).skeleton);
        }
      });
      geometry.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      skeletons.forEach((s) => s.dispose());
    }
    this.time = 0;
    this.roleMap.clear();
    this.originalMaterials.clear();
    this.gltf = gltf;
    this.scene.add(gltf.scene);
    gltf.scene.traverse((o) => {
      if (!(o as T.Mesh).isMesh) return;
      const mesh = o as T.Mesh;
      const name = mesh.name.toLowerCase();
      let role = this.shot.layers.find((l) =>
        l.sourceObjects.some(
          (n) =>
            n.replaceAll(".", "_").toLowerCase() === name.replaceAll(".", "_"),
        ),
      )?.id;
      if (!role)
        role =
          typeof mesh.userData.custom_paint_layer === "number"
            ? mesh.userData.custom_paint_layer
            : name.includes("black")
              ? 3
              : name.includes("red") || name.includes("human")
                ? 2
                : name.includes("shadow")
                  ? 4
                  : 1;
      this.roleMap.set(mesh, role);
      this.originalMaterials.set(mesh, mesh.material);
      const base =
        role === 2
          ? this.shot.sourcePalette.MAT_Red
          : role === 3
            ? this.shot.sourcePalette.MAT_Black
            : role === 4
              ? [0.08, 0.1, 0.13, 1]
              : this.shot.sourcePalette.MAT_Ground;
      const m = new T.MeshStandardMaterial({
        color: new T.Color(
          base?.[0] ?? 0.8,
          base?.[1] ?? 0.8,
          base?.[2] ?? 0.8,
        ),
        roughness: 0.95,
        metalness: 0,
      });
      mesh.material = m;
      this.originalMaterials.set(mesh, m);
      mesh.frustumCulled = false;
    });
    this.mixer = new T.AnimationMixer(gltf.scene);
    if (gltf.animations[0]) this.mixer.clipAction(gltf.animations[0]).play();
    this.mixer.setTime(0);
    this.liveSourceDirty = true;
  }
  async importGlb(file: File) {
    const gltf = await new GLTFLoader().parseAsync(
      await file.arrayBuffer(),
      "",
    );
    this.setGltf(gltf);
    this.setSource("gltf");
    return gltf.animations.map((c) => c.name);
  }
  async motionTest() {
    this.setGltf(await new GLTFLoader().loadAsync("/shot/motion-test.glb"));
    this.setSource("gltf");
    return this.gltf!.animations.map((c) => c.name);
  }
  /** Borrowed source texture: the scrubbing controller owns its lifetime. */
  private sourcePreview:T.Texture|null=null;
  get sourcePreviewActive(){return this.sourcePreview!==null;}
  showSourcePreview(texture=this.sequenceLighting,resolution?:number[]){
    if(!texture)return;
    this.sourcePreview=texture;
    if(resolution){this.aspect=resolution[0]/resolution[1];this.resize(this.canvas.width);}
    this.requestRender();this.render();
  }
  clearSourcePreview(){this.sourcePreview=null;}
  /** Evaluated raw source geometry, including GN animation, never painted data. */
  setSequenceFrame(frame:SequenceFrame,data:Float32Array,lighting:T.Texture,fps:number,resolution=this.shot.resolution,occluder:Float32Array|null=null,pigmentLighting:T.Texture|null=null,seedTriangles:Uint32Array|null=null,topology:SourceTopology[]|null=null,transmissionLighting:T.Texture|null=null,prepared?:PreparedGeometry){
    this.handBleed=frame.handBleed;this.handBleedPreviewFrame=undefined;
    this.clearSourcePreview();
    this.cachedPaths.clear();
    this.nativeVisibility?.dispose();this.nativeVisibility=null;
    this.nativeTopology=topology;this.nativeContourCache.clear();this.nativeSourceHeight=resolution[1];
    this.nativeSeedSource=seedTriangles?{data,triangles:seedTriangles,parts:frame.parts}:null;this.nativeSeedRevision++;this.nativeSeedCache.clear();
    if(prepared&&this.nativeSeedSource){this.nativeSeedSource.selection=prepared.selection;this.nativeContourCache=new Map(prepared.contours);this.nativeSeedCache=new Map(prepared.seeds);this.geometryStats.preparedFrames++;}
    if(!this.sequenceRestore)this.sequenceRestore={camera:this.camera.matrixWorld.clone(),projection:this.camera.projectionMatrix.clone(),aspect:this.aspect,fps:this.shot.fps,time:this.time,roles:new Map(this.roleMap),materials:new Map(this.originalMaterials)};
    this.playing=false;this.mixer?.stopAllAction();if(this.gltf)this.gltf.scene.visible=false;
    for(const o of [...this.sequenceGroup.children]){const mesh=o as T.Mesh;mesh.geometry.dispose();(mesh.material as T.Material).dispose();this.sequenceGroup.remove(mesh);}
    this.scene.add(this.sequenceGroup);this.roleMap.clear();this.originalMaterials.clear();
    for(const part of frame.parts){
      const values=data.subarray(part.offset*6,(part.offset+part.vertices)*6),buffer=new T.InterleavedBuffer(values,6),geometry=new T.BufferGeometry();
      geometry.setAttribute('position',new T.InterleavedBufferAttribute(buffer,3,0));geometry.setAttribute('normal',new T.InterleavedBufferAttribute(buffer,3,3));
      const mat=new T.MeshBasicMaterial({color:0xffffff,side:T.DoubleSide}),mesh=new T.Mesh(geometry,mat);mesh.frustumCulled=false;
      // A shared Main layer can contain touching independent models. Retain
      // their visible boundary for contour guidance while keeping one paint ID.
      mesh.userData.paintPartition=part.role===2&&(part.material?.toLowerCase().includes('black')||isBlackMainCharacter(part.name))?1:0;
      this.sequenceGroup.add(mesh);this.roleMap.set(mesh,part.role);this.originalMaterials.set(mesh,mat);
    }
    // Sequence positions and camera use Blender's native Z-up world together.
    new T.Matrix4().fromArray(frame.camera.matrixWorld).decompose(this.camera.position,this.camera.quaternion,this.camera.scale);this.camera.updateMatrixWorld();
    this.camera.projectionMatrix.fromArray(frame.camera.projection);this.camera.projectionMatrixInverse.copy(this.camera.projectionMatrix).invert();
    // The original graph compresses source Z independently for Main and
    // Environment, before adding its per-stroke depth variation.
    const ranges=new Map<number,[number,number]>(),cameraInverse=this.camera.matrixWorldInverse.elements;
    for(const part of frame.parts){const key=part.role===2?2:1;let r=ranges.get(key)??[Infinity,-Infinity];for(let i=part.offset*6;i<(part.offset+part.vertices)*6;i+=6){const z=-(cameraInverse[2]*data[i]+cameraInverse[6]*data[i+1]+cameraInverse[10]*data[i+2]+cameraInverse[14]);if(z>0){r[0]=Math.min(r[0],z);r[1]=Math.max(r[1],z);}}ranges.set(key,r);}
    this.nativeDepthRanges.clear();for(const id of [1,2,3,4]){const key=id===2?2:1,r=frame.sourceDepthRanges?.[String(key)]??ranges.get(key);if(r&&Number.isFinite(r[0]))this.nativeDepthRanges.set(id,r);}
    this.sequenceLighting?.dispose();this.sequenceLighting=lighting;lighting.colorSpace=T.LinearSRGBColorSpace;
    this.sequencePigmentLighting?.dispose();this.sequencePigmentLighting=pigmentLighting;
    this.sequenceTransmissionLighting?.dispose();this.sequenceTransmissionLighting=transmissionLighting;
    this.pigmentField.set(frame,occluder);this.aspect=resolution[0]/resolution[1];this.camera.aspect=this.aspect;this.resize(this.canvas.width);
    this.shot.fps=fps;this.time=frame.frame/fps;this.controls.enabled=false;this.sourceMode='gltf';this.changedLayers.clear();this.liveSourceDirty=true;this.stateDirty=true;this.requestRender();
  }
  get sequenceActive(){return this.sequenceRestore!==null;}
  assignedSourceSeeds(role:number,density:number,threshold:number,seed:number){
    const source=this.nativeSeedSource;if(!source)return null;const group=role===2?2:1,key=[group,density,threshold,seed].join('/');let cloud=this.nativeSeedCache.get(key);
    if(!cloud){if(!source.selection){this.nativeVisibility??=new SourceVisibility(source.data,source.parts,this.camera,this.nativeTopology??[]);source.selection=sourceCornerSelection(source.data,source.parts,this.camera,this.nativeVisibility);}this.geometryStats.seedBuilds++;cloud=sourceMeshSeeds(source.data,source.triangles,source.parts,group,density*2**density*2*threshold,seed,this.camera.matrixWorld.elements,this.camera.matrixWorldInverse.elements,this.camera.projectionMatrix.elements,1000000,source.selection);this.nativeSeedCache.set(key,cloud);}
    return cloud.filter(p=>p.role===role);
  }
  clearSequence(){
    this.handBleed=undefined;this.handBleedPreviewFrame=undefined;
    const saved=this.sequenceRestore;if(!saved)return;this.sequenceRestore=null;
    this.nativeVisibility?.dispose();this.nativeVisibility=null;
    this.sequenceTransmissionLighting?.dispose();this.sequenceTransmissionLighting=null;
    this.nativeSeedSource=null;this.nativeSeedCache.clear();this.nativeSeedRevision++;this.nativeTopology=null;this.nativeContourCache.clear();
    this.sequenceLighting?.dispose();this.sequenceLighting=null;this.sequencePigmentLighting?.dispose();this.sequencePigmentLighting=null;this.pigmentColor=null;this.pigmentField.set({frame:0,geometry:'',lighting:'',parts:[],camera:{matrixWorld:[],projection:[]}},null);
    for(const o of [...this.sequenceGroup.children]){const m=o as T.Mesh;m.geometry.dispose();(m.material as T.Material).dispose();this.sequenceGroup.remove(m);}this.scene.remove(this.sequenceGroup);
    this.roleMap=saved.roles;this.originalMaterials=saved.materials;if(this.gltf)this.gltf.scene.visible=true;
    saved.camera.decompose(this.camera.position,this.camera.quaternion,this.camera.scale);this.camera.updateMatrixWorld();this.camera.projectionMatrix.copy(saved.projection);this.camera.projectionMatrixInverse.copy(saved.projection).invert();
    this.aspect=saved.aspect;this.camera.aspect=this.aspect;this.shot.fps=saved.fps;this.time=saved.time;this.resize(this.canvas.width);this.liveSourceDirty=true;this.stateDirty=true;this.changedLayers.clear();
  }
  setPigmentOccluders(enabled:boolean){this.pigmentField.enabled=enabled;this.pigmentDirty=true;this.requestRender();}
  selectClip(index: number) {
    this.mixer?.stopAllAction();
    const clip = this.gltf?.animations[index];
    if (clip) {
      this.mixer!.clipAction(clip).reset().play();
      this.mixer!.setTime(0);
    }
    this.time = 0;
    this.setSource("gltf");
  }
  setSource(mode: "plate" | "gltf") {
    this.clearSequence();
    this.sourceMode = mode;
    this.guideVersion++;
    if (mode === "plate") this.layerBounds = new Map(this.plateBounds);
    this.controls.enabled = mode === "gltf";
    this.liveSourceDirty = true;
    this.changedLayers.clear();
    this.stateDirty = true;
    this.requestRender();
  }
  setMode(mode: "paint" | "source") {
    this.renderMode = mode;
    this.stateDirty = true;
    this.requestRender();
  }
  updateLayer(name:string,settings:Settings){
    const previous=this.settings.get(name);if(JSON.stringify(previous)===JSON.stringify(settings))return;
    const drawOnly=appearanceOnly;
    const changed=Object.keys(settings).filter(k=>JSON.stringify(previous?.[k])!==JSON.stringify(settings[k]));
    this.settings.set(name,structuredClone(settings));
    if(previous&&changed.every(k=>drawOnly.has(k))){for(const layer of [...this.layers,...this.fills.flat()])if(layer.description.name===name)layer.updateAppearance(settings);}
    else{this.cachedPaths.delete(name);this.changedLayers.add(name);this.stateDirty=true;}
    this.requestRender();
  }
  hiddenLayers = new Set<string>();
  setLayerVisible(name: string, visible: boolean) {
    if(this.hiddenLayers.has(name)===!visible&&[...this.layers,...this.fills.flat()].filter(l=>l.description.name===name).every(l=>l.mesh.visible===visible))return;
    if (visible) this.hiddenLayers.delete(name);
    else this.hiddenLayers.add(name);
    for (const layer of [...this.layers, ...this.fills.flat()])
      if (layer.description.name === name) layer.mesh.visible = visible;
    this.changedLayers.add(name);
    this.stateDirty = true;
    this.requestRender();
  }
  updatePost(post: Partial<Shot["post"]>) {
    Object.assign(this.shot.post, post);
    const p = this.postMaterial.uniforms;
    p.uEmboss.value = this.shot.post.embossStrength;
    p.uAngle.value = (this.shot.post.embossDirection * Math.PI) / 180;
    p.uAberration.value = this.shot.post.aberration;
    p.uNoise.value = this.shot.post.noise;
    p.uChromaNoise.value = this.shot.post.chromaNoise;
    // Post processing consumes the accumulated linear paint image. It never
    // changes paths or film samples, even while a preview is still refining.
    this.previewRevision++;this.dirty=true;
  }
  resize(width: number) {
    const height = Math.round(width / this.aspect);
    if(this.canvas.width===width&&this.canvas.height===height)return;
    this.renderer.setSize(width, height, false);
    for (const t of [
      this.colorTarget,
      this.labelTarget,
      this.normalTarget,
      this.sourceDepthTarget,
      this.originalWinnerTarget,
      this.coverageTarget,
    ])
      t.setSize(width, height);
    this.paintTarget.setSize(width,height);
    (this.postMaterial.uniforms.uPixel.value as T.Vector2).set(
      1 / width,
      1 / height,
    );
    if(this.sourceMode!=="plate"||!this.ready)this.stateDirty = true;
    this.liveSourceDirty = true;
    this.requestRender();
  }
  pass(mat: T.RawShaderMaterial, target: T.WebGLRenderTarget | null) {
    this.lastPass=mat===this.copyMaterial?'source copy':mat===this.postMaterial?'display':mat.fragmentShader.includes('out vec4 state0')?'stroke state':mat.fragmentShader.includes('vec2 pathAt')?'stroke path':mat.fragmentShader.slice(-160,-100);
    this.quad.material = mat;
    this.renderer.setRenderTarget(target);
    this.renderer.render(this.quadScene, this.screenCamera);
  }
  private renderSource() {
    if (this.sourceMode === "plate") {
      this.sourceColor = this.plateColor;
      this.labels = this.plateLabels;
      this.normals = this.plateNormals;
      this.pigmentColor=this.sourceColor;
      return;
    }
    if (!this.liveSourceDirty) return;
    if(!this.sequenceLighting){this.renderer.setRenderTarget(this.colorTarget);this.renderer.render(this.scene, this.camera);}
    const background = this.scene.background;
    this.scene.background = new T.Color(0, 0, 0);
    for (const [mesh, role] of this.roleMap) {
      const partition=Number(mesh.userData.paintPartition??0),key=role+partition*256;let m = this.labelMaterials.get(key);
      if (!m) {
        m = new T.MeshBasicMaterial({
          color: new T.Color(role / 255, partition/255, 0),
          toneMapped: false,
        });
        this.labelMaterials.set(key, m);
      }
      mesh.material = m;
    }
    this.renderer.setRenderTarget(this.labelTarget);
    this.renderer.render(this.scene, this.camera);
    for (const [mesh] of this.roleMap) mesh.material = this.normalMaterial;
    this.renderer.setRenderTarget(this.normalTarget);
    this.renderer.render(this.scene, this.camera);
    if(this.sequenceActive){for(const mesh of this.roleMap.keys())mesh.material=this.sourceDepthMaterial;this.renderer.setRenderTarget(this.sourceDepthTarget);this.renderer.render(this.scene,this.camera);}
    for (const [mesh, m] of this.originalMaterials) mesh.material = m;
    this.scene.background = background;
    // Conservative projected mesh bounds include animation/deformation and orbit.
    const box = new T.Box3(),
      p = new T.Vector3();
    this.scene.updateMatrixWorld();
    for (const layer of this.shot.layers) {
      let x0 = 1,
        y0 = 1,
        x1 = 0,
        y1 = 0;
      for (const [mesh, role] of this.roleMap)
        if (role === layer.id) {
          if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
          box.copy(mesh.geometry.boundingBox!).applyMatrix4(mesh.matrixWorld);
          if ((mesh as T.SkinnedMesh).isSkinnedMesh) {
            for (const bone of (mesh as T.SkinnedMesh).skeleton.bones) {
              bone.getWorldPosition(p);
              box.expandByPoint(p);
            }
            box.expandByScalar(0.1);
          }
          for (let i = 0; i < 8; i++) {
            p.set(
              i & 1 ? box.max.x : box.min.x,
              i & 2 ? box.max.y : box.min.y,
              i & 4 ? box.max.z : box.min.z,
            ).project(this.camera);
            x0 = Math.min(x0, p.x * 0.5 + 0.5);
            x1 = Math.max(x1, p.x * 0.5 + 0.5);
            y0 = Math.min(y0, p.y * 0.5 + 0.5);
            y1 = Math.max(y1, p.y * 0.5 + 0.5);
          }
        }
      this.layerBounds.set(layer.id, [
        Math.max(0, x0),
        Math.max(0, y0),
        Math.min(1, x1),
        Math.min(1, y1),
      ]);
    }
    if(![...this.settings.values()].some(s=>flag(s,'Original Demo')))this.surfaces.updateLive(this.roleMap,this.camera,this.aspect);
    this.sourceColor = this.sequenceLighting??this.colorTarget.texture;
    this.pigmentDirty=true;
    this.labels = this.labelTarget.texture;
    this.normals = this.normalTarget.texture;
    this.liveSourceDirty = false;
    this.guideVersion++;
  }
  render(drawOutput=true) {
    if (!this.ready||this.renderer.getContext().isContextLost()) return;
    if(this.sourcePreview&&!this.exporting){
      const start=performance.now();
      this.copyMaterial.uniforms.uImage.value=this.sourcePreview;this.copyMaterial.uniforms.uOriginalCanvas.value=0;
      this.pass(this.copyMaterial,this.paintTarget);
      this.postMaterial.uniforms.uImage.value=this.paintTarget.texture;this.pass(this.postMaterial,null);
      this.lastMs=performance.now()-start;this.dirty=false;
      for(const fn of this.frameListeners)fn();
      return;
    }
    if(drawOutput&&!this.exporting&&this.renderMode==='paint'&&[...this.settings.values()].some(s=>flag(s,'Original Demo'))){this.renderPreviewSample();return;}
    const start = performance.now();
    this.renderSource();
    this.syncHandBleed();
    if(this.pigmentDirty){this.pigmentColor=this.sequencePigmentLighting||this.sequenceTransmissionLighting?(this.pigmentField.enabled&&this.sequencePigmentLighting?this.sequencePigmentLighting:this.sequenceTransmissionLighting??this.sourceColor):this.pigmentField.render(this.renderer,this.camera,this.sourceColor!,this.roleMap.keys(),(source,target)=>{this.copyMaterial.uniforms.uImage.value=source;this.pass(this.copyMaterial,target);});for(const layer of [...this.layers,...this.fills.flat()])layer.uniforms.uColor.value=this.pigmentColor;this.pigmentDirty=false;}
    if (this.stateDirty && this.renderMode === "paint") {
      const t = performance.now();
      const cachedGuides=this.layers.every(layer=>this.hiddenLayers.has(layer.description.name)||(!flag(this.settings.get(layer.description.name)??{},'Fill Coverage')&&this.cachedPaths.has(layer.description.name)&&this.pathCacheMatches(this.cachedPaths.get(layer.description.name)!)));
      if(!cachedGuides){
      if([...this.settings.values()].some(s=>flag(s,'Original Demo'))){for(const layer of [1,2]){const topology=this.nativeTopology?.find(t=>t.layer===layer),flow=this.originalFlows[layer-1];if(topology&&this.nativeSeedSource){let samples=this.nativeContourCache.get(layer);if(!samples){this.nativeVisibility??=new SourceVisibility(this.nativeSeedSource.data,this.nativeSeedSource.parts,this.camera,this.nativeTopology??[]);samples=meshContourSamples(topology,this.nativeSeedSource.data,this.camera,this.aspect,this.nativeSourceHeight,1,this.nativeVisibility);this.nativeContourCache.set(layer,samples);}flow.updateSamples(samples,this.aspect,2770,this.nativeSeedRevision,(m,t)=>this.pass(m,t));}else flow.update(this.labels!,this.normals!,this.aspect,1024,this.guideVersion,(m,t)=>this.pass(m,t),1);}}
      this.flow.update(
        this.labels!,
        this.normals!,
        this.aspect,
        Math.max(
          ...[...this.settings.values()].map((s) =>
            num(s, "Contour Resolution", 160),
          ),
        ),
        this.guideVersion,
        (m, t) => this.pass(m, t),
      );
      }
      // Coverage is measured within each layer. Background alpha must never
      // convince a character's gap detector that its hand/leg is already painted.
      for (let i = 0; i < this.layers.length; i++) {
        const layer = this.layers[i];
        if (this.hiddenLayers.has(layer.description.name)) continue;
        if (
          this.changedLayers.size &&
          !this.changedLayers.has(layer.description.name)
        )
          continue;
        layer.update(this.settings.get(layer.description.name)!);
        this.paintScene.add(layer.mesh);
        const references:StrokeLayer[]=[layer];
        for(let passIndex=0;passIndex<this.fills.length;passIndex++){
          const fill=this.fills[passIndex][i],settings=this.settings.get(layer.description.name)!;
          if(!flag(settings,"Fill Coverage")||num(settings,"Max Stroke Opacity",1)<=0||num(settings,this.renderQuality?"Render Density":"Viewport Density")<=0){fill.clear();continue;}
          this.coverageTexture=this.coverage.measure(this.renderer,references,this.aspect,num(settings,"Coverage Detail",512),passIndex,(m,t)=>this.pass(m,t));
          fill.update(settings);references.push(fill);
        }
      }
      this.renderer.setClearColor(0, 1);
      this.generationMs = performance.now() - t;
      this.stateDirty = false;
      this.changedLayers.clear();
    }
    this.copyMaterial.uniforms.uImage.value = this.sourceColor;
    const canvasSettings=[...this.settings.values()].find(s=>flag(s,'Original Demo'));
    this.copyMaterial.uniforms.uOriginalCanvas.value=canvasSettings&&this.canvasMap&&this.renderMode!=="source"?1:0;this.copyMaterial.uniforms.uCanvasMap.value=this.canvasMap;this.copyMaterial.uniforms.uSourceLabels.value=this.labels;this.copyMaterial.uniforms.uAspect.value=this.aspect;this.copyMaterial.uniforms.uCanvasScale.value=num(canvasSettings??{},'Canvas Scale',2.31);
    this.copyMaterial.uniforms.uCanvasBump.value=num(canvasSettings??{},'Bump Strength',1)*5*num(canvasSettings??{},'Canvas Strength',.2);
    (this.copyMaterial.uniforms.uCanvasProjection.value as T.Vector2).set(this.camera.projectionMatrix.elements[0],this.camera.projectionMatrix.elements[5]);
    const canvasRange=this.nativeDepthRanges.get(1);if(canvasRange){const [near,far]=canvasRange;this.copyMaterial.uniforms.uCanvasDepth.value=.101+.1*(.101+(1000-near)/Math.max(.0001,far-near)*(.01*far/near));}
    this.pass(this.copyMaterial, this.paintTarget);
    this.copyMaterial.uniforms.uOriginalCanvas.value=0;
    if (this.renderMode !== "source") {
      this.renderer.setRenderTarget(this.paintTarget);
      this.renderer.autoClear = false;
      this.renderer.clearDepth();
      const original=this.layers.some(l=>flag(this.settings.get(l.description.name)??{},'Original Demo'));
      const pigmentMaterials=original?this.layers.map(l=>l.mesh.material):[];
      if(original){
        this.renderer.setRenderTarget(this.originalWinnerTarget);this.renderer.clear(true,true,true);
        try{for(const layer of this.layers)layer.mesh.material=layer.depthMaterial;this.renderOriginalBatches();}
        finally{this.layers.forEach((layer,i)=>{layer.mesh.material=pigmentMaterials[i];});this.renderer.setRenderTarget(this.paintTarget);}
      }
      if(original){const u=this.originalResolveMaterial.uniforms;u.uColor.value=this.pigmentColor??this.sourceColor;u.uBrush.value=this.brush;(u.uProjection.value as T.Vector2).set(this.camera.projectionMatrix.elements[0],this.camera.projectionMatrix.elements[5]);(u.uResolution.value as T.Vector2).set(this.canvas.width,this.canvas.height);
        u.uNativeCanvasMap={value:this.canvasMap};for(const layer of this.layers){const settings=this.settings.get(layer.description.name)!;const i=layer.description.id-1;(u.uNativeVariation.value as T.Vector4[])[i].set(num(settings,'Hue Vairation'),num(settings,'Saturation Variation'),num(settings,'Value Variation'),num(settings,'Bump Strength')*5);(u.uNativeAppearance.value as T.Vector4[])[i].set(num(settings,'Brush Contrast',.5),num(settings,'Oil Edge Firmness',0),num(settings,'Canvas Strength'),num(settings,'Canvas Scale',2.31));}
        this.originalResolveMaterial.depthTest=false;this.originalResolveMaterial.depthWrite=false;this.quad.material=this.originalResolveMaterial;this.renderer.render(this.quadScene,this.screenCamera);
      }else this.renderer.render(this.paintScene, this.screenCamera);
      this.renderer.autoClear = true;
      if (this.renderMode === "paint")
        for (const pass of this.fills) {
          this.fillScene.clear();
          for (const layer of pass) this.fillScene.add(layer.mesh);
          this.renderer.setRenderTarget(this.paintTarget);
          this.renderer.autoClear = false;
          this.renderer.render(this.fillScene, this.screenCamera);
          this.renderer.autoClear = true;
        }
    }
    if(drawOutput)this.pass(this.postMaterial, null);
    this.lastMs = performance.now() - start;
    this.dirty = false;
    if(drawOutput)for (const fn of this.frameListeners) fn();
  }
  requestRender() {
    this.previewRevision++;
    this.previewSampleCount=0;
    this.dirty = true;
  }
  private renderPreviewSample(){
    // Match exportFrame exactly: stochastic film samples replace MSAA.
    if(this.paintTarget.samples){this.paintTarget.dispose();this.paintTarget.samples=0;}
    if(!this.previewFilm.length||this.previewFilm[0].width!==this.canvas.width||this.previewFilm[0].height!==this.canvas.height){this.previewFilm.forEach(t=>t.dispose());this.previewFilm=accumulationTargets(this.canvas.width,this.canvas.height);this.previewSampleCount=0;}
    const index=this.previewSampleCount;
    if(index<this.previewSampleLimit){this.previewStats.sampleDraws++;const sample=this.previewOffsets[index];this.jitter.set(sample.x*2/this.canvas.width,sample.y*2/this.canvas.height);for(const layer of [...this.layers,...this.fills.flat()])layer.mesh.material.uniforms.uAlphaSample.value=index;this.previewSampleCount++;this.render(false);
      const blend=this.previewBlend;blend.uniforms.uFilmOffset.value.copy(sample);blend.uniforms.uCurrent.value=this.paintTarget.texture;blend.uniforms.uPrevious.value=this.previewFilm[1-index%2].texture;blend.uniforms.uWeight.value=1/(index+1);this.pass(blend,this.previewFilm[index%2]);
      this.jitter.set(0,0);for(const layer of [...this.layers,...this.fills.flat()])layer.mesh.material.uniforms.uAlphaSample.value=0;
    }
    this.postMaterial.uniforms.uImage.value=this.previewFilm[(this.previewSampleCount-1)%2].texture;this.pass(this.postMaterial,null);this.postMaterial.uniforms.uImage.value=this.paintTarget.texture;
    this.previewStats.displayDraws++;this.dirty=false;
    for(const fn of this.frameListeners)fn();
  }
  private renderOriginalBatches(){
    const visible=this.layers.map(l=>l.mesh.visible),attributes=this.layers.map(l=>l.mesh.geometry.getAttribute('aIndex')),counts=this.layers.map(l=>l.mesh.geometry.instanceCount);
    const order=this.layers.map((_,i)=>i).sort((a,b)=>this.layers[a].mesh.renderOrder-this.layers[b].mesh.renderOrder||a-b);
    for(const layer of this.layers)layer.mesh.visible=false;
    try{for(const i of order){if(!visible[i])continue;const layer=this.layers[i];layer.mesh.visible=true;
      for(const batch of layer.nativeBatches){layer.mesh.geometry.setAttribute('aIndex',batch.attribute);layer.mesh.geometry.instanceCount=batch.count;this.renderer.render(this.paintScene,this.screenCamera);this.renderer.getContext().flush();}
      layer.mesh.visible=false;
    }}finally{this.layers.forEach((layer,i)=>{layer.mesh.visible=visible[i];layer.mesh.geometry.setAttribute('aIndex',attributes[i]);layer.mesh.geometry.instanceCount=counts[i];});}
  }
  onFrame(fn: () => void) {
    this.frameListeners.add(fn);
    return () => this.frameListeners.delete(fn);
  }
  private tick = () => {
    this.frameHandle = requestAnimationFrame(this.tick);
    if(this.exporting||this.suspendPreview)return;
    const now = performance.now(),
      delta = Math.min(0.1, (now - this.lastFrame) / 1000);
    this.lastFrame = now;
    if (this.playing) {
      this.time += delta;
      this.mixer?.update(delta);
      if (this.sourceMode === "gltf") {
        this.liveSourceDirty = true;
        this.stateDirty = true;
        this.dirty = true;
      }
    }
    if (this.dirty) this.render();
    else if(this.renderMode==='paint'&&this.previewSampleCount>0&&this.previewSampleCount<this.previewSampleLimit)this.render();
  };
  setVisibilityDiagnostic(mode=4){
    this.originalResolveMaterial.uniforms.uDebug.value=mode;
    for(const layer of [...this.layers,...this.fills.flat()])layer.mesh.material.uniforms.uDebug.value=mode;
    this.updatePost({embossStrength:0,aberration:0,noise:0,chromaNoise:0});this.requestRender();
  }
  exportDiagnostics(compact=false){
    this.render();const result:Record<string,unknown[]>={};
    const image=this.sourceColor?.image as {width?:number;height?:number;data?:Uint16Array|Float32Array}|undefined;
    const pixel=image?.data&&image.width&&image.height?Array.from(image.data.slice((Math.floor(image.height/2)*image.width+Math.floor(image.width/2))*4,(Math.floor(image.height/2)*image.width+Math.floor(image.width/2))*4+4)).map(v=>image.data instanceof Uint16Array?T.DataUtils.fromHalfFloat(v):v):[];
    result._render=[{contextLost:this.renderer.getContext().isContextLost(),mode:this.renderMode,sourceMode:this.sourceMode,pigmentEnabled:this.pigmentField.enabled,originalPigmentLighting:!!this.sequencePigmentLighting,sourceDepthRanges:Object.fromEntries(this.nativeDepthRanges),aspect:this.aspect,canvas:[this.canvas.width,this.canvas.height],projection:this.camera.projectionMatrix.toArray(),sourceImage:[image?.width,image?.height],sourceCenter:pixel,layers:this.layers.map(l=>({name:l.description.name,visible:l.mesh.visible,candidates:l.count,instances:l.mesh.geometry.instanceCount,aspect:l.uniforms.uAspect.value}))}];
    result._strokeSummary=[];const fingerprint=(arrays:Float32Array[])=>{let hash=2166136261;for(const values of arrays){const bits=new Uint32Array(values.buffer,values.byteOffset,values.length);for(const bit of bits)hash=Math.imul(hash^bit,16777619);}return (hash>>>0).toString(16).padStart(8,'0');};
    for(const layer of [...this.layers,...this.fills.flat()]){
      const buffers=[0,1,2,3].map(i=>{if(layer.cachedPathData)return layer.cachedPathData.arrays['state'+i] as Float32Array;const data=new Float32Array(layer.size*layer.size*4);this.renderer.readRenderTargetPixels(layer.state,0,0,layer.size,layer.size,data,undefined,i);return data;});
      const points=Number(layer.mesh.material.uniforms.uPathPoints.value),paths=layer.cachedPathData?.arrays.path as Float32Array??new Float32Array(layer.size*layer.size*points*4);
      if(!layer.cachedPathData)this.renderer.readRenderTargetPixels(layer.paths[1],0,0,layer.size,layer.size*points,paths);
      if(compact){let count=0;const widths:number[]=[],lengths:number[]=[];for(let i=0;i<layer.count;i++)if(buffers[2][i*4+3]>.5){count++;widths.push(buffers[0][i*4+3]);lengths.push(buffers[0][i*4+2]);}const q=(values:number[])=>{values.sort((a,b)=>a-b);return [.1,.5,.9].map(p=>values[Math.floor((values.length-1)*p)]??0);};result._strokeSummary.push({layer:layer.description.name,pass:layer.coveragePass,count,stateHash:fingerprint(buffers),pathHash:fingerprint([paths]),widths:q(widths),lengths:q(lengths)});continue;}
      const name=layer.description.name;result[name]??=[];
      for(let i=0;i<layer.count;i++)if(buffers[2][i*4+3]>.5)result[name].push({id:layer.coveragePass>0?buffers[3][i*4+2]:layer.seedIds[i],pass:layer.coveragePass,path:Array.from({length:points},(_,j)=>Array.from(paths.slice(i*4+j*layer.size*layer.size*4,i*4+j*layer.size*layer.size*4+4))),shape:Array.from(buffers[0].slice(i*4,i*4+4)),style:Array.from(buffers[1].slice(i*4,i*4+4)),source:Array.from(buffers[3].slice(i*4,i*4+4))});
    }
    result._coverage=[];
    if(!compact)for(const layer of this.layers){const settings=this.settings.get(layer.description.name)!;if(flag(settings,'Original Demo'))continue;this.coverage.measure(this.renderer,[layer],this.aspect,num(settings,"Coverage Detail",512),0,(m,t)=>this.pass(m,t));const target=this.coverage.lastTarget!,data=new Uint16Array(target.width*target.height*4);this.renderer.readRenderTargetPixels(target,0,0,target.width,target.height,data);this.gaps.update(this.labels!,target.texture,this.aspect,num(settings,"Coverage Detail",512),layer.description.id,0,num(settings,"Max Stroke Opacity",1),(m,t)=>this.pass(m,t));const raw=new Float32Array(this.gaps.raw.width*this.gaps.raw.height*4);this.renderer.readRenderTargetPixels(this.gaps.raw,0,0,this.gaps.raw.width,this.gaps.raw.height,raw);const fill=this.fills[0].find(f=>f.description.id===layer.description.id)!;result._coverage.push({layer:layer.description.name,cell:fill.uniforms.uCellSize.value,bounds:this.layerBounds.get(layer.description.id),candidateCount:fill.count,rawGaps:Array.from({length:target.width*target.height},(_,i)=>raw[i*4+2]),size:[target.width,target.height],alpha:Array.from({length:target.width*target.height},(_,i)=>T.DataUtils.fromHalfFloat(data[i*4+3]))});}
    this.renderer.setClearColor(0,1);this.requestRender();return result;
  }
  async exportPng(width = 4096,sampleCount=STUDIO_RENDER_SAMPLES,restorePreview=true,onSample?:(done:number,total:number)=>void,signal?:AbortSignal){return this.exportFrame(width,sampleCount,restorePreview,onSample,'png',signal);}
  async exportRgba(width:number,sampleCount=STUDIO_RENDER_SAMPLES,restorePreview=false,onSample?:(done:number,total:number)=>void){return this.exportFrame(width,sampleCount,restorePreview,onSample,'rgba');}
  private async exportFrame(width:number,sampleCount:number,restorePreview:boolean,onSample:((done:number,total:number)=>void)|undefined,format:'png'|'rgba',signal?:AbortSignal) {
    if(this.exporting)throw new Error('A frame export is already running.');this.exporting=true;
    const oldMode=this.renderMode;this.renderMode='paint';if(oldMode!=='paint')this.stateDirty=true;
    const old = this.canvas.width,oldSamples=this.paintTarget.samples,
      quality = this.renderQuality;
    let accumulation:T.WebGLRenderTarget[]=[];const blend=accumulationMaterial();
    try {
      if(!quality){this.stateDirty=true;this.changedLayers.clear();}this.renderQuality = true;
      this.paintTarget.dispose();this.paintTarget.samples=0;
      this.resize(width);
      accumulation=accumulationTargets(width,this.canvas.height);
      const samples=subpixelSamples(sampleCount);
      for(let i=0;i<samples.length;i++){
        signal?.throwIfAborted();
        await yieldTask();this.jitter.set(samples[i].x*2/width,samples[i].y*2/this.canvas.height);blend.uniforms.uFilmOffset.value.copy(samples[i]);
        for(const layer of [...this.layers,...this.fills.flat()])layer.mesh.material.uniforms.uAlphaSample.value=i;this.render(false);blend.uniforms.uCurrent.value=this.paintTarget.texture;blend.uniforms.uPrevious.value=accumulation[1-i%2].texture;blend.uniforms.uWeight.value=1/(i+1);this.pass(blend,accumulation[i%2]);await waitForGpu(this.renderer.getContext() as WebGL2RenderingContext);onSample?.(i+1,samples.length);
      }
      signal?.throwIfAborted();
      this.postMaterial.uniforms.uImage.value=accumulation[(samples.length-1)%2].texture;this.pass(this.postMaterial,null);
      if(this.renderer.getContext().isContextLost())throw new Error("The graphics context was lost during export. Reload and retry at a smaller preview size.");
      if(format==='rgba'){const gl=this.renderer.getContext() as WebGL2RenderingContext;await waitForGpu(gl);const bytes=new Uint8Array(new ArrayBuffer(width*this.canvas.height*4));gl.readPixels(0,0,width,this.canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,bytes);return new Blob([bytes],{type:'application/octet-stream'});}
      return await new Promise<Blob>((resolve, reject) =>
        this.canvas.toBlob(
          (b) => (b ? resolve(b) : reject(new Error("PNG export failed"))),
          "image/png",
        ),
      );
    } finally {
      for(const layer of [...this.layers,...this.fills.flat()])layer.mesh.material.uniforms.uAlphaSample.value=0;this.jitter.set(0,0);this.postMaterial.uniforms.uImage.value=this.paintTarget.texture;
      accumulation.forEach(t=>t.dispose());blend.dispose();
      this.renderMode=oldMode;
      this.exporting=false;
      if(restorePreview){if(!quality){this.stateDirty=true;this.changedLayers.clear();}this.renderQuality=quality;this.paintTarget.dispose();this.paintTarget.samples=oldSamples;this.resize(old);this.requestRender();this.render();}
    }
  }
  dispose() {
    this.canvas.removeEventListener('webglcontextrestored',this.onContextRestored);
    this.previewFilm.forEach(t=>t.dispose());this.previewBlend.dispose();
    this.clearSequence();this.pigmentField.dispose();
    cancelAnimationFrame(this.frameHandle);
    this.layers.forEach((l) => l.dispose());
    this.fills.flat().forEach((l) => l.dispose());
    this.flow.dispose();this.originalFlows.forEach(f=>f.dispose());this.surfaces.dispose();this.coverage.dispose();this.gaps.dispose();
    [...this.plateMasks.values()].forEach(t=>t.dispose());[...this.ownTargets.values()].forEach(t=>t.dispose());this.maskMaterial.dispose();
    [this.brush,this.plateColor,this.plateLabels,this.plateNormals,this.canvasMap].forEach(t=>t?.dispose());
    [this.colorTarget,this.labelTarget,this.normalTarget,this.sourceDepthTarget,this.originalWinnerTarget,this.paintTarget,this.coverageTarget].forEach(t=>t.dispose());this.originalResolveMaterial.dispose();this.sourceDepthMaterial.dispose();this.copyMaterial.dispose();this.postMaterial.dispose();
    this.renderer.dispose();
    this.controls.dispose();
  }
}
