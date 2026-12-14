import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from 'three';
import {TransmissionSurface} from '../src/transmissionSurface.ts';

test('transmission transforms source geometry and color-only occluders without changing paint inputs',()=>{
 const source=new Float32Array([-1,-1,0,0,0,1,1,-1,0,0,0,1,0,1,0,0,0,1]),original=source.slice();
 const camera=new T.PerspectiveCamera();camera.position.z=3;camera.updateMatrixWorld();
 const occluder=new Float32Array([0,0,0,1,0,0,0,1,0]),surface=new TransmissionSurface();
 const frame={colorOccluders:[{enabled:true,matrixWorld:new T.Matrix4().makeTranslation(10,0,-1).toArray()}]};
 const vertices=(count)=>Array.from({length:count},(_,i)=>[...surface.uniform.position.image.data.slice(i*4,i*4+3)]);
 surface.set(frame,source,camera,occluder,true);
 assert.deepEqual(vertices(6),[[-1,-1,-3],[1,-1,-3],[0,1,-3],[10,0,-4],[11,0,-4],[10,1,-4]]);
 surface.set(frame,source,camera,occluder,false);
 assert.deepEqual(vertices(3),[[-1,-1,-3],[1,-1,-3],[0,1,-3]]);
 assert.deepEqual(source,original);assert.deepEqual([...occluder],[0,0,0,1,0,0,0,1,0]);
 surface.dispose();surface.empty.dispose();assert.equal(surface.uniform,null);
});
