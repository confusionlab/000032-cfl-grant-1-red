import * as T from "three";
import { fullscreenVertex } from "./shaders.ts";
/** EEVEE SAMPLING_TRANSPARENCY is the base-7 Halton dimension. */
export function blenderTransparencySample(index: number) {
  let n = index + 1,
    value = 0,
    scale = 1;
  while (n > 0) {
    scale /= 7;
    value += (n % 7) * scale;
    n = Math.floor(n / 7);
  }
  return Math.fround(value);
}
export function subpixelSamples(count = 16) {
  const radical = (index: number, base: number) => {
    let value = 0,
      scale = 1;
    while (index > 0) {
      scale /= base;
      value += (index % base) * scale;
      index = Math.floor(index / base);
    }
    return value;
  };
  // A bounded pixel filter, independent of brush density or scene dimensions.
  return Array.from(
    { length: count },
    (_, i) =>
      new T.Vector2(
        ((radical(i + 1, 2) + 0.5) % 1) - 0.5,
        ((radical(i + 1, 3) + 2 / 3) % 1) - 0.5,
      ),
  );
}
export function accumulationMaterial() {
  return new T.RawShaderMaterial({
    glslVersion: T.GLSL3,
    vertexShader: fullscreenVertex,
    fragmentShader: `precision highp float;precision highp int;
in vec2 vUv;uniform sampler2D uCurrent,uPrevious;uniform float uWeight,uNativeFilm;uniform vec2 uFilmOffset;out vec4 outColor;
float lumaWeight(vec3 rgb){return 1./(4.+dot(rgb,vec3(1.,2.,1.)));}
void main(){vec4 current=vec4(0);float total=0.,colorWeight=0.;ivec2 size=textureSize(uCurrent,0);vec2 pixel=1./vec2(size);
for(int y=-2;y<=2;y++)for(int x=-2;x<=2;x++){vec2 d=vec2(x,y)-uFilmOffset;float r=dot(d,d)/2.25;if(r<1.){float w=exp(-.5/(.284*.284)*r);vec4 sampleColor=uNativeFilm>.5?texelFetch(uCurrent,clamp(ivec2(gl_FragCoord.xy)+ivec2(x,y),ivec2(0),size-1),0):texture(uCurrent,vUv+vec2(x,y)*pixel);total+=w;if(uNativeFilm>.5)w*=lumaWeight(sampleColor.rgb);colorWeight+=w;current+=sampleColor*w;}}
if(uNativeFilm>.5){
 // EEVEE Film::store_combined: luminance-weight both spatial samples and
 // accumulated history. Alpha holds the independent geometric film weight.
 vec4 previous=uWeight>.999?vec4(0):texelFetch(uPrevious,ivec2(gl_FragCoord.xy),0);
 float history=lumaWeight(previous.rgb)*previous.a;
 vec3 rgb=(previous.rgb*history+current.rgb)/max(1e-8,history+colorWeight);
 // Native combined storage is rounded half-float; film weights are float32.
 rgb=vec3(unpackHalf2x16(packHalf2x16(rgb.xy)),unpackHalf2x16(packHalf2x16(vec2(rgb.z,0.))).x);
 outColor=vec4(rgb,previous.a+total);
}else{current/=max(1e-8,total);outColor=uWeight>.999?current:mix(texture(uPrevious,vUv),current,uWeight);}
}`,
    uniforms: {
      uCurrent: { value: null },
      uPrevious: { value: null },
      uWeight: { value: 1 },
      uNativeFilm: { value: 0 },
      uFilmOffset: { value: new T.Vector2() },
    },
  });
}
export function accumulationTargets(
  width: number,
  height: number,
  native = false,
) {
  return [0, 1].map(
    () =>
      new T.WebGLRenderTarget(width, height, {
        type: native ? T.FloatType : T.HalfFloatType,
        depthBuffer: false,
      }),
  );
}
