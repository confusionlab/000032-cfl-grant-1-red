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
  /** Optional anatomical boundary. Legacy snapshots retain their original sphere. */
  arm?: { start: number[]; end: number[]; radius: number }[];
  armFeather?: number;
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
  if (
    value.arm !== undefined &&
    (!Array.isArray(value.arm) ||
      value.arm.length !== 3 ||
      !Number.isFinite(value.armFeather) ||
      value.armFeather! <= 0 ||
      value.arm.some(
        (c) =>
          !c ||
          !Array.isArray(c.start) ||
          !Array.isArray(c.end) ||
          c.start.length !== 3 ||
          c.end.length !== 3 ||
          ![...c.start, ...c.end, c.radius].every(Number.isFinite) ||
          c.radius <= value.armFeather!,
      ))
  )
    throw Error("Invalid hand-and-arm pigment boundary.");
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
uniform vec4 uBleedArm[6];uniform float uBleedArmFeather;
float bleedArmDistance(vec3 p,vec4 a,vec4 b){
 vec3 ab=b.xyz-a.xyz;float t=clamp(dot(p-a.xyz,ab)/max(dot(ab,ab),1e-10),0.,1.);
 return length(p-mix(a.xyz,b.xyz,t))-a.w;
}
vec3 strokeBleed(vec3 source,vec3 anchor,vec2 uv,float random){
 if(uBleedStrength<=0.||uBleedRadius<=0.)return source;
 vec2 label=floor(textureLod(uBleedLabels,uv,0.).rg*255.+.5);
 // Main's Red partition only; Black and every crowd/shadow/background stay intact.
 if(label.x!=2.||label.y!=0.)return source;
 float distanceToHand=length(anchor-uBleedCenter)+(random-.5)*uBleedFeather;
 float weight=(1.-smoothstep(uBleedRadius-uBleedFeather,uBleedRadius+uBleedFeather,distanceToHand))*uBleedStrength;
 if(uBleedArmFeather>0.){
  float armDistance=min(bleedArmDistance(anchor,uBleedArm[0],uBleedArm[1]),min(bleedArmDistance(anchor,uBleedArm[2],uBleedArm[3]),bleedArmDistance(anchor,uBleedArm[4],uBleedArm[5])));
  weight*=1.-smoothstep(-uBleedArmFeather,uBleedArmFeather,armDistance+(random-.5)*uBleedArmFeather);
 }
 vec3 black=vec3(.006,.006,.007)*max(.25,dot(source,vec3(.2126,.7152,.0722)));
 return mix(source,black,weight);
}`;
