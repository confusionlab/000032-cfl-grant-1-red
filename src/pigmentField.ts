import * as T from 'three';
import type {SequenceFrame} from './sequences';

/** A color sampler only. These objects never enter paint-source geometry,
 * labels, source BVHs, contour guides, or the final underpainting pass. */
export class PigmentField {
 readonly target=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType});
 private scene=new T.Scene();private depth=new T.MeshBasicMaterial({colorWrite:false,side:T.DoubleSide});
 private occluders=new T.Group();private geometry:T.BufferGeometry|null=null;
 enabled=true;
 set(frame:SequenceFrame,positions:Float32Array|null){
  for(const child of [...this.occluders.children]){(child as T.Mesh).material instanceof T.Material&&((child as T.Mesh).material as T.Material).dispose();this.occluders.remove(child);}
  this.geometry?.dispose();this.geometry=null;
  if(!positions||positions.length%9||!frame.colorOccluders?.length)return;
  for(const p of positions)if(!Number.isFinite(p))throw new Error('Invalid pigment occluder geometry.');
  this.geometry=new T.BufferGeometry();this.geometry.setAttribute('position',new T.BufferAttribute(positions,3));
  for(const o of frame.colorOccluders){if(!o.enabled)continue;const mesh=new T.Mesh(this.geometry,new T.MeshBasicMaterial({color:new T.Color().fromArray(o.color),side:T.DoubleSide}));mesh.matrixAutoUpdate=false;mesh.matrix.fromArray(o.matrixWorld);mesh.frustumCulled=false;this.occluders.add(mesh);}
 }
 render(renderer:T.WebGLRenderer,camera:T.Camera,source:T.Texture,meshes:Iterable<T.Mesh>,copy:(source:T.Texture,target:T.WebGLRenderTarget)=>void){
  if(!this.enabled||!this.occluders.children.length)return source;
  const size=renderer.getSize(new T.Vector2());this.target.setSize(size.x,size.y);copy(source,this.target);
  this.scene.clear();for(const mesh of meshes){const proxy=new T.Mesh(mesh.geometry,this.depth);proxy.matrixAutoUpdate=false;proxy.matrix.copy(mesh.matrixWorld);proxy.frustumCulled=false;this.scene.add(proxy);}
  renderer.setRenderTarget(this.target);renderer.autoClear=false;renderer.clearDepth();renderer.render(this.scene,camera);
  this.scene.clear();this.scene.add(this.occluders);renderer.render(this.scene,camera);renderer.autoClear=true;return this.target.texture;
 }
 dispose(){this.geometry?.dispose();for(const o of this.occluders.children)((o as T.Mesh).material as T.Material).dispose();this.depth.dispose();this.target.dispose();}
}
