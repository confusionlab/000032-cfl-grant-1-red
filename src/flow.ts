import * as T from "three";
import { common, fullscreenVertex } from "./shaders.ts";
import type { ContourSample } from "./nativeContours";
import { contourSegmentTree } from './contourSegments.ts';
const header =
  common +
  `in vec2 vUv;uniform sampler2D uInput,uLabels,uNormals,uActors;uniform vec2 uPixel;uniform float uAspect,uJump,uActorOnly,uRoleFilter;out vec4 color;
vec2 screen(vec2 uv){vec2 size=1./uPixel;return (uv*size-.5)/(size-1.)*1.2-.1;}
vec2 metric(vec2 uv){return screen(uv)*vec2(uAspect,1);}
float role(vec2 uv){vec2 labels=floor(textureLod(uLabels,clamp(screen(uv),0.,1.),0.).rg*255.+.5);float r=labels.r;if(uRoleFilter>0.){if(r<2.)return 0.;if(r==2.)return 2.+labels.g*8.;}return r;}
vec3 normal(vec2 uv){return textureLod(uNormals,clamp(screen(uv),0.,1.),0.).xyz*2.-1.;}
float distanceAt(vec2 uv){vec4 near=textureLod(uInput,clamp(uv,uPixel*.5,1.-uPixel*.5),0.);return near.z>.5?length(metric(uv)-near.xy):10.;}
float actorAt(vec2 uv){vec4 near=textureLod(uActors,clamp(uv,uPixel*.5,1.-uPixel*.5),0.);float d=near.z>.5?length(metric(uv)-near.xy):10.;return role(uv)>1.?-d:d;}
`;
const seed =
  header +
  `
void main(){float own=role(vUv);vec3 n=normal(vUv);bool edge=false;
for(int i=0;i<4;i++){vec2 d=i==0?vec2(1,0):i==1?vec2(-1,0):i==2?vec2(0,1):vec2(0,-1);vec2 uv=clamp(vUv+d*uPixel,uPixel*.5,1.-uPixel*.5);float other=role(uv);
 if(uActorOnly>.5)edge=edge||((own>1.)!=(other>1.));
 else edge=edge||own!=other||(uRoleFilter==0.&&i<2&&own>0.&&own==other&&dot(n,normal(uv))<.55);
}float angle=1.;if(uRoleFilter>0.){edge=edge&&own>1.;if(edge){vec2 gradient=vec2(0);float xx=0.,yy=0.,xy=0.;for(int y=-2;y<=2;y++)for(int x=-2;x<=2;x++){vec2 delta=vec2(x,y);float same=role(clamp(vUv+delta*uPixel,uPixel*.5,1.-uPixel*.5))==own?1.:0.;if(abs(x)<=1&&abs(y)<=1)gradient+=delta*same;xx+=float(x*x)*same;yy+=float(y*y)*same;xy+=float(x*y)*same;}angle=length(gradient)>.01?atan(gradient.x,-gradient.y):.5*atan(2.*xy,xx-yy);}}
color=edge?vec4(metric(vUv),1,angle):vec4(-10,-10,0,0);}`;
const jump =
  header +
  `
void main(){vec2 point=metric(vUv);vec4 best=textureLod(uInput,vUv,0.);float distance=best.z>.5?dot(point-best.xy,point-best.xy):1e8;
for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec2 uv=vUv+vec2(x,y)*uPixel*uJump;if(any(lessThan(uv,vec2(0)))||any(greaterThan(uv,vec2(1))))continue;vec4 other=textureLod(uInput,uv,0.);float d=dot(point-other.xy,point-other.xy);if(other.z>.5&&d<distance){distance=d;best=other;}}color=best;}`;
const field =
  header +
  `
void main(){vec2 scale=vec2(1.2*uAspect,1.2)/(1./uPixel-1.);
if(uRoleFilter>0.){vec4 nearest=textureLod(uInput,vUv,0.);float a=nearest.w;color=vec4(cos(a),sin(a),distanceAt(vUv),1);return;}
float dx=(distanceAt(vUv+vec2(uPixel.x,0))-distanceAt(vUv-vec2(uPixel.x,0)))/(scale.x*2.);
float dy=(distanceAt(vUv+vec2(0,uPixel.y))-distanceAt(vUv-vec2(0,uPixel.y)))/(scale.y*2.);
vec2 t=vec2(-dy,dx);if(length(t)>1e-8)t=normalize(t);else t=vec2(0);
color=vec4(t.x*t.x-t.y*t.y,2.*t.x*t.y,distanceAt(vUv),1);}`;
const smooth =
  header +
  `
void main(){vec2 doubled=vec2(0);for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++)doubled+=textureLod(uInput,clamp(vUv+vec2(x,y)*uPixel,uPixel*.5,1.-uPixel*.5),0.).xy;vec4 original=textureLod(uInput,vUv,0.);color=vec4(doubled/9.,original.zw);}`;
const finalize =
  header +
  `
void main(){vec4 f=textureLod(uInput,vUv,0.);float a=.5*atan(f.y,f.x);vec3 n=normal(vUv);vec2 t=uRoleFilter>0.?(length(f.xy)>1e-8?normalize(f.xy):vec2(0)):vec2(cos(a),sin(a));color=vec4(t,f.z,min(1.,length(n.xy)*2.));}`;
const actorField =
  header +
  `
void main(){vec2 scale=vec2(1.2*uAspect,1.2)/(1./uPixel-1.);
float dx=(actorAt(vUv+vec2(uPixel.x,0))-actorAt(vUv-vec2(uPixel.x,0)))/(scale.x*2.);
float dy=(actorAt(vUv+vec2(0,uPixel.y))-actorAt(vUv-vec2(0,uPixel.y)))/(scale.y*2.);
vec2 outward=vec2(dx,dy);if(length(outward)>1e-8)outward=normalize(outward);color=vec4(outward,actorAt(vUv),0);}`;
const surfaceField =
  header +
  `
void main(){vec3 n=normal(vUv);vec2 s=vec2(-n.y,n.x);float certainty=min(1.,length(n.xy)*2.);if(length(s)>1e-8)s=normalize(s);color=vec4(s,certainty,0);}`;
const makeTarget = (nearest = false) =>
  new T.WebGLRenderTarget(1, 1, {
    type: T.FloatType,
    depthBuffer: false,
    minFilter: nearest ? T.NearestFilter : T.LinearFilter,
    magFilter: nearest ? T.NearestFilter : T.LinearFilter,
  });
/** Native overscan and sample spacing, shared signed actor distance, twice
 * smoothed unoriented contours, then bilinear interpolation of tangent vectors. */
export class FlowGuide {
  readonly segmentUniforms = {
    uContourBounds: { value: null as T.DataTexture | null },
    uContourNodes: { value: null as T.DataTexture | null },
    uContourEdges: { value: null as T.DataTexture | null },
    uContourTangents: { value: null as T.DataTexture | null },
    uContourCount: { value: 0 },
  };
  private meshNearest: T.Texture | null = null;
  private emptyNearest = (() => { const texture = new T.DataTexture(new Float32Array(4), 1, 1, T.RGBAFormat, T.FloatType); texture.needsUpdate = true; return texture; })();
  nearest = [makeTarget(true), makeTarget(true)];
  actors = [makeTarget(true), makeTarget(true)];
  fields = [makeTarget(), makeTarget()];
  target = makeTarget();
  boundary = makeTarget();
  surface = makeTarget();
  size = new T.Vector2(1, 1);
  private key = "";
  private uniforms = {
    uInput: { value: null as T.Texture | null },
    uActors: { value: null as T.Texture | null },
    uLabels: { value: null as T.Texture | null },
    uNormals: { value: null as T.Texture | null },
    uPixel: { value: new T.Vector2() },
    uAspect: { value: 1 },
    uJump: { value: 1 },
    uActorOnly: { value: 0 },
    uRoleFilter: { value: 0 },
  };
  private materials = [
    seed,
    jump,
    field,
    smooth,
    finalize,
    actorField,
    surfaceField,
  ].map(
    (fragmentShader) =>
      new T.RawShaderMaterial({
        glslVersion: T.GLSL3,
        vertexShader: fullscreenVertex,
        fragmentShader,
        uniforms: this.uniforms,
      }),
  );
  native: {
    contour: T.DataTexture;
    actor: T.DataTexture;
    surface: T.DataTexture;
    size: T.Vector2;
  } | null = null;
  async loadNative() {
    const r = await fetch("/shot/guide.json");
    if (!r.ok) return;
    const meta = await r.json();
    const textures = await Promise.all(
      ["contour", "actor", "surface"].map(async (name) => {
        const data = await fetch("/shot/" + meta[name]).then((r) =>
          r.arrayBuffer(),
        );
        const tex = new T.DataTexture(
          new Float32Array(data),
          meta.width,
          meta.height,
          T.RGBAFormat,
          T.FloatType,
        );
        tex.minFilter = T.LinearFilter;
        tex.magFilter = T.LinearFilter;
        tex.needsUpdate = true;
        return tex;
      }),
    );
    this.native = {
      contour: textures[0],
      actor: textures[1],
      surface: textures[2],
      size: new T.Vector2(meta.width, meta.height),
    };
  }
  textures(useNative: boolean, resolution: number) {
    if (
      useNative &&
      this.native &&
      Math.round(resolution) === this.native.size.x
    )
      return this.native;
    return {
      contour: this.target.texture,
      actor: this.boundary.texture,
      surface: this.meshNearest ?? this.surface.texture,
      size: this.size,
    };
  }
  updateSamples(
    samples: ContourSample[],
    aspect: number,
    resolution: number,
    revision: number,
    pass: (m: T.RawShaderMaterial, t: T.WebGLRenderTarget) => void,
  ) {
    const width = Math.min(3072, Math.max(64, Math.round(resolution))),
      height = Math.max(32, Math.round(width / aspect)),
      key = `mesh/${width}/${height}/${revision}`;
    if (key === this.key) return;
    this.key = key;
    const tree = contourSegmentTree(samples);
    for (const [key, data] of [
      ['uContourBounds', tree.bounds], ['uContourNodes', tree.nodes],
      ['uContourEdges', tree.edges], ['uContourTangents', tree.tangents],
    ] as const) {
      const width = Math.min(1024, Math.max(1, data.length / 4)), height = Math.max(1, Math.ceil(data.length / 4 / width));
      const padded = new Float32Array(width * height * 4); padded.set(data);
      const texture = new T.DataTexture(padded, width, height, T.RGBAFormat, T.FloatType);
      texture.minFilter = texture.magFilter = T.NearestFilter; texture.needsUpdate = true;
      this.segmentUniforms[key].value?.dispose(); this.segmentUniforms[key].value = texture;
    }
    this.segmentUniforms.uContourCount.value = tree.count;
    if(tree.count>0 || samples.length===0){
      this.size.set(1,1);this.meshNearest=this.emptyNearest;
      for(const target of [...this.nearest,...this.fields,this.target])target.setSize(1,1);
      return;
    }
    this.size.set(width, height);
    for (const target of [...this.nearest, ...this.fields, this.target])
      target.setSize(width, height);
    const values = new Float32Array(width * height * 4),
      distances = new Float32Array(width * height).fill(Infinity);
    for (const p of samples) {
      const px = ((p.x / aspect + 0.1) / 1.2) * (width - 1),
        py = ((p.y + 0.1) / 1.2) * (height - 1),
        x = Math.round(px),
        y = Math.round(py);
      if (x < 0 || x >= width || y < 0 || y >= height) continue;
      const index = y * width + x,
        d = (px - x) ** 2 + (py - y) ** 2;
      if (d >= distances[index]) continue;
      distances[index] = d;
      values.set([p.x, p.y, 1, Math.atan2(p.ty, p.tx)], index * 4);
    }
    const seeds = new T.DataTexture(
      values,
      width,
      height,
      T.RGBAFormat,
      T.FloatType,
    );
    seeds.minFilter = T.NearestFilter;
    seeds.magFilter = T.NearestFilter;
    seeds.needsUpdate = true;
    this.uniforms.uRoleFilter.value = 1;
    this.uniforms.uPixel.value.set(1 / width, 1 / height);
    this.uniforms.uAspect.value = aspect;
    this.uniforms.uInput.value = seeds;
    let front = 0;
    for (let step = 2 ** Math.ceil(Math.log2(width)); step >= 1; step /= 2) {
      this.uniforms.uJump.value = step;
      const target = this.nearest[front];
      pass(this.materials[1], target);
      this.uniforms.uInput.value = target.texture;
      front = 1 - front;
    }
    this.meshNearest = this.uniforms.uInput.value;
    pass(this.materials[2], this.fields[0]);
    this.uniforms.uInput.value = this.fields[0].texture;
    pass(this.materials[4], this.target);
    seeds.dispose();
  }
  update(
    labels: T.Texture,
    normals: T.Texture,
    aspect: number,
    resolution: number,
    revision: number,
    pass: (m: T.RawShaderMaterial, t: T.WebGLRenderTarget) => void,
    roleFilter = 0,
  ) {
    this.segmentUniforms.uContourCount.value = 0;
    const width = Math.min(
        roleFilter ? 2048 : 192,
        Math.max(64, Math.round(resolution)),
      ),
      height = Math.max(32, Math.round(width / aspect)),
      key = `${width}/${height}/${revision}/${roleFilter}`;
    if (key === this.key) return;
    this.key = key;
    this.size.set(width, height);
    for (const target of [
      ...this.nearest,
      ...this.actors,
      ...this.fields,
      this.target,
      this.boundary,
      this.surface,
    ])
      target.setSize(width, height);
    this.uniforms.uRoleFilter.value = roleFilter;
    this.uniforms.uLabels.value = labels;
    this.uniforms.uNormals.value = normals;
    this.uniforms.uPixel.value.set(1 / width, 1 / height);
    this.uniforms.uAspect.value = aspect;
    const nearest = (targets: T.WebGLRenderTarget[], actor: boolean) => {
      this.uniforms.uActorOnly.value = actor ? 1 : 0;
      pass(this.materials[0], targets[0]);
      let front = 0;
      for (let step = 2 ** Math.ceil(Math.log2(width)); step >= 1; step /= 2) {
        this.uniforms.uJump.value = step;
        this.uniforms.uInput.value = targets[front].texture;
        pass(this.materials[1], targets[1 - front]);
        front = 1 - front;
      }
      return targets[front];
    };
    const contour = nearest(this.nearest, false),
      actor = nearest(this.actors, true);
    this.meshNearest=roleFilter>0?contour.texture:null;
    this.uniforms.uInput.value = contour.texture;
    this.uniforms.uActors.value = actor.texture;
    pass(this.materials[2], this.fields[0]);
    for (let i = 0; i < 2; i++) {
      this.uniforms.uInput.value = this.fields[i % 2].texture;
      pass(this.materials[3], this.fields[1 - (i % 2)]);
    }
    this.uniforms.uInput.value = this.fields[0].texture;
    pass(this.materials[4], this.target);
    pass(this.materials[5], this.boundary);
    pass(this.materials[6], this.surface);
  }
  dispose() {
    this.emptyNearest.dispose();
    for(const key of ['uContourBounds','uContourNodes','uContourEdges','uContourTangents'] as const)this.segmentUniforms[key].value?.dispose();
    [
      ...this.nearest,
      ...this.actors,
      ...this.fields,
      this.target,
      this.boundary,
      this.surface,
    ].forEach((t) => t.dispose());
    this.materials.forEach((m) => m.dispose());
  }
}
