import * as T from 'three';
import {MeshBVH,MeshBVHUniformStruct,StaticGeometryGenerator,CENTER} from 'three-mesh-bvh';
import type {Shot} from './model';
function pack(data:Float32Array){const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.BufferAttribute(data,3));const bvh=new MeshBVH(geometry,{strategy:CENTER,targetLeafSize:8});const uniform=new MeshBVHUniformStruct();uniform.updateFrom(bvh);geometry.dispose();return uniform;}
/** Continuous source-triangle queries. No painted geometry or pixels are baked. */
export class SourceSurfaces{
 native=new Map<number,MeshBVHUniformStruct>();live=new Map<number,MeshBVHUniformStruct>();
 nativeAll:MeshBVHUniformStruct|null=null;liveAll:MeshBVHUniformStruct|null=null;
 async load(shot:Shot){
  const arrays=await Promise.all(shot.layers.filter(l=>l.sourceSurface).map(async l=>{const data=new Float32Array(await (await fetch('/shot/'+l.sourceSurface)).arrayBuffer());this.native.set(l.id,pack(data));return l.id===1?new Float32Array():data;}));
  if(arrays.length)this.nativeAll=pack(join(arrays));
 }
 updateLive(roles:Map<T.Mesh,number>,camera:T.Camera,aspect:number){
  const active=new Set(roles.values());for(const [role,uniform] of this.live)if(!active.has(role)){uniform.dispose();this.live.delete(role);}
  camera.updateMatrixWorld();const arrays:Float32Array[]=[];
  for(const role of new Set(roles.values())){
   if(role===1)continue;
   const meshes=[...roles].filter(([m,r])=>r===role&&m.visible).map(([m])=>m);if(!meshes.length)continue;
   const generator=new StaticGeometryGenerator(meshes);generator.attributes=['position'];generator.useGroups=false;generator.applyWorldTransforms=true;
   const geometry=generator.generate();geometry.applyMatrix4(camera.matrixWorldInverse);
   const p=geometry.getAttribute('position'),v=new T.Vector3();
   for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);const depth=Math.max(1e-5,-v.z);v.applyMatrix4(camera.projectionMatrix);p.setXYZ(i,(v.x*.5+.5)*aspect,v.y*.5+.5,1/depth);}
   const expanded=geometry.index?geometry.toNonIndexed():geometry;const data=new Float32Array(expanded.getAttribute('position').array);arrays.push(data);
   this.live.get(role)?.dispose();this.live.set(role,pack(data));if(expanded!==geometry)expanded.dispose();geometry.dispose();
  }
  this.liveAll?.dispose();this.liveAll=arrays.length?pack(join(arrays)):null;
 }
 get(role:number,native:boolean){const all=native?this.nativeAll:this.liveAll;return {all,own:(native?this.native:this.live).get(role)??all};}
 dispose(){for(const v of [...this.native.values(),...this.live.values()])v.dispose();this.nativeAll?.dispose();this.liveAll?.dispose();}
}
function join(arrays:Float32Array[]){const data=new Float32Array(arrays.reduce((n,a)=>n+a.length,0));let offset=0;for(const a of arrays){data.set(a,offset);offset+=a.length;}return data;}
