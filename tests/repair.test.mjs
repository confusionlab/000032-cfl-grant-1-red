import test from 'node:test';
import assert from 'node:assert/strict';
import {compactGaps} from '../src/repair.ts';
test('empty screen area cannot consume the repair safety budget',()=>{
 const data=new Float32Array(10000*4);for(const i of [2,7000,9999])data.set([i*.01,.4,1,0],i*4);
 const result=compactGaps(data,.005,.01,0,0,.001,3);assert.equal(result.length,3);assert.deepEqual(result.map(p=>p.x).sort((a,b)=>a-b),[Math.fround(.02),70,Math.fround(99.99)]);
});
test('repair cells respect direction and preserve the actual gap centroid',()=>{
 const data=Float32Array.from([.1,.1,1,0,.1,.15,1,0]);
 assert.equal(compactGaps(data,.01,.2,0,0,.001).length,1);
 assert.equal(compactGaps(data,.01,.2,Math.PI/2,0,.001).length,2);
 const one=compactGaps(data,.01,.2,0,0,.001)[0];assert.ok(Math.abs(one.y-.125)<1e-7);
});
test('repair budget is bounded and selection is deterministic',()=>{
 const data=Float32Array.from(Array.from({length:3000},(_,i)=>[i*.01,.4,1,i%2*.1]).flat());
 const a=compactGaps(data,.005,.01,0,0,.001);assert.equal(a.length,2048);assert.deepEqual(a,compactGaps(data,.005,.01,0,0,.001));
});
