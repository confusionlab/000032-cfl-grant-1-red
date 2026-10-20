import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {screenSeeds,strokeRandom,ribbonRandom,sourceMeshSeeds} from '../src/blenderRandom.ts';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/blender-seeds.json',import.meta.url)));
test('matches independently evaluated Blender 5.2 face distribution and random attributes',()=>{
 const points=screenSeeds(fixture.aspect,fixture.width,fixture.height,fixture.density,fixture.seed);
 assert.equal(points.length,fixture.count);
 fixture.samples.forEach((native,i)=>{
  const point=points[i];assert.equal(point.id,native.id);assert.ok(Math.abs(point.x-native.x)<1e-7);assert.ok(Math.abs(point.y-native.y)<1e-7);
  const values=strokeRandom(point.id,fixture.seed);
  native.shape.forEach((v,j)=>assert.equal(values.shape[j],v));native.style.forEach((v,j)=>assert.equal(values.style[j],v));
 });
});
test('native ribbon depth and reversal preserve integer IDs and node hash ordering',()=>{
 const rows=JSON.parse(readFileSync(new URL('./fixtures/native-ribbon-random.json',import.meta.url)));
 for(const row of rows){const [depth,uv,reverse]=ribbonRandom(row.id);assert.equal(depth,row.depth);assert.equal(uv,row.uv);assert.equal(reverse<.5,row.reverse);assert.equal(strokeRandom(row.id,0).style[3],row.width);}
});
test('camera-weighted model-surface seeds match independent Blender node evaluation',()=>{
 const fixture=JSON.parse(readFileSync(new URL('./fixtures/native-surface-seeds.json',import.meta.url)));const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],projection=[1,0,0,0,0,1,0,0,0,0,-1,-1,0,0,-.2,0];
 const args=[new Float32Array(fixture.vertices),new Uint32Array([0]),[{role:2,sourceLayer:2,offset:0,vertices:3}],2,fixture.density,fixture.seed,identity,identity,projection];const points=sourceMeshSeeds(...args);assert.equal(points.length,fixture.samples.length);
 points.forEach((p,i)=>{const native=fixture.samples[i];assert.equal(p.id,native.id);assert.ok(Math.abs((p.x*2-1)*p.depth-native.position[0])<2e-7);assert.ok(Math.abs((p.y*2-1)*p.depth-native.position[1])<2e-7);assert.equal(-p.depth,native.position[2]);});assert.equal(sourceMeshSeeds(...args,10).length,10);
 const selected=sourceMeshSeeds(...args,1000000,new Uint8Array(fixture.selection));assert.deepEqual(selected.map(p=>p.id),fixture.selectedSamples.map(p=>p.id));
 const outside=sourceMeshSeeds(new Float32Array(fixture.overhang.vertices),...args.slice(1),1000000,new Uint8Array(fixture.overhang.selection));assert.deepEqual(outside.map(p=>p.id),fixture.overhang.samples.map(p=>p.id));assert.ok(outside.some(p=>p.x<0||p.x>1),'Native corner selection retains off-frame seeds whose ribbons may extend into view');
});
