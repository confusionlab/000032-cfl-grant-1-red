import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {buildEditPreview,editFrame} from '../src/simple-edit.ts';
const matrix=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const profile={id:'original',label:'Original',fps:12,resolution:[3840,1600],frames:[],paintLayers:[]};
const shot=(frame,range,id='a')=>({id:'s'+id,scene:'Opening',cameraName:'Camera',frameRange:range,frame,fps:30,resolution:[3840,1600],geometry:'a.bin',lighting:'a.exr',parts:[],camera:{matrixWorld:matrix,projection:matrix},settings:{},parameterMark:{markId:'mark-'+id.repeat(20),anchorIds:['f'.repeat(20)],frame:range[0],frameRange:range,interpolation:'CONSTANT',anchors:[]}});
const clip={name:'Opening trimmed',scene:'Opening',start:52,endExclusive:107,frameStart:7,sourceStart:0,channel:3,mute:false};
const review=()=>({schema:'custom-paint-camera-review/1',source:'snapshot',editInfo:{name:'00_EDIT',fps:12,frameRange:[1,200]},edit:[clip],shots:[shot(55,[0,79]),shot(90,[80,140],'b')]});
test('trimmed scene clips map cuts and stills in edit frames without scaling by scene FPS',()=>{
  const r=buildEditPreview(review(),profile),edit=r.manifest.shots[0];
  assert.equal(editFrame(clip,45),52);
  assert.equal(edit.fps,12);
  assert.equal(edit.previewOnly,true);
  assert.deepEqual(edit.frameRange,[52,106]);
  assert.deepEqual(edit.frames.map(f=>f.frame),[62,97]);
  assert.deepEqual(r.marks.get('simple-edit').map(m=>m.cut),[52,87]);
  assert.equal(r.manifest.shots[1].fps,30);
  assert.deepEqual(r.manifest.shots[1].frames.map(f=>f.frame),[55,90]);
});
test('source IDs follow retimed clips and unused scenes stay separate from the edit',()=>{
  const a=review();a.shots.push({...shot(10,[0,20],'c'),scene:'Dance'});
  const first=buildEditPreview(a,profile);
  a.edit=[{...clip,start:152,endExclusive:207,frameStart:107}];
  const second=buildEditPreview(a,profile);
  assert.deepEqual(second.marks.get('simple-edit').map(m=>m.source.parameterMark.markId),first.marks.get('simple-edit').map(m=>m.source.parameterMark.markId));
  assert.equal(second.marks.get('simple-edit')[1].cut,187);
  assert.equal(second.manifest.shots.length,3);
  assert.equal(second.manifest.shots[0].frames.length,2);
});
test('stale trimmed samples, missing scenes, overlaps and unsupported overrides fail clearly',()=>{
  const stale=review();stale.shots[1].frame=120;assert.throws(()=>buildEditPreview(stale,profile),/trimmed clip/);
  const missing=review();missing.shots.pop();assert.throws(()=>buildEditPreview(missing,profile),/Missing camera/);
  const overlap=review();overlap.edit.push({...clip,name:'duplicate'});assert.throws(()=>buildEditPreview(overlap,profile),/Overlapping/);
  const override=review();override.edit=[{...clip,cameraOverride:'Other'}];assert.throws(()=>buildEditPreview(override,profile),/overrides/);
});
test('private Simple Blender edit has every source mark and preview inside its used clip', {skip:!fs.existsSync('public/camera-review/review.json')},()=>{
  const source=JSON.parse(fs.readFileSync('public/camera-review/review.json','utf8'));
  const r=buildEditPreview(source,profile);
  assert.equal(r.manifest.shots.length,new Set(source.shots.map(s=>s.scene)).size+1);
  assert.ok(r.marks.get('simple-edit').length>=r.clips.length);
  for(const m of r.marks.get('simple-edit')){
    assert.ok(m.sample>=m.cut&&m.sample<=m.range[1]);
    assert.ok(m.cut>=m.clip.start&&m.range[1]<m.clip.endExclusive);
  }
});
