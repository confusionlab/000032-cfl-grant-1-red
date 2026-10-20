// Blender 5.2 Jenkins hash, 48-bit RNG and random face sampling, translated from
// BLI_noise.cc, BLI_rand.hh and node_geo_distribute_points_on_faces.cc.
// Copyright Blender Authors. SPDX-License-Identifier: GPL-2.0-or-later
const f=Math.fround;
const rotate=(x:number,k:number)=>(x<<k)|(x>>>(32-k));
const word=new Float32Array(1),bits=new Uint32Array(word.buffer);
export function floatBits(x:number){word[0]=x;return bits[0];}
export function blenderHash(...keys:number[]){
 let a=(0xdeadbeef+(keys.length<<2)+13)>>>0,b=a,c=a;
 a=(a+(keys[0]??0))>>>0;b=(b+(keys[1]??0))>>>0;c=(c+(keys[2]??0))>>>0;
 c=((c^b)-rotate(b,14))>>>0;a=((a^c)-rotate(c,11))>>>0;b=((b^a)-rotate(a,25))>>>0;
 c=((c^b)-rotate(b,16))>>>0;a=((a^c)-rotate(c,4))>>>0;b=((b^a)-rotate(a,14))>>>0;c=((c^b)-rotate(b,24))>>>0;
 return c;
}
const hashFloat=(...keys:number[])=>f(f(blenderHash(...keys))/4294967296);
export function strokeRandom(id:number,seed:number){
 const k=floatBits(f(id|0));
 return {shape:[11,23,37,43].map(channel=>hashFloat((seed+channel)|0,id)),
  style:[hashFloat(k),hashFloat(k,floatBits(1)),hashFloat(k,floatBits(2)),hashFloat(0,id)]};
}
/** Native node random values use the original integer ID, unlike White Noise
 * which first converts that ID to float. Keep both contracts separate. */
export function ribbonRandom(id:number){return [hashFloat(1,id),hashFloat(2,id),hashFloat(id,0)];}
class BlenderRng{
 private state:bigint;
 constructor(seed:number){this.state=(BigInt(seed>>>0)<<16n)|0x330en;}
 next(){this.state=(this.state*0x5deece66dn+11n)&0xffffffffffffn;return f(f(Number(this.state>>17n))/2147483648);}
}
export interface ScreenSeed{x:number;y:number;id:number;depth?:number;role?:number;}
export interface SourceSeedPart{role:number;sourceLayer?:number;offset:number;vertices:number;}
/** The original face sampler: camera-weighted source surface area, not a
 * uniform camera-plane lattice. Triangle ordinals are source-mesh indices. */
export function sourceMeshSeeds(data:Float32Array,triangles:Uint32Array,parts:SourceSeedPart[],sourceLayer:number,density:number,seed:number,cameraWorld:ArrayLike<number>,view:ArrayLike<number>,projection:ArrayLike<number>,limit=1000000,selection?:Uint8Array):ScreenSeed[]{
 const points:ScreenSeed[]=[],cx=cameraWorld[12],cy=cameraWorld[13],cz=cameraWorld[14],distributionSeed=Math.imul(seed,5383843),padding=sourceLayer===1?.1:0;
 const weight=(i:number)=>{if(selection&&!selection[i/6])return 0;const x=f(cx-data[i]),y=f(cy-data[i+1]),z=f(cz-data[i+2]),length=f(Math.sqrt(f(f(f(x*x)+f(y*y))+f(z*z))));const dot=f(f(f(data[i+3]*x)+f(data[i+4]*y))+f(data[i+5]*z));return Math.max(0,f(dot/Math.max(1e-20,f(length**3))));};
 for(const part of parts){if((part.sourceLayer??(part.role===2?2:1))!==sourceLayer)continue;
  for(let vertex=part.offset;vertex<part.offset+part.vertices;vertex+=3){const a0=vertex*6,b0=a0+6,c0=a0+12,ax=f(data[b0]-data[a0]),ay=f(data[b0+1]-data[a0+1]),az=f(data[b0+2]-data[a0+2]),bx=f(data[c0]-data[a0]),by=f(data[c0+1]-data[a0+1]),bz=f(data[c0+2]-data[a0+2]);
   const nx=f(f(ay*bz)-f(az*by)),ny=f(f(az*bx)-f(ax*bz)),nz=f(f(ax*by)-f(ay*bx)),area=f(.5*f(Math.sqrt(f(f(f(nx*nx)+f(ny*ny))+f(nz*nz))))),average=f(f(f(weight(a0)+weight(b0))+weight(c0))/3),expected=f(area*f(average*f(density)));
   if(expected<=0)continue;const tri=triangles[vertex/3],rng=new BlenderRng(blenderHash(tri,distributionSeed)),whole=Math.floor(expected),count=whole+(f(expected-whole)>rng.next()?1:0);
   for(let j=0;j<Math.min(count,limit);j++){let a=rng.next(),b=rng.next();if(f(a+b)>1){a=f(1-a);b=f(1-b);}const c=f(f(1-a)-b);const xyz=[0,1,2].map(k=>f(f(f(data[a0+k]*a)+f(data[b0+k]*b))+f(data[c0+k]*c)));
    const vx=view[0]*xyz[0]+view[4]*xyz[1]+view[8]*xyz[2]+view[12],vy=view[1]*xyz[0]+view[5]*xyz[1]+view[9]*xyz[2]+view[13],vz=view[2]*xyz[0]+view[6]*xyz[1]+view[10]*xyz[2]+view[14];if(vz>=-.001)continue;
    const w=projection[3]*vx+projection[7]*vy+projection[11]*vz+projection[15],x=(projection[0]*vx+projection[4]*vy+projection[8]*vz+projection[12])/w*.5+.5,y=(projection[1]*vx+projection[5]*vy+projection[9]*vz+projection[13])/w*.5+.5;
    // With native corner selection, a partially selected triangle may scatter
    // outside the frame. Those strokes can still extend into the image.
    if(!selection&&(x< -padding||x>1+padding||y< -padding||y>1+padding))continue;
    const id=blenderHash(blenderHash(floatBits(a),floatBits(b),floatBits(c)),tri);points.push({x,y,id,depth:-vz,role:part.role});if(points.length>=limit)return points;
   }
  }
 }return points;
}
const cache=new Map<string,ScreenSeed[]>();
export function screenSeeds(aspect:number,width:number,height:number,density:number,seed:number):ScreenSeed[]{
 const key=[aspect,width,height,density,seed].join('/');const old=cache.get(key);if(old)return old;
 const xs=Array.from({length:width},(_,i)=>f(f(-.1+1.2*i/(width-1))*f(aspect)));
 const ys=Array.from({length:height},(_,i)=>f(-.1+1.2*i/(height-1)));
 const points:ScreenSeed[]=[];const distributionSeed=Math.imul(seed,5383843);
 let tri=0;
 for(let y=0;y<height-1;y++)for(let x=0;x<width-1;x++)for(let half=0;half<2;half++,tri++){
  const vx=half===0?[xs[x],xs[x+1],xs[x+1]]:[xs[x],xs[x+1],xs[x]];
  const vy=half===0?[ys[y],ys[y],ys[y+1]]:[ys[y],ys[y+1],ys[y+1]];
  const area=f(f(f(xs[x+1]-xs[x])*f(ys[y+1]-ys[y]))*.5),expected=f(area*f(density));
  const rng=new BlenderRng(blenderHash(tri,distributionSeed));
  const count=Math.floor(expected)+(f(expected-Math.floor(expected))>rng.next()?1:0);
  for(let j=0;j<count;j++){
   let a=rng.next(),b=rng.next();if(f(a+b)>1){a=f(1-a);b=f(1-b);}const c=f(f(1-a)-b);
   const px=f(f(f(vx[0]*a)+f(vx[1]*b))+f(vx[2]*c)),py=f(f(f(vy[0]*a)+f(vy[1]*b))+f(vy[2]*c));
   const id=blenderHash(blenderHash(floatBits(a),floatBits(b),floatBits(c)),tri);
   points.push({x:px/aspect,y:py,id});
  }
 }
 if(cache.size>12)cache.delete(cache.keys().next().value!);cache.set(key,points);return points;
}
