import { cmf } from "./spectral";
export const quadVertex = `precision highp float;in vec3 position;out vec2 vUv;void main(){vUv=position.xy*.5+.5;gl_Position=vec4(position.xy,0,1);}`;
const common = `precision highp float;precision highp int;
in vec2 vUv;uniform sampler2D uK0,uK1,uK2,uMat,uB0,uB1,uB2,uBMat,uR0,uR1,uR2,uRMat,uAtlas;
uniform vec2 uSize,uCenter,uTangent;uniform float uAspect,uWidth,uAlong,uStep,uTile,uEnableA,uEnableB,uPressure,uLoad,uPickup,uMix,uViscosity,uWet,uRelief,uRough,uLight,uGrain,uReset;
uniform vec4 uFresh0,uFresh1,uFresh2;
float reflectance(float k){k=max(.000001,k);return 1./(1.+k+sqrt(k*(k+2.)));}
vec4 reflectance(vec4 k){k=max(vec4(.000001),k);return 1./(1.+k+sqrt(k*(k+2.)));}
vec4 absorption(vec4 r){r=clamp(r,.0001,.9999);return (1.-r)*(1.-r)/(2.*r);}
vec4 film(vec4 k,float depth,vec4 ground){vec4 a=1.+max(k,.000001),b=sqrt(a*a-1.);vec4 e=exp(-min(vec4(45.),b*depth*95.));vec4 den=a+b-(a-b)*e*e;vec4 r=(1.-e*e)/max(den,vec4(.000001)),t=2.*b*e/max(den,vec4(.000001));return clamp(r+t*t*ground/max(vec4(.0001),1.-r*ground),0.,1.);}
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1)),f.x),f.y);}
vec2 metric(vec2 uv){return uv*vec2(uAspect,1.);}
vec2 local(vec2 uv){vec2 q=metric(uv)-uCenter;return vec2(dot(q,uTangent),dot(q,vec2(-uTangent.y,uTangent.x)));}
float contact(vec2 uv){vec2 q=local(uv)/max(uWidth,.0001);return exp(-q.x*q.x*13.)*(1.-smoothstep(.40,.51,abs(q.y)))*(1.-smoothstep(.45,.7,abs(q.x)));}
ivec2 bounded(ivec2 p){return clamp(p,ivec2(0),ivec2(uSize)-1);}
vec2 flowAt(ivec2 tc){if(any(lessThan(tc,ivec2(0)))||any(greaterThanEqual(tc,ivec2(uSize))))return vec2(0);vec2 uv=(vec2(tc)+.5)/uSize;vec4 mat=texelFetch(uMat,tc,0);vec2 q=local(uv)/max(uWidth,.0001);vec2 cross=vec2(-uTangent.y,uTangent.x);float yield=.12+uViscosity*.43,mobile=max(0.,uPressure-yield)/(1.+uViscosity*3.);vec2 gradient=vec2(texelFetch(uMat,bounded(tc+ivec2(1,0)),0).r-texelFetch(uMat,bounded(tc-ivec2(1,0)),0).r,texelFetch(uMat,bounded(tc+ivec2(0,1)),0).r-texelFetch(uMat,bounded(tc-ivec2(0,1)),0).r)/max(.025,mat.r);vec2 v=(uTangent*.75+cross*sign(q.y)*.6-clamp(gradient,vec2(-2),vec2(2))*1.4)*contact(uv)*mobile*mat.g*1.5;v*=min(1.,.58/max(.00001,abs(v.x)+abs(v.y)));if(tc.x==0)v.x=max(0.,v.x);if(tc.y==0)v.y=max(0.,v.y);if(tc.x==int(uSize.x)-1)v.x=min(0.,v.x);if(tc.y==int(uSize.y)-1)v.y=min(0.,v.y);return v;}
`;
const output = `layout(location=0)out vec4 out0;layout(location=1)out vec4 out1;layout(location=2)out vec4 out2;layout(location=3)out vec4 outMat;`;
export const copyField =
  common +
  output +
  `void main(){ivec2 p=ivec2(gl_FragCoord.xy);out0=texelFetch(uK0,p,0);out1=texelFetch(uK1,p,0);out2=texelFetch(uK2,p,0);outMat=texelFetch(uMat,p,0);}`;
export const carryField =
  common +
  output +
  `void main(){
// Sample the leading edge rather than repeatedly sampling the fresh deposit
// behind the brush. This lets pickup work independently of interface stirring.
vec2 cross=vec2(-uTangent.y,uTangent.x);vec2 uv=(uCenter+uTangent*uWidth*.32+cross*((vUv.x-.5)*uWidth*.95))/vec2(uAspect,1.);
vec4 m=texture(uMat,uv),old=texture(uRMat,vUv);float amount=uReset>.5?0.:clamp(uPickup*uPressure*m.g*(1.-exp(-m.r*2.))*1.2,0.,.55);
vec4 r0=uReset>.5?uFresh0:texture(uR0,vUv),r1=uReset>.5?uFresh1:texture(uR1,vUv),r2=uReset>.5?uFresh2:texture(uR2,vUv);
out0=mix(mix(r0,uFresh0,.012),texture(uK0,uv),amount);out1=mix(mix(r1,uFresh1,.012),texture(uK1,uv),amount);out2=mix(mix(r2,uFresh2,.012),texture(uK2,uv),amount);outMat=vec4(max(.05,uLoad),amount,m.r,1.);
}`;
export const moveField =
  common +
  output +
  `void main(){ivec2 p=ivec2(gl_FragCoord.xy);vec4 m=texelFetch(uMat,p,0);vec2 v=flowAt(p);float keep=1.-abs(v.x)-abs(v.y);float h=m.r*keep;vec4 k0=texelFetch(uK0,p,0)*h,k1=texelFetch(uK1,p,0)*h,k2=texelFetch(uK2,p,0)*h;float wet=m.g*h;
for(int i=0;i<4;i++){ivec2 d=i==0?ivec2(-1,0):i==1?ivec2(1,0):i==2?ivec2(0,-1):ivec2(0,1);ivec2 n=p+d;if(any(lessThan(n,ivec2(0)))||any(greaterThanEqual(n,ivec2(uSize))))continue;vec2 nv=flowAt(n);float flux=i==0?max(0.,nv.x):i==1?max(0.,-nv.x):i==2?max(0.,nv.y):max(0.,-nv.y);vec4 nm=texelFetch(uMat,n,0);float mass=nm.r*flux;h+=mass;wet+=nm.g*mass;k0+=texelFetch(uK0,n,0)*mass;k1+=texelFetch(uK1,n,0)*mass;k2+=texelFetch(uK2,n,0)*mass;}
out0=h>1e-8?k0/h:vec4(0);out1=h>1e-8?k1/h:vec4(0);out2=h>1e-8?k2/h:vec4(0);outMat=vec4(h,h>1e-8?wet/h:0.,m.ba);
}`;
export const depositField =
  common +
  output +
  `void main(){ivec2 p=ivec2(gl_FragCoord.xy);vec4 old=texelFetch(uMat,p,0);out0=texelFetch(uK0,p,0);out1=texelFetch(uK1,p,0);out2=texelFetch(uK2,p,0);outMat=old;vec2 q=local(vUv);float across=q.y/uWidth+.5;if(across<=0.||across>=1.)return;
float longitudinal=clamp(uAlong+q.x/max(uWidth*3.,.0001),.002,.998);vec2 tile=vec2(mod(uTile,6.),5.-floor(uTile/6.));vec2 uv=(vec2(longitudinal,across)+tile)/6.;vec3 brush=textureLod(uAtlas,uv,0.).rgb;
// Correlated bristle bundles give irregular furrows without periodic comb teeth.
// The original atlas still supplies the brush's load/height pattern.
float bundles=noise(vec2(across*19.+uTile*3.,longitudinal*1.8));
float fine=noise(vec2(across*137.+bundles*2.,longitudinal*5.+uTile));
float coarse=noise(vec2(across*7.+uTile,longitudinal*3.));
float tip=clamp(uAlong+q.x/max(uWidth*3.,.0001),0.,1.);
float start=.006+.035*noise(vec2(across*22.,uTile));
float end=.985-.045*noise(vec2(across*17.,uTile+6.));
float endMask=smoothstep(start,start+.009,tip)*(1.-smoothstep(end,end+.012,tip));
float body=1.-smoothstep(.41,.49,abs(across-.5)+.016*(coarse-.5));
float mask=mix(smoothstep(.055,.19,brush.g),1.,min(.65,uLoad*.5))*contact(vUv)*endMask*body;if(mask<.002)return;
float ridges=.22+.95*pow(bundles,.8)+.20*fine;
float dryH=texture(uBMat,vUv).r;float catchRidge=1.;if(uWet<.2){float grain=sin(vUv.x*uSize.x*1.7)*sin(vUv.y*uSize.y*1.9);catchRidge=smoothstep(-.3,.8,grain+brush.r*1.4);}
float added=max(.00001,uLoad*.65*uStep*mask*(.18+.82*pow(max(0.,brush.r),.7))*ridges*catchRidge);float total=old.r+added;
vec4 fresh0=uEnableB>.5?texture(uR0,vec2(across,.5)):uFresh0,fresh1=uEnableB>.5?texture(uR1,vec2(across,.5)):uFresh1,fresh2=uEnableB>.5?texture(uR2,vec2(across,.5)):uFresh2;
// A is exchange at the brush/canvas interface. B is the traveling reservoir.
// All combinations retain identical deposition volume and optical layering.
float stirred=uEnableA>.5?min(old.r,old.r*uMix*uPressure*old.g):0.;float mixMass=added+stirred;vec4 mixed0=(fresh0*added+out0*stirred)/max(.000001,mixMass),mixed1=(fresh1*added+out1*stirred)/max(.000001,mixMass),mixed2=(fresh2*added+out2*stirred)/max(.000001,mixMass);
// Effective spectral surface: an optical coat over unagitated lower paint.
// The reservoir retains cross-brush differences, producing dragged marbling.
if(old.r>.00001){out0=absorption(film(mixed0,added*1.8,reflectance(out0)));out1=absorption(film(mixed1,added*1.8,reflectance(out1)));out2=absorption(film(mixed2,added*1.8,reflectance(out2)));}else{out0=fresh0;out1=fresh1;out2=fresh2;}
outMat=vec4(min(4.,total),(old.g*old.r+uWet*added)/max(.000001,total),0,1);
}`;
export const dryField =
  common +
  output +
  `void main(){vec4 m=texture(uMat,vUv),b=texture(uBMat,vUv);vec4 ground0=b.r>.00001?reflectance(texture(uB0,vUv)):vec4(.92),ground1=b.r>.00001?reflectance(texture(uB1,vUv)):vec4(.92),ground2=b.r>.00001?reflectance(texture(uB2,vUv)):vec4(.92);out0=absorption(film(texture(uK0,vUv),m.r,ground0));out1=absorption(film(texture(uK1,vUv),m.r,ground1));out2=absorption(film(texture(uK2,vUv),m.r,ground2));outMat=vec4(m.r+b.r,0,0,1);}`;
const cmfCode = cmf
  .map(
    (row, j) =>
      `const float C${j}[12]=float[12](${row.map((v) => v.toFixed(12)).join(",")});`,
  )
  .join("\n");
export const displayField =
  common +
  `out vec4 color;
${cmfCode}
float height(vec2 uv){return texture(uMat,clamp(uv,0.,1.)).r+texture(uBMat,clamp(uv,0.,1.)).r;}
vec3 gamma(vec3 c){return mix(12.92*c,1.055*pow(max(c,vec3(0)),vec3(1./2.4))-.055,step(vec3(.0031308),c));}
void main(){
vec4 m=texture(uMat,vUv),b=texture(uBMat,vUv);vec4 r0=b.r>.00001?reflectance(texture(uB0,vUv)):vec4(.92),r1=b.r>.00001?reflectance(texture(uB1,vUv)):vec4(.92),r2=b.r>.00001?reflectance(texture(uB2,vUv)):vec4(.92);
if(m.r>.00001){r0=film(texture(uK0,vUv),m.r,r0);r1=film(texture(uK1,vUv),m.r,r1);r2=film(texture(uK2,vUv),m.r,r2);}
vec3 xyz=vec3(0);for(int i=0;i<12;i++){float r=i<4?r0[i]:i<8?r1[i-4]:r2[i-8];xyz+=r*vec3(C0[i],C1[i],C2[i]);}
vec3 rgb=mat3(3.24096994,-.96924364,.05563008,-1.53738318,1.8759675,-.20397696,-.49861076,.04155506,1.05697151)*xyz;
float mm=200./uSize.x;vec2 d=vec2(1.)/uSize;float hx=(height(vUv+vec2(d.x,0))-height(vUv-vec2(d.x,0)))/(2.*mm),hy=(height(vUv+vec2(0,d.y))-height(vUv-vec2(0,d.y)))/(2.*mm);
float canvas=(sin(vUv.x*uSize.x*1.73)*sin(vUv.y*uSize.y*1.91))*.018*uGrain*exp(-(m.r+b.r)*12.);vec3 N=normalize(vec3(-hx*uRelief+canvas,-hy*uRelief-canvas,1.));
float angle=uLight*.01745329252;vec3 L=normalize(vec3(cos(angle)*.72,sin(angle)*.72,.69)),V=vec3(0,0,1),H=normalize(L+V);float nl=max(.001,dot(N,L)),nv=max(.001,N.z),nh=max(.001,dot(N,H)),vh=max(.001,H.z);
float rough=clamp(uRough+(1.-m.g)*.12,.12,.8),alpha=rough*rough,a2=alpha*alpha;float D=a2/(3.14159265*pow(nh*nh*(a2-1.)+1.,2.));float k=pow(rough+1.,2.)/8.;float G=nl/(nl*(1.-k)+k)*nv/(nv*(1.-k)+k);float F=.037+(.963)*pow(1.-vh,5.);float spec=D*G*F/(4.*nl*nv);
float shade=1.,h=height(vUv);for(int i=1;i<=10;i++){float s=float(i)*.11;vec2 uv=vUv+L.xy*s/(mm*uSize);float obstacle=height(uv);shade*=1.-.09*smoothstep(.015,.12,(obstacle-h)*uRelief-L.z*s);}
vec3 lit=max(vec3(0),rgb)*(.30+.77*nl*shade)*(1.+canvas*.18)+vec3(min(1.3,spec)*nl*shade*1.7)*smoothstep(.002,.07,m.r+b.r);
color=vec4(clamp(gamma(max(vec3(0),lit)),0.,1.),1.);
}`;
