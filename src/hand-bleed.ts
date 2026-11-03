/** One spherical pigment influence; it is never paint-source geometry. */
export interface HandBleed {
  schema: "custom-paint-hand-bleed/1";
  sourceFrame: number;
  center: number[];
  maxRadius: number;
  feather: number;
  start: number;
  peak: number;
  end: number;
}
export function validateHandBleed(value: HandBleed) {
  if (
    !value ||
    value.schema !== "custom-paint-hand-bleed/1" ||
    !Array.isArray(value.center) ||
    value.center.length !== 3 ||
    ![
      ...value.center,
      value.sourceFrame,
      value.maxRadius,
      value.feather,
      value.start,
      value.peak,
      value.end,
    ].every(Number.isFinite) ||
    value.maxRadius <= 0 ||
    value.feather <= 0 ||
    value.feather >= value.maxRadius ||
    value.start >= value.peak ||
    value.peak >= value.end
  )
    throw Error("Invalid hand-bleed pigment influence.");
}
const smooth = (a: number, b: number, x: number) => {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
export function handBleedAt(effect: HandBleed, frame = effect.sourceFrame) {
  const progress =
    frame <= effect.peak
      ? smooth(effect.start, effect.peak, frame)
      : 1 - smooth(effect.peak, effect.end, frame);
  return {
    radius: effect.maxRadius * progress,
    feather: effect.feather,
    strength: Math.min(
      smooth(effect.start, effect.start + 8, frame),
      1 - smooth(effect.end - 5, effect.end, frame),
    ),
  };
}
/** Anchor-only lookup: every fragment of one stroke receives one pigment. */
export const handBleedGLSL = `
uniform sampler2D uBleedLabels;uniform vec3 uBleedCenter;
uniform float uBleedRadius,uBleedFeather,uBleedStrength;
vec3 strokeBleed(vec3 source,vec3 anchor,vec2 uv,float random){
 if(uBleedStrength<=0.||uBleedRadius<=0.)return source;
 vec2 label=floor(textureLod(uBleedLabels,uv,0.).rg*255.+.5);
 // Main's Red partition only; Black and every crowd/shadow/background stay intact.
 if(label.x!=2.||label.y!=0.)return source;
 float distanceToHand=length(anchor-uBleedCenter)+(random-.5)*uBleedFeather;
 float weight=(1.-smoothstep(uBleedRadius-uBleedFeather,uBleedRadius+uBleedFeather,distanceToHand))*uBleedStrength;
 vec3 black=vec3(.006,.006,.007)*max(.25,dot(source,vec3(.2126,.7152,.0722)));
 return mix(source,black,weight);
}`;
