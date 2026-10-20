import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from 'three';
import {sourceCornerSelection,parseSourceTopology} from '../src/nativeContours.ts';
test('native corner visibility occludes the rear surface, including a background source',()=>{
 const camera=new T.PerspectiveCamera(60,1,.1,100);camera.position.z=3;camera.updateMatrixWorld();
 const triangle=(z,size)=>[-size,-size,z,0,0,1,size,-size,z,0,0,1,0,size,z,0,0,1];
 const source=new Float32Array([...triangle(0,1),...triangle(-1,.2)]);
 const selected=sourceCornerSelection(source,[{role:2,offset:0,vertices:3},{role:1,offset:3,vertices:3}],camera);
 assert.deepEqual([...selected],[1,1,1,0,0,0]);
});
test('source topology rejects truncated or invalid binary data before allocation',()=>{
 assert.throws(()=>parseSourceTopology(new ArrayBuffer(0)));
 assert.throws(()=>parseSourceTopology(new Uint32Array([0x43504d31,2,1,1]).buffer));
 assert.throws(()=>parseSourceTopology(new Uint32Array([0x43504d31,99]).buffer));
 assert.throws(()=>parseSourceTopology(new Uint32Array([0x43504d31,1,1,0xffffffff,1,1,1]).buffer));
});
