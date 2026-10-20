import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync,readFileSync,statSync} from 'node:fs';
import {createHash} from 'node:crypto';
const root=new URL('../public/animation/',import.meta.url),file=new URL('animation.json',root);
test('original demo cache contains contiguous motion, camera and raw geometry', {skip:!existsSync(file)},()=>{
 const d=JSON.parse(readFileSync(file,'utf8'));assert.equal(d.schema,'custom-paint-animation/1');assert.deepEqual(d.shots.map(s=>s.id),['dance','hug']);
 for(const s of d.shots){
  assert.equal(s.fps,6);assert.equal(s.frames.length,s.frameRange[1]-s.frameRange[0]+1);
  let previousHash;const hashes=new Set();
  for(let i=0;i<s.frames.length;i++){
   const f=s.frames[i];assert.equal(f.frame,s.frameRange[0]+i);assert.equal(f.vertexStride,6);
   assert.equal(f.camera.matrixWorld.length,16);assert.equal(f.camera.projection.length,16);assert.ok([...f.camera.matrixWorld,...f.camera.projection].every(Number.isFinite));
   const b=readFileSync(new URL(f.geometry,root));let end=0;
   for(const part of f.parts){assert.equal(part.offset,end);assert.equal(part.vertices%3,0);assert.ok([2,3,4].includes(part.role));end+=part.vertices;}
   assert.equal(b.length,end*6*4);assert.ok(end>0);for(let j=0;j<b.length;j+=4)assert.ok(Number.isFinite(b.readFloatLE(j)));
   const light=readFileSync(new URL(f.lighting,root));assert.equal(light.readUInt32LE(0),20000630);
   hashes.add(createHash('sha256').update(b).digest('hex'));previousHash=b;
  }
  assert.ok(hashes.size>s.frames.length*.8,'actual changing original source motion expected');
 }
});
