import {BVHShaderGLSL} from 'three-mesh-bvh';
import {contourSegmentQuery} from './contourSegments.ts';
export const fullscreenVertex = `precision highp float;in vec3 position;out vec2 vUv;void main(){vUv=position.xy*.5+.5;gl_Position=vec4(position.xy,0,1);}`;
export const common = `
precision highp float;precision highp int;
#define PI 3.141592653589793
#define saturate(x) clamp(x,0.0,1.0)
float hash(float n){uint x=floatBitsToUint(n);x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;x^=x>>16;return float(x)/4294967295.0;}
uint rot(uint x,uint k){return (x<<k)|(x>>(32u-k));}
uint bhash(uint x,uint y,uint z,uint count){uint a=0xdeadbeefu+(count<<2u)+13u,b=a,c=a;a+=x;b+=y;c+=z;c^=b;c-=rot(b,14u);a^=c;a-=rot(c,11u);b^=a;b-=rot(a,25u);c^=b;c-=rot(b,16u);a^=c;a-=rot(c,4u);b^=a;b-=rot(a,14u);c^=b;c-=rot(b,24u);return c;}
float bfloat(uint seed,uint id){return float(bhash(seed,id,0u,2u))/4294967296.;}
vec3 bstyle(uint id){uint k=floatBitsToUint(float(int(id)));return vec3(float(bhash(k,0u,0u,1u)),float(bhash(k,floatBitsToUint(1.),0u,2u)),float(bhash(k,floatBitsToUint(2.),0u,2u)))/4294967296.;}
vec3 rgb2hsv(vec3 c){vec4 K=vec4(0,-1.0/3.0,2.0/3.0,-1);vec4 p=mix(vec4(c.bg,K.wz),vec4(c.gb,K.xy),step(c.b,c.g));vec4 q=mix(vec4(p.xyw,c.r),vec4(c.r,p.yzx),step(p.x,c.r));float d=q.x-min(q.w,q.y),e=1e-10;return vec3(abs(q.z+(q.w-q.y)/(6.0*d+e)),d/(q.x+e),q.x);}
vec3 hsv2rgb(vec3 c){vec3 p=abs(fract(c.xxx+vec3(0,2.0/3.0,1.0/3.0))*6.0-3.0);return c.z*mix(vec3(1),clamp(p-1.0,0.0,1.0),c.y);}
vec2 direction(float a){return vec2(sin(a),cos(a));}
vec3 oilTint(vec3 source,vec3 random,vec3 variation){
 // The original material multiplies the refracted source by a random tint;
 // rotating the source hue gives a radically different red/yellow palette.
 vec3 tint=random/max(.00001,max(random.x,max(random.y,random.z)));
 tint=mix(vec3(1.),tint,variation.x);
 float luminance=dot(tint,vec3(.2126,.7152,.0722));
 tint=mix(tint,vec3(luminance),variation.y*.5);
 return source*tint*mix(1.,random.z*2.,variation.z);
}
`;

export const oilSurface = `
uniform sampler2D uBrush;uniform float uContrast,uFirmness,uDebug,uAlphaSample;
vec4 paintSurface(vec2 brushUV,vec3 P,vec3 anchor,vec3 random,vec4 hsv,float opacity,vec3 source){
 // Blender STEPPED Map Range uses floor(factor*(steps+1))/steps.
 // The atlas group then wraps by 36, rather than choosing floor(factor*36).
 float index=mod((floor(dot(random,vec3(1./3.))*37.)/36.)*36.,36.);
 vec2 tile=vec2(floor(mod(index,5.994)),5.-floor(index/6.));vec2 atlas=(brushUV+tile)/6.;
 vec2 dx=dFdx(atlas),dy=dFdy(atlas);vec3 tex=textureGrad(uBrush,atlas,dx*(2./3.),dy*(2./3.)).rgb;
 float height=tex.r*hsv.a;
 vec2 dh=vec2(textureGrad(uBrush,atlas+dx*.1,dx*(2./3.),dy*(2./3.)).r,textureGrad(uBrush,atlas+dy*.1,dx*(2./3.),dy*(2./3.)).r)*hsv.a-height;
 vec3 N=normalize(P-anchor),Rx=cross(dFdy(P),N),Ry=cross(N,dFdx(P));
 float det=dot(dFdx(P),Rx);
 vec3 bump=normalize(.1*abs(det)*N-.001*(gl_FrontFacing?1.:-1.)*sign(det)*(dh.x*Rx+dh.y*Ry));
 bump=normalize(mix(N,bump,.5));
 float dotLight=dot(bump,vec3(0,.8,.6));
 float gray=.5+clamp(dotLight,0.,1.)+.5*clamp((dotLight-.8)/.2,0.,1.);
 vec3 tint=random/max(.000001,max(random.x,max(random.y,random.z)));
 vec3 factor=mix(vec3(gray),tint,clamp(hsv.x*(1.+brushUV.x),0.,1.));
 factor*=mix(1.,random.z*2.,hsv.z);
 vec3 color=source*factor+vec3(.1*random.y*hsv.y);
 float low=.99*clamp((uContrast-.5)/.5,0.,1.),high=.01+.99*clamp(uContrast/.5,0.,1.);
 float mask=clamp((tex.g-low)/max(.00001,high-low),0.,1.);
 float alpha=mix(mask,smoothstep(.16,.20,mask),uFirmness)*opacity;
 if(uDebug>.5&&uDebug<1.5)color=factor;else if(uDebug>1.5&&uDebug<2.5)color=source;else if(uDebug>3.5)color=random;else if(uDebug>2.5)color=tex;
 return vec4(max(vec3(0),color),alpha);
}`;

// Refine the raster nearest-point cache at the actual query position. Blender
// samples point attributes at the nearest contour point, rather than blending
// unrelated tangents on either side of a Voronoi boundary.
const nativeNearestContour=`
vec2 nativeNearestPosition;
`+contourSegmentQuery+`
vec4 nativeNearest(vec2 p){
// The mesh segment tree is exact. Near-first traversal finds its own upper
// bound; a full-resolution jump-flood image adds work without changing it.
if(uContourCount>0){nativeNearestPosition=vec2(0);return contourNearest(p,vec4(0,1,1e10,1));}
vec2 grid=(p/vec2(uAspect,1)+.1)/1.2*(uGuideSize-1.);ivec2 center=ivec2(floor(grid+.5));vec4 best=vec4(0);float d=1e20;
for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){ivec2 tc=clamp(center+ivec2(x,y),ivec2(0),ivec2(uGuideSize)-1);vec4 q=texelFetch(uGuideSurface,tc,0);float dd=dot(p-q.xy,p-q.xy);if(q.z>.5&&dd<d){d=dd;best=q;}}
nativeNearestPosition=best.xy;return contourNearest(p,vec4(cos(best.w),sin(best.w),sqrt(d),1.));}
`;

/** Original demo path: source contour segment queries drive stroke size. */
export const originalStateFragment=common+`
in vec2 vUv;uniform sampler2D uSeeds,uSeedStyle,uSeedShape,uLabels,uGuide,uGuideSurface,uSourceDepth;uniform vec2 uGuideSize,uSourceProjection,uDepthRange;
uniform float uAspect,uLayer,uMinMax,uNativeSeedDepth;uniform vec4 uLengths,uWidths,uOpacity,uDirection;
layout(location=0)out vec4 state0;layout(location=1)out vec4 state1;layout(location=2)out vec4 state2;layout(location=3)out vec4 state3;
`+nativeNearestContour+`
float contrast(float x,float f){float low=.99*clamp((f-.5)*2.,0.,1.),high=.01+.99*clamp(f*2.,0.,1.);return clamp((x-low)/max(1e-8,high-low),0.,1.);}
void main(){
 state0=vec4(0);state1=vec4(0);state2=vec4(0);state3=vec4(0);
 ivec2 tc=ivec2(gl_FragCoord.xy);vec4 seed=texelFetch(uSeeds,tc,0);if(seed.w<.5)return;
 float role=floor(textureLod(uLabels,seed.xy,0.).r*255.+.5);
 if(uNativeSeedDepth<1.5){if(uLayer==1.){if(role>1.)return;}else if(role!=uLayer)return;}
 float frontDepth=textureLod(uSourceDepth,seed.xy,0.).r;if(uNativeSeedDepth>.5&&uNativeSeedDepth<1.5&&uLayer!=1.&&abs((seed.w-.5)-frontDepth)>max(.003,frontDepth*.004))return;
 vec2 p=seed.xy*vec2(uAspect,1.),guv=((seed.xy+.1)/1.2*(uGuideSize-1.)+.5)/uGuideSize;
 vec4 g=nativeNearest(p),random=texelFetch(uSeedStyle,tc,0);
 float rawThreshold=g.z*.35/max(.0001,uSourceProjection.y)/.025;vec3 ribbon=texelFetch(uSeedShape,tc,0).xyz;
 // Original Delete Geometry rule. Near-contour samples remain dense; large
 // interior strokes are thinned using the same seed-1 random value as depth.
 if(ribbon.x*contrast(rawThreshold,clamp(uMinMax*2.,0.,1.))>uMinMax)return;
 float t=contrast(rawThreshold,uMinMax);
 float len=mix(uLengths.x,uLengths.y,t)*uSourceProjection.y*.05;
 float width=mix(uWidths.x,uWidths.y,t)*uSourceProjection.y*.01*(1.+random.w*.5);
 float opacity=mix(uOpacity.x,uOpacity.y,t);vec2 tangent=g.xy;if(length(tangent)<.1)tangent=vec2(0,1);
 vec2 aligned=direction(uDirection.x);if(dot(tangent,aligned)<0.)tangent=-tangent;tangent=mix(tangent,aligned,uDirection.y);
 float angle=atan(tangent.x,tangent.y);float sourceDepth=uNativeSeedDepth>.5?seed.w-.5:max(.1,frontDepth);if(uLayer==1.)sourceDepth=1000.;
 float compressed=.101+(sourceDepth-uDepthRange.x)/max(.0001,uDepthRange.y-uDepthRange.x)*(.01*uDepthRange.y/max(.0001,uDepthRange.x));
 float depth=.1+.1*compressed+ribbon.x*.001;state0=vec4(p,len,width);state1=vec4(angle,depth,angle,opacity);
 state2=vec4(ribbon.z,rawThreshold,random.w,sourceDepth+.5);state3=vec4(seed.xy,seed.z,ribbon.y);
}`;

export const originalPathFragment=common+`
uniform sampler2D uState0,uState1,uState2,uGuide,uGuideSurface,uNativePrevious;uniform vec2 uStateSize,uGuideSize,uProjection,uNativePreferred;uniform vec4 uDirection,uNativeSpiralBasis;uniform float uAspect,uPathPoints,uStraighten,uWrapping,uNativeIteration,uNativeSteps,uNativeSmooth;
out vec4 outColor;
`+nativeNearestContour+`
vec4 guideAt(vec2 p){return nativeNearest(p);}
vec2 interpolated(vec2 p,vec2 previous,float radius){vec2 sum=vec2(0);mat2 basis=mat2(uNativeSpiralBasis.xy,uNativeSpiralBasis.zw);for(int j=0;j<65;j++){float f=float(j)/64.,a=f*4.*PI;vec2 q=p+basis*vec2(cos(a),-sin(a))*radius*f;vec2 tangent=guideAt(q).xy;vec2 delta=(nativeNearestPosition-q)*.35/uProjection.y;vec2 t=mix(tangent,vec2(-delta.y,delta.x),uWrapping);if(uDirection.z<.5&&dot(t,previous)<0.)t=-t;sum+=mix(t,uNativePreferred,uDirection.y);}return length(sum)>1e-6?normalize(sum):previous;}
void main(){
 ivec2 pixel=ivec2(gl_FragCoord.xy);int row=pixel.y/int(uStateSize.y);ivec2 tc=ivec2(pixel.x,pixel.y%int(uStateSize.y));
 vec4 shape=texelFetch(uState0,tc,0),style=texelFetch(uState1,tc,0),extra=texelFetch(uState2,tc,0);if(extra.a<.5){outColor=vec4(0);return;}
 int steps=int(uNativeSteps),iteration=int(uNativeIteration);bool left=row<=steps;float side=left?-1.:1.;
 if(iteration==0){outColor=vec4(shape.xy+vec2(side*.000005,0),style.x+(left?PI:0.),extra.a);return;}
 if(row!=steps-iteration&&row!=steps+1+iteration){outColor=texelFetch(uNativePrevious,pixel,0);return;}
 int previousRow=row+(left?1:-1);vec4 previous=texelFetch(uNativePrevious,ivec2(tc.x,tc.y+previousRow*int(uStateSize.y)),0);
 vec2 p=previous.xy,dir=direction(previous.z);float previousDistance=guideAt(p).z;vec2 t=interpolated(p,dir*side,previousDistance*(1.+uNativeSmooth*.1))*side;
 vec2 blended=mix(t,dir,iteration>1?uStraighten:0.);if(length(blended)>.001)dir=normalize(blended);p+=dir*shape.z/(2.*uNativeSteps);
 float d=guideAt(p).z;vec2 gradient=p-nativeNearestPosition;
 if(length(gradient)>1e-5)p-=normalize(gradient)*(d-previousDistance)*uWrapping*(1.-uStraighten)*(1.-uDirection.y);
 outColor=vec4(p,atan(dir.x,dir.y),extra.a);
}`;

export const originalResampleFragment=common+`
uniform sampler2D uCurvePositions;uniform vec2 uStateSize;uniform float uPathPoints;out vec4 color;
vec2 at(ivec2 tc,int row){return texelFetch(uCurvePositions,ivec2(tc.x,tc.y+row*int(uStateSize.y)),0).xy;}
void main(){ivec2 pixel=ivec2(gl_FragCoord.xy);int row=pixel.y/int(uStateSize.y),last=int(uPathPoints)-1;ivec2 tc=ivec2(pixel.x,pixel.y%int(uStateSize.y));float total=0.;vec2 previous=at(tc,0);
for(int j=1;j<32;j++){if(j>last)break;vec2 p=at(tc,j);total+=distance(previous,p);previous=p;}
float target=total*float(row)/float(last),arc=0.;previous=at(tc,0);vec2 result=previous;
for(int j=1;j<32;j++){if(j>last)break;vec2 p=at(tc,j);float segment=distance(previous,p);if(target<=arc+segment||j==last){result=mix(previous,p,segment>1e-8?clamp((target-arc)/segment,0.,1.):0.);break;}arc+=segment;previous=p;}
color=vec4(result,0,1);}`;

export const originalBlurFragment=common+`
uniform sampler2D uCurvePositions;uniform vec2 uStateSize;uniform float uPathPoints;out vec4 color;
void main(){ivec2 pixel=ivec2(gl_FragCoord.xy);int row=pixel.y/int(uStateSize.y),last=int(uPathPoints)-1;vec4 p=texelFetch(uCurvePositions,pixel,0);if(row>0&&row<last)p.xy=(p.xy+texelFetch(uCurvePositions,pixel-ivec2(0,int(uStateSize.y)),0).xy+texelFetch(uCurvePositions,pixel+ivec2(0,int(uStateSize.y)),0).xy)/3.;color=p;}`;

export const stateFragment =

  common + `precision highp usampler2D;precision highp isampler2D;`+BVHShaderGLSL.common_functions+BVHShaderGLSL.bvh_struct_definitions+BVHShaderGLSL.bvh_ray_functions+
  `
uniform BVH uOwnBVH,uSceneBVH;uniform float uUseSurface;
bool surfaceHit(BVH tree,vec2 p,out float distance){uvec4 indices=uvec4(0);vec3 normal=vec3(0),bary=vec3(0);float side=0.;distance=1e20;return bvhIntersectFirstHit(tree,vec3(p,1),vec3(1e-9,1e-9,-1),indices,normal,bary,side,distance);}

in vec2 vUv;
uniform sampler2D uSeeds,uLabels,uColor,uNormals,uCoverage,uSeedShape,uSeedStyle,uGapRaw,uGapNearest,uOwnMask;
uniform float uLayer,uAspect,uSeed,uFrame,uUseCoverage,uHasOwnMask;
uniform vec2 uStateSize,uGapSize,uCellSize,uSourceProjection;uniform float uGapSpacing;
uniform vec4 uLengths,uWidths,uOpacity,uDirection,uFit,uContours,uContourExtra,uColorVariation;
uniform float uThreshold,uMinMax,uStraighten,uCoveragePass;
layout(location=0)out vec4 state0;layout(location=1)out vec4 state1;layout(location=2)out vec4 state2;layout(location=3)out vec4 state3;
float label(vec2 p){return floor(textureLod(uLabels,clamp(p/vec2(uAspect,1),0.0,1.0),0.).r*255.0+.5);}
bool inside(vec2 p){if(uLayer==1.)return true;if(uUseSurface>.5){float distance;return surfaceHit(uOwnBVH,p,distance);}if(uHasOwnMask>.5){vec2 uv=p/vec2(uAspect,1);return all(greaterThanEqual(uv,vec2(0)))&&all(lessThanEqual(uv,vec2(1)))&&textureLod(uOwnMask,uv,0.).r>.5;}return uLayer==1.?true:label(p)==uLayer;}
float reach(vec2 p,vec2 d,float r){float lo=0.,hi=r;for(int j=0;j<4;j++){float m=(lo+hi)*.5;if(inside(p+d*m))lo=m;else hi=m;}return (lo+hi)*.5;}
float bias(float random,float threshold){float a=(threshold-.5)+(uMinMax-.2);return pow(random,pow(2.,a*4.));}
float widthAt(vec2 p,vec2 axis,float radius){vec2 n=vec2(-axis.y,axis.x);return reach(p,n,radius)+reach(p,-n,radius);}
void main(){
 vec4 seed=texelFetch(uSeeds,ivec2(gl_FragCoord.xy),0);vec2 p=seed.xy*vec2(uAspect,1);float id=seed.z;
 state0=vec4(0);state1=vec4(0);state2=vec4(0);state3=vec4(0);
 if(seed.w<.5)return;
 float sourceDepth=10.;
 uint fillID=0u;
 if(uUseCoverage>.5){
  float passIndex=uCoveragePass-1.;vec2 offset=vec2(.37,.61)*passIndex;
  vec2 tc=p/uGapSpacing-offset;ivec2 base=ivec2(floor(tc));float best=1e9;vec2 anchor=p;
  for(int y=0;y<2;y++)for(int x=0;x<2;x++){vec4 candidate=texelFetch(uGapNearest,clamp(base+ivec2(x,y),ivec2(0),ivec2(uGapSize)-1),0);float d=dot(candidate.xy-p,candidate.xy-p);if(candidate.z>.5&&d<best){best=d;anchor=candidate.xy;}}
  p=anchor;seed.xy=p/vec2(uAspect,1);ivec2 cell=ivec2(round(p/uGapSpacing-offset));fillID=uint(cell.x+cell.y*1024+7000000+int(passIndex)*1048576);
 }
 if(uUseSurface>.5){float visible,own;bool hit=surfaceHit(uSceneBVH,p,visible);bool ownHit=surfaceHit(uOwnBVH,p,own);if(ownHit)sourceDepth=1./max(1e-8,1.-own);if(uLayer==1.){if(hit)return;}else if(!ownHit||(hit&&own>visible+.0000001))return;}else if(label(p)!=uLayer)return;
 vec4 randomShape=texelFetch(uSeedShape,ivec2(gl_FragCoord.xy),0);vec4 randomStyle=texelFetch(uSeedStyle,ivec2(gl_FragCoord.xy),0);
 if(uUseCoverage>.5){uint k=uint(uSeed+uFrame);randomShape=vec4(bfloat(k+11u,fillID),bfloat(k+23u,fillID),bfloat(k+37u,fillID),bfloat(k+43u,fillID));randomStyle=vec4(bstyle(fillID),bfloat(0u,fillID));}
 float len=mix(uLengths.x,uLengths.y,bias(randomShape.x,uLengths.z))*.1;
 float width=mix(uWidths.x,uWidths.y,bias(randomShape.y,uWidths.z))*.01;
 float opacity=mix(uOpacity.x,uOpacity.y,bias(randomShape.z,uOpacity.z));
 float rnd=randomShape.w;float angle=uDirection.x+mix(rnd*2.*PI,(rnd-.5)*uDirection.y,uDirection.z);
 vec2 axis=direction(angle);float fitted=0.;vec2 shift=vec2(0);
 if(uFit.x>0.){
  float radius=max(.0005,min(uLengths.y*.025,uWidths.y*.0075));
  float xx=0.,yy=0.,xy=0.,mx=0.,my=0.,area=0.,nearest=radius;vec2 outward=vec2(0);
  for(int k=0;k<8;k++){
   float a=float(k)*PI*.25;vec2 d=vec2(cos(a),sin(a));float dist=reach(p,d,radius);if(dist<nearest){nearest=dist;outward=d;}
   float r=dist/radius,r2=r*r,r3=r2*r,r4=r2*r2;area+=r2;mx+=r3*d.x*2./3.;my+=r3*d.y*2./3.;xx+=r4*d.x*d.x*.5;yy+=r4*d.y*d.y*.5;xy+=r4*d.x*d.y*.5;
  }
  area=max(area,1e-6);mx/=area;my/=area;xx=xx/area-mx*mx;yy=yy/area-my*my;xy=xy/area-mx*my;
  float anisotropy=length(vec2(xx-yy,2.*xy))/max(1e-5,xx+yy);
  float theta=atan(2.*xy,xx-yy)*.5;vec2 target=vec2(cos(theta),sin(theta));if(abs(target.y)<1e-6)target.y=0.;if(abs(target.x)<1e-6)target.x=0.;if(dot(target,axis)<0.)target=-target;
  if(anisotropy>.12)axis=target;
  float back=reach(p,-axis,len*.5),front=reach(p,axis,len*.5),chord=back+front;
  float thickness=widthAt(p,axis,radius);
  vec2 bp=p-axis*back*.75,fp=p+axis*front*.75;
  thickness=min(thickness,inside(bp)?widthAt(bp,axis,radius):2.*radius);
  thickness=min(thickness,inside(fp)?widthAt(fp,axis,radius):2.*radius);
  float thin=saturate((radius*1.9-thickness)/(radius*.9));float boundary=saturate(1.-nearest/(radius*.8));float rw=saturate((1.-chord/max(1e-6,len))*4.);
  fitted=uFit.x*max(thin,max(boundary,rw));float wl=max(uWidths.x*.01,thickness*.55),ll=max(uLengths.x*.1,min(thickness*1.8,chord*.95));
  width=mix(width,min(width,wl),fitted);len=mix(len,min(len,ll),fitted);
  shift=axis*((front-back)*.5*fitted);
  vec2 aligned=normalize(mix(direction(angle),axis,fitted));angle=atan(aligned.x,aligned.y);
 }
 p+=shift;
 // Native whole-brush silhouette placement is separate from feature centering.
 float radius=.5*length(vec2(len,width));vec2 gradient=vec2(0),fallback=vec2(1,0);bool anyMiss=false;
 for(int k=0;k<8;k++){float a=float(k)*PI*.25;vec2 d=vec2(cos(a),sin(a));bool miss=!inside(p+d*radius);if(miss){gradient+=d;if(!anyMiss)fallback=d;anyMiss=true;}}
 vec2 normal=length(gradient)>.001?normalize(gradient):fallback;if(inside(p+normal*radius))normal=fallback;
 float lo=0.,hi=radius;for(int j=0;j<6;j++){float mid=(lo+hi)*.5;if(inside(p+normal*mid))lo=mid;else hi=mid;}float distance=(lo+hi)*.5;
 vec2 along=direction(angle),cross=vec2(along.y,-along.x);float extent=.5*(abs(dot(normal,along))*len+abs(dot(normal,cross))*width);
 float move=anyMiss&&distance<extent?distance+(uFit.y*2.-1.)*extent:0.;float allow=clamp((uFit.y-.25)*4.,0.,1.);move-=max(0.,move)*fitted*(1.-allow);vec2 spill=normal*move;
 float tile=atan(axis.x,axis.y);vec2 rayXY=(seed.xy*2.-1.)/uSourceProjection;float rayScale=sqrt(1.+dot(rayXY,rayXY));float cameraDistance=sourceDepth*rayScale;float depth=((uLayer==1.?.3125:.25)+min(cameraDistance*.0001,.1)+uCoveragePass*.015/rayScale)*(1.+randomStyle.w*.004);
 state0=vec4(p,len,width);state1=vec4(angle,depth,tile,opacity);float coverageRank=seed.w-1.;if(uUseCoverage>.5){float value=mod(float(int(fillID)),1021.);coverageRank=fract(value*.61803398875);}
 state2=vec4(spill,coverageRank,sourceDepth+.5);state3=vec4(seed.xy,uUseCoverage>.5?float(fillID):id,fitted);
}`;

const pathUniforms=`
uniform sampler2D uState0,uState1,uState2,uState3,uGuide,uBoundary,uGuideSurface;
uniform vec2 uStateSize,uGuideSize;uniform float uAspect,uStraighten,uPathPoints;
uniform vec4 uContours,uContourExtra;
`;
const pathSteering=`
vec2 steer(vec2 point,vec2 dir){
 if(uContours.x<.5)return dir;
 vec2 uvp=point/vec2(uAspect,1);
 vec2 guv=((uvp+.1)/1.2*(uGuideSize-1.)+.5)/uGuideSize;
 vec4 guide=textureLod(uGuide,guv,0.),actor=textureLod(uBoundary,guv,0.);
 vec2 tangent=guide.xy;if(dot(tangent,dir)<0.)tangent=-tangent;
 vec3 sampledSurface=textureLod(uGuideSurface,guv,0.).xyz;vec2 surface=sampledSurface.xy;
 float certainty=sampledSurface.z;if(dot(surface,dir)<0.)surface=-surface;
 vec2 base=mix(dir,surface,uContours.w*(1.-uStraighten)*certainty);
 float w=clamp(1.-guide.z/max(.0001,uContours.z),0.,1.);w=w*w*uContours.y*(1.-uStraighten);
 vec2 guided=mix(base,tangent,w);
 float repel=clamp(1.-actor.z/max(.0001,uContourExtra.x),0.,1.)*uContourExtra.y;
 guided+=actor.xy*repel;return length(guided)>1e-8?normalize(guided):dir;
}

vec2 pathAt(float distance,vec4 shape,vec4 style,vec4 source){
 vec2 dir=direction(style.x);vec2 p=shape.xy,current=dir*sign(distance);float stepSize=abs(distance)/6.;
 for(int j=0;j<6;j++){current=steer(p,current);p+=current*stepSize;}
 return mix(p,shape.xy+direction(style.z)*distance,source.w);
}`;
export const pathFragment=common+pathUniforms+pathSteering+`
out vec4 outColor;
void main(){ivec2 pixel=ivec2(gl_FragCoord.xy);int point=pixel.y/int(uStateSize.y);ivec2 tc=ivec2(pixel.x,pixel.y%int(uStateSize.y));
 vec4 shape=texelFetch(uState0,tc,0),style=texelFetch(uState1,tc,0),source=texelFetch(uState3,tc,0),extra=texelFetch(uState2,tc,0);
 if(extra.a<.5){outColor=vec4(0);return;}
 float distance=(float(point)/(uPathPoints-1.)-.5)*shape.z;
 outColor=vec4(pathAt(distance,shape,style,source)+extra.xy,extra.a,0);
}`;
export const pathFrameFragment=common+pathUniforms+`
uniform sampler2D uCurvePositions;out vec4 outColor;
vec2 at(ivec2 tc,int point){return texelFetch(uCurvePositions,ivec2(tc.x,tc.y+point*int(uStateSize.y)),0).xy;}
void main(){ivec2 pixel=ivec2(gl_FragCoord.xy);int point=pixel.y/int(uStateSize.y),last=int(uPathPoints)-1;ivec2 tc=ivec2(pixel.x,pixel.y%int(uStateSize.y));
 vec2 p=at(tc,point),before=at(tc,max(0,point-1)),after=at(tc,min(last,point+1));
 vec2 t=vec2(0);if(point>0&&length(p-before)>1e-8)t+=normalize(p-before);if(point<last&&length(after-p)>1e-8)t+=normalize(after-p);if(length(t)>1e-8)t=normalize(t);else t=vec2(0,1);
 float total=0.,arc=0.;vec2 prev=at(tc,0);for(int j=1;j<32;j++){if(j>last)break;vec2 next=at(tc,j);float length=distance(prev,next);total+=length;if(j<=point)arc+=length;prev=next;}

 outColor=vec4(p,atan(t.x,t.y),total>1e-8?arc/total:0.);
}`;
export const strokeVertex=common+`
invariant gl_Position;
flat out float vWinner;
in vec3 position;in vec2 uv;in float aIndex;
uniform sampler2D uState0,uState1,uState2,uState3,uSeedStyle,uColor,uPath;
uniform mat3 uHashRotation;uniform vec3 uHashCamera;uniform mat4 uNativeView;
uniform vec2 uStateSize,uProjection,uJitter,uCoverageSize,uNativeClip;uniform float uAspect,uLayer,uCoveragePass,uPathPoints,uCoverageMode,uCoverageSpacing,uCoveragePassIndex,uOriginal,uNativeNear;
#ifdef COVERAGE_GEOMETRY
flat out vec2 vTriangle0,vTriangle1,vTriangle2;flat out float vStrokeID;
vec2 corner(ivec2 tc,vec2 uv,float width){int point=int(round(uv.y*(uPathPoints-1.)));vec4 path=texelFetch(uPath,ivec2(tc.x,tc.y+point*int(uStateSize.y)),0);vec2 t=direction(path.z);return path.xy+vec2(t.y,-t.x)*(uv.x-.5)*width;}
#endif
out vec3 vPosition,vAnchorPosition;out vec2 vBrushUV,vScreenUV;out vec3 vColor;out float vOpacity;out float vTile;out vec2 vAnchor;out vec3 vRandom;flat out float vNativeThreshold;
void main(){
 ivec2 tc=ivec2(int(aIndex)%int(uStateSize.x),int(aIndex)/int(uStateSize.x));vec4 shape=texelFetch(uState0,tc,0),style=texelFetch(uState1,tc,0),extra=texelFetch(uState2,tc,0),source=texelFetch(uState3,tc,0);
 int point=int(round(uv.y*(uPathPoints-1.)));vec4 path=texelFetch(uPath,ivec2(tc.x,tc.y+point*int(uStateSize.y)),0);
 vBrushUV=vec2(path.w,uv.x);vColor=textureLod(uColor,source.xy,0.).rgb;vOpacity=style.w;vTile=0.;vAnchor=source.xy;vNativeThreshold=extra.y;
 vRandom=uCoveragePass>.5?bstyle(uint(source.z)):texelFetch(uSeedStyle,tc,0).rgb;
 if(extra.a<.5||shape.z<=0.){gl_Position=vec4(3,3,3,1);return;}
 vec2 tangent=direction(path.z),cross=vec2(tangent.y,-tangent.x);vec2 p=path.xy+cross*(uv.x-.5)*shape.w;

 #ifdef COVERAGE_GEOMETRY
 int triangle=gl_VertexID/3,stripe=(triangle%8)/2,row=triangle/8;bool odd=(triangle%2)==1;
 vec2 a=vec2(float(stripe)/4.,float(row)/(uPathPoints-1.)),b=a+vec2(.25,0),c=a+vec2(.25,1./(uPathPoints-1.)),d=a+vec2(0,1./(uPathPoints-1.));
 vTriangle0=corner(tc,a,shape.w);vTriangle1=corner(tc,odd?c:b,shape.w);vTriangle2=corner(tc,odd?d:c,shape.w);vStrokeID=source.z;
 #endif
 vWinner=aIndex+uLayer*1000000.;vec2 ndc=p/vec2(uAspect,1)*2.-1.;float physicalDepth=style.y;
 if(uOriginal>.5){if(extra.x<.5)vBrushUV=vec2(1.-path.w,1.-uv.x);physicalDepth+=mix(vBrushUV.x,1.-vBrushUV.x,source.w)*.00001;}
 vPosition=vec3(ndc/uProjection*physicalDepth,-physicalDepth);
 // Original ribbons are stored as float world positions before rendering.
 // At the demo's large world coordinates, that rounding affects the ordering
 // of the very closely spaced paint planes. Keep the same coordinate path.
 if(uOriginal>.5){vec3 world=uHashCamera+uHashRotation*vPosition;vPosition=(uNativeView*vec4(world,1.)).xyz;physicalDepth=-vPosition.z;ndc=vPosition.xy/physicalDepth*uProjection;}
 vScreenUV=ndc*.5+.5;float sourceDepth=extra.w-.5;vAnchorPosition=vec3((source.xy*2.-1.)/uProjection*sourceDepth,-sourceDepth);
 if(uCoverageMode>.5){vec2 coverageNdc=(p/uCoverageSpacing-vec2(.37,.61)*uCoveragePassIndex+.5)/uCoverageSize*2.-1.;gl_Position=vec4(coverageNdc,extra.z*.2,1.);}else if(uOriginal>.5){float z=-uNativeClip.x+uNativeClip.y/physicalDepth;gl_Position=vec4((ndc+uJitter)*physicalDepth,z*physicalDepth,physicalDepth);}else gl_Position=vec4(ndc+uJitter,style.y,1.);
}`;

/** Identical oil coverage, without pigment/normal calculations. The depth pass
 * allows expensive pigment shading to run only on visible ribbon fragments. */
export const oilDepthFragment=common+`
in vec2 vBrushUV;in vec3 vRandom,vPosition,vAnchorPosition;in float vOpacity;flat in float vWinner,vNativeThreshold;
uniform sampler2D uBrush;uniform float uContrast,uFirmness,uAlphaSample,uAlphaOffset,uLayer;uniform mat3 uHashRotation;uniform vec3 uHashCamera;
layout(location=0)out vec4 winner;layout(location=1)out vec4 anchor;layout(location=2)out vec4 random;layout(location=3)out vec4 derivatives;
// Hashed Alpha Testing, EEVEE 5.2 transparency shader (Blender Authors,
// GPL-2.0-or-later). Its world-space thresholds are correlated across nearby
// ribbons; independent per-stroke random thresholds change overlap coverage.
float alphaHash(vec2 a){return fract(1e4*sin(17.*a.x+.1*a.y)*(.1+abs(sin(13.*a.y+a.x))));}
float alphaHash3(vec3 a){return alphaHash(vec2(alphaHash(a.xy),a.z));}
float nativeAlphaThreshold(vec3 p){float derivative=max(length(dFdx(p)),length(dFdy(p)));float scale=1./max(1e-12,.1*derivative),logScale=log2(scale),fac=fract(logScale);vec2 scales=exp2(vec2(floor(logScale),ceil(logScale)));float x=mix(alphaHash3(floor(scales.x*p)),alphaHash3(floor(scales.y*p)),fac);float a=min(fac,1.-fac),one=1.-a,threshold=x;if(a>1e-6){float denom=1./(2.*a*one);threshold=x<one?(x<a?x*x*denom:(x-.5*a)/one):1.-(1.-x)*(1.-x)*denom;}return clamp(fract(threshold+uAlphaOffset),1e-6,1.);}
void main(){float index=mod((floor(dot(vRandom,vec3(1./3.))*37.)/36.)*36.,36.);vec2 tile=vec2(floor(mod(index,5.994)),5.-floor(index/6.));vec2 atlas=(vBrushUV+tile)/6.;
vec2 dx=dFdx(vBrushUV),dy=dFdy(vBrushUV);float depth=-vPosition.z,depthDx=dFdx(depth),depthDy=dFdy(depth);
float green=textureGrad(uBrush,atlas,dFdx(atlas)*(2./3.),dFdy(atlas)*(2./3.)).g;
float low=.99*clamp((uContrast-.5)/.5,0.,1.),high=.01+.99*clamp(uContrast/.5,0.,1.);float mask=clamp((green-low)/max(.00001,high-low),0.,1.);
float alpha=mix(mask,smoothstep(.16,.20,mask),uFirmness)*vOpacity;
float threshold=nativeAlphaThreshold(uHashCamera+uHashRotation*vPosition);if(1.-alpha>threshold)discard;
winner=vec4((uLayer+.1*clamp(vNativeThreshold,0.,1.))*(gl_FrontFacing?1.:-1.),vBrushUV,depthDx);anchor=vec4(vAnchorPosition,depth);random=vec4(vRandom,depthDy);derivatives=vec4(dx,dy);}`;

// Keep derivatives from the rasterized ribbon, rather than differentiating
// across unrelated winning strokes during the fullscreen shading pass.
export const originalResolveFragment=common+`precision highp usampler2D;precision highp isampler2D;`+BVHShaderGLSL.common_functions+BVHShaderGLSL.bvh_struct_definitions+BVHShaderGLSL.bvh_ray_functions+`
uniform BVH uTransmissionBVH;uniform float uUseTransmission;
in vec2 vUv;uniform sampler2D uNative0,uNative1,uNative2,uNative3,uColor,uNativeCanvasMap;
uniform vec2 uProjection,uJitter,uResolution;uniform vec4 uNativeVariation[4],uNativeAppearance[4];
vec2 nativeDx,nativeDy;vec3 nativePositionDx,nativePositionDy;float nativeFront,nativeThreshold,nativeCanvasStrength,nativeCanvasScale;
float nativeHeight(float brush,float bump,vec2 window){float a=brush*bump*(1.-nativeThreshold);if(nativeCanvasStrength<=0.)return a;vec2 uv=(window*vec2(1.,uResolution.y/uResolution.x)+1.)*nativeCanvasScale;float canvas=dot(textureLod(uNativeCanvasMap,uv,0.).rgb,vec3(.2126,.7152,.0722));float b=canvas*bump*nativeCanvasStrength,k=bump*nativeCanvasStrength;if(k<=0.)return max(a,b);float h=max(k-abs(a-b),0.)/k;return max(a,b)+h*h*h*k/6.;}
// Native strokes have Back Plane=0 and material IOR=1000. Trace finite
// refraction against unpainted source geometry at nominal EEVEE packed IOR=510;
// retain the source-anchor projection when the ray misses. This does not yet
// reproduce EEVEE stochastic IOR packing, thickness-aware screen tracing or
// denoising. The animated Sphere contributes only to transmission color;
// anchors, scattering and stroke geometry remain source-only.
vec3 nativePigment(vec3 p,vec3 anchor,int layer){
 vec2 uv=anchor.xy/max(.000001,-anchor.z)*uProjection*.5+.5;
 if(uUseTransmission>.5){
  // Finite refraction against the original unpainted source geometry.
  vec3 N=normalize(p-anchor),I=normalize(p);vec3 D=refract(I,N,1./510.);
  uvec4 indices=uvec4(0);vec3 normal=vec3(0),bary=vec3(0);float side=0.,distance=1e20;
  if(bvhIntersectFirstHit(uTransmissionBVH,p+D*.00001,D,indices,normal,bary,side,distance)){
   vec3 hit=p+D*(distance+.00001);uv=hit.xy/max(.000001,-hit.z)*uProjection*.5+.5;
  }
 }
 return textureLod(uColor,clamp(uv,0.,1.),0.).rgb;
}
`+oilSurface.replace('uniform sampler2D uBrush;uniform float uContrast,uFirmness,uDebug,uAlphaSample;','uniform sampler2D uBrush;float uContrast,uFirmness;uniform float uDebug,uAlphaSample;').replace('vec2 dx=dFdx(atlas),dy=dFdy(atlas);','vec2 dx=nativeDx/6.,dy=nativeDy/6.;').replaceAll('dFdx(P)','nativePositionDx').replaceAll('dFdy(P)','nativePositionDy').replace('(gl_FrontFacing?1.:-1.)','nativeFront').replace('hsv.x*(1.+brushUV.x)','hsv.x*(1.+smoothstep(0.,1.,brushUV.x))').replace('float height=tex.r*hsv.a;','float height=nativeHeight(tex.r,hsv.a,vUv);').replace('vec2 dh=vec2(textureGrad(uBrush,atlas+dx*.1,dx*(2./3.),dy*(2./3.)).r,textureGrad(uBrush,atlas+dy*.1,dx*(2./3.),dy*(2./3.)).r)*hsv.a-height;','vec2 dh=vec2(nativeHeight(textureGrad(uBrush,atlas+dx*.1,dx*(2./3.),dy*(2./3.)).r,hsv.a,vUv+vec2(.1/uResolution.x,0)),nativeHeight(textureGrad(uBrush,atlas+dy*.1,dx*(2./3.),dy*(2./3.)).r,hsv.a,vUv+vec2(0,.1/uResolution.y)))-height;')+`
out vec4 color;
void main(){ivec2 tc=ivec2(gl_FragCoord.xy);vec4 hit=texelFetch(uNative0,tc,0);if(abs(hit.r)<1.)discard;
int layer=clamp(int(floor(abs(hit.r)))-1,0,3);nativeFront=sign(hit.r);nativeThreshold=clamp(fract(abs(hit.r))*10.,0.,1.);nativeCanvasStrength=uNativeAppearance[layer].z;nativeCanvasScale=uNativeAppearance[layer].w;vec4 a=texelFetch(uNative1,tc,0),r=texelFetch(uNative2,tc,0),d=texelFetch(uNative3,tc,0);
vec2 ndc=vUv*2.-1.-uJitter,ray=ndc/uProjection;vec3 p=vec3(ray*a.w,-a.w);
nativeDx=d.xy;nativeDy=d.zw;nativePositionDx=vec3(vec2(2./uResolution.x/uProjection.x*a.w,0)+ray*hit.w,-hit.w);nativePositionDy=vec3(vec2(0,2./uResolution.y/uProjection.y*a.w)+ray*r.w,-r.w);
uContrast=uNativeAppearance[layer].x;uFirmness=uNativeAppearance[layer].y;vec2 source=a.xy/max(.000001,-a.z)*uProjection*.5+.5;
color=paintSurface(hit.gb,p,a.xyz,r.rgb,uNativeVariation[layer],1.,nativePigment(p,a.xyz,layer));color.a=1.;}`;

export const strokeFragment = common + oilSurface + `
flat in float vWinner;uniform sampler2D uWinner;uniform float uUseWinner;
in vec2 vBrushUV,vScreenUV;in vec3 vColor,vRandom,vPosition,vAnchorPosition;in float vOpacity,vTile;in vec2 vAnchor;
uniform sampler2D uLabels;uniform float uBump,uCanvas,uPass,uLayer;uniform vec2 uPixel;
uniform vec4 uColorVariation;
out vec4 outColor;
void main(){
 if(uUseWinner>.5&&texelFetch(uWinner,ivec2(gl_FragCoord.xy),0).r!=vWinner)discard;
 float visible=floor(textureLod(uLabels,vScreenUV,0.).r*255.+.5);
 outColor=paintSurface(vBrushUV,vPosition,vAnchorPosition,vRandom,vec4(uColorVariation.xyz,uBump*5.),vOpacity,vColor);
 // The native screen branch keeps complete ribbons. Physical paint depth
 // resolves overlap; source-label clipping would carve a hard model outline.
 float threshold=bfloat(uint(uAlphaSample),uint(gl_FragCoord.x)+uint(gl_FragCoord.y)*16384u);
 if(outColor.a<threshold)discard;outColor.a=1.;
}`;

export const coverageFragment=common+`
in vec2 vBrushUV;in vec3 vRandom;in float vOpacity;flat in vec2 vTriangle0,vTriangle1,vTriangle2;flat in float vStrokeID;
uniform sampler2D uBrush,uPreviousDepth;uniform vec2 uCoverageSize;uniform float uPeelNumber,uContrast,uFirmness,uCoverageSpacing,uCoveragePassIndex;out vec4 outColor;
float signedArea(vec2 a,vec2 b,vec2 c){return .5*((a.x-b.x)*(b.y-c.y)+(a.y-b.y)*(c.x-b.x));}
void main(){
 if(uPeelNumber>.5&&gl_FragCoord.z<=texelFetch(uPreviousDepth,ivec2(gl_FragCoord.xy),0).r+.000002)discard;
 vec2 p=(gl_FragCoord.xy-.5+vec2(.37,.61)*uCoveragePassIndex)*uCoverageSpacing;
 vec3 weights=vec3(signedArea(vTriangle1,vTriangle2,p),signedArea(vTriangle2,vTriangle0,p),signedArea(vTriangle0,vTriangle1,p));weights*=1./((weights.x+weights.y)+weights.z);
 float sampledID=(vStrokeID*weights.x+vStrokeID*weights.y)+vStrokeID*weights.z;
 uint k=floatBitsToUint(sampledID);vec3 random=vec3(float(bhash(k,0u,0u,1u)),float(bhash(k,floatBitsToUint(1.),0u,2u)),float(bhash(k,floatBitsToUint(2.),0u,2u)))/4294967296.;
 float index=floor(dot(random,vec3(1./3.))*36.);vec2 tile=vec2(floor(mod(index,5.994)),5.-floor(index/6.));vec2 atlas=(vBrushUV+tile)/6.;
 float green=textureLod(uBrush,atlas,0.).g;
 float low=.99*clamp((uContrast-.5)/.5,0.,1.),high=.01+.99*clamp(uContrast/.5,0.,1.);
 float mask=clamp((green-low)/max(.00001,high-low),0.,1.);float alpha=mix(mask,smoothstep(.16,.20,mask),uFirmness)*vOpacity;
 outColor=vec4(0,0,0,alpha);
}`;

export const postFragment = (toneMappingChunk: string) =>
  common +
  `
in vec2 vUv;uniform sampler2D uImage;uniform highp sampler3D uDisplayLut;uniform float uLutSize,uUseLut;uniform vec2 uPixel;uniform float uEmboss,uAngle,uAberration,uNoise,uChromaNoise,uApplyAgx;
out vec4 outColor;
${toneMappingChunk}
vec3 lutAt(ivec3 cell){return texelFetch(uDisplayLut,clamp(cell,ivec3(0),ivec3(int(uLutSize)-1)),0).rgb;}
vec3 blenderAgx(vec3 c){
 const mat3 toEGamut=mat3(.5593711333,.0762207055,.0655267118,.3047833466,.7879717701,.1645467546,.1358455605,.1358074662,.7699265017);
 vec3 p=clamp((log2(max(toEGamut*c,vec3(1e-20)))+12.47393)/24.9999988117,0.,1.)*(uLutSize-1.);
 ivec3 i=ivec3(floor(p));vec3 f=p-vec3(i),a=lutAt(i),b=lutAt(i+ivec3(1));vec3 result;
 if(f.x>=f.y){
  if(f.y>=f.z){vec3 c1=lutAt(i+ivec3(1,0,0)),c2=lutAt(i+ivec3(1,1,0));result=a+(c1-a)*f.x+(c2-c1)*f.y+(b-c2)*f.z;}
  else if(f.x>=f.z){vec3 c1=lutAt(i+ivec3(1,0,0)),c2=lutAt(i+ivec3(1,0,1));result=a+(c1-a)*f.x+(c2-c1)*f.z+(b-c2)*f.y;}
  else{vec3 c1=lutAt(i+ivec3(0,0,1)),c2=lutAt(i+ivec3(1,0,1));result=a+(c1-a)*f.z+(c2-c1)*f.x+(b-c2)*f.y;}
 }else{
  if(f.x>=f.z){vec3 c1=lutAt(i+ivec3(0,1,0)),c2=lutAt(i+ivec3(1,1,0));result=a+(c1-a)*f.y+(c2-c1)*f.x+(b-c2)*f.z;}
  else if(f.y>=f.z){vec3 c1=lutAt(i+ivec3(0,1,0)),c2=lutAt(i+ivec3(0,1,1));result=a+(c1-a)*f.y+(c2-c1)*f.z+(b-c2)*f.x;}
  else{vec3 c1=lutAt(i+ivec3(0,0,1)),c2=lutAt(i+ivec3(0,1,1));result=a+(c1-a)*f.z+(c2-c1)*f.y+(b-c2)*f.x;}
 }
 return pow(max(result,vec3(0)),vec3(2.4));
}
vec3 sampleImage(vec2 p){return texture(uImage,clamp(p,0.,1.)).rgb;}
vec3 srgb(vec3 c){return mix(12.92*c,1.055*pow(max(c,vec3(0)),vec3(1./2.4))-.055,step(vec3(.0031308),c));}
vec3 embossed(vec2 p){
 vec3 original=sampleImage(p);if(uEmboss<=0.)return original;
 float c=cos(uAngle),s=sin(uAngle);vec3 relief=vec3(0);
 relief+=(sampleImage(p-uPixel*vec2(1,1))-sampleImage(p+uPixel*vec2(1,1)))*(c+s);
 relief+=(sampleImage(p-uPixel*vec2(1,0))-sampleImage(p+uPixel*vec2(1,0)))*(2.*c);
 relief+=(sampleImage(p-uPixel*vec2(1,-1))-sampleImage(p+uPixel*vec2(1,-1)))*(c-s);
 relief+=(sampleImage(p-uPixel*vec2(0,1))-sampleImage(p+uPixel*vec2(0,1)))*(2.*s);
 return max(vec3(0),original+relief*uEmboss);
}
void main(){
 vec3 color=embossed(vUv);
 // Native Scale aberration leaves red fixed, enlarges green by factor*.05,
 // and blue by factor*.1, after embossing. It is not radial red/blue offset.
 if(uAberration>0.){color.g=embossed((vUv-.5)/(1.+uAberration*.05)+.5).g;color.b=embossed((vUv-.5)/(1.+uAberration*.1)+.5).b;}
 if(uNoise>0.||uChromaNoise>0.){
  vec2 p=vUv*vec2(uPixel.y/uPixel.x,1.);uint x=floatBitsToUint(p.x),y=floatBitsToUint(p.y);
  vec3 random=vec3(float(bhash(x,y,0u,2u)),float(bhash(x,y,floatBitsToUint(1.),3u)),float(bhash(x,y,floatBitsToUint(2.),3u)))/4294967296.;
  vec3 hsv=rgb2hsv(max(color,vec3(0)));hsv.x=fract(hsv.x+(dot(random,vec3(1./3.))-.5)*uChromaNoise);
  float overlay=hsv.z<.5?2.*hsv.z*random.x:1.-2.*(1.-hsv.z)*(1.-random.x);hsv.z=mix(hsv.z,overlay,uNoise);color=hsv2rgb(hsv);
 }
 if(uApplyAgx>.5)color=uUseLut>.5?blenderAgx(color):AgXToneMapping(color);
 outColor=vec4(clamp(srgb(color),0.,1.),1);
}`;

// Direct translation of the reachable Eevee branch in Custom Paint Oil Surface.
// Bump differentials follow Blender 5.2 gpu_shader_material_bump.glsl (GPL).
export const nativeOilFragment = common + oilSurface + `
in vec2 vBrushUV;in vec3 vPosition,vAnchorPosition,vRandom;in vec4 vHSV;in float vOpacity;
uniform sampler2D uColor;uniform vec2 uProjection;
out vec4 outColor;
void main(){
 vec2 anchor=vAnchorPosition.xy/(-vAnchorPosition.z)*uProjection*.5+.5;
 vec3 source=textureLod(uColor,anchor,0.).rgb;
 outColor=paintSurface(vBrushUV,vPosition,vAnchorPosition,vRandom,vHSV,vOpacity,source);
 float threshold=bfloat(uint(uAlphaSample),uint(gl_FragCoord.x)+uint(gl_FragCoord.y)*16384u);
 if(outColor.a<threshold)discard;outColor.a=1.;
}`;

