import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mainCharacterFrame,isBlackMainCharacter} from '../src/paint-roles.ts';
import {geometryIdentity} from '../src/geometry-cache.ts';
import {buildEditPreview} from '../src/simple-edit.ts';

const matrix=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const frame=()=>({frame:1,geometry:'same.bin',lighting:'same.exr',camera:{matrixWorld:matrix,projection:matrix},sourceDepthRanges:{1:[1,100],2:[5,6]},parts:[
  {name:'SH030_Ending.Red.Control.Red.Body',role:2,offset:0,vertices:3},
  {name:'SH030_Ending.Black.Control.Black.Body',role:3,offset:3,vertices:3},
  {name:'Exit.Crowd.AuthoredLayout',role:3,offset:6,vertices:3},
  {name:'Crowd.Black.Control.Black.Body',role:3,offset:9,vertices:3},
  {name:'Ground',role:1,offset:12,vertices:3},
]});

test('Black joins Red in Main without moving crowd geometry or mutating source metadata',()=>{
  const original=frame(),before=structuredClone(original),main=mainCharacterFrame(original);
  assert.deepEqual(main.parts.map(p=>p.role),[2,2,3,3,1]);
  assert.deepEqual(main.parts.map(({role,...p})=>p),original.parts.map(({role,...p})=>p));
  assert.equal(main.camera,original.camera);assert.equal(main.geometry,original.geometry);assert.equal(main.lighting,original.lighting);
  assert.equal(main.sourceDepthRanges,undefined);assert.deepEqual(original,before);
  assert.equal(mainCharacterFrame(main),main);
  assert.equal(isBlackMainCharacter('Dance.Black.Control.Black.Body'),true);
  assert.equal(isBlackMainCharacter('Black'),false);
});

test('legacy source distribution follows Main and outdated aggregate topology cannot leak crowd contours',()=>{
  const original=frame();original.parts[1].sourceLayer=1;original.sourceTopology='old-environment-topology.bin';
  const main=mainCharacterFrame(original);
  assert.equal(main.parts[1].sourceLayer,2);assert.equal(main.sourceTopology,undefined);
  assert.equal(original.parts[1].sourceLayer,1);assert.equal(original.sourceTopology,'old-environment-topology.bin');
});

test('reassigning Black invalidates old geometry artifacts while already-correct exports retain depth metadata',async()=>{
  const original=frame(),main=mainCharacterFrame(original),input={data:new Float32Array(90),triangles:new Uint32Array(5),topology:[],resolution:[3840,1600]};
  assert.notEqual(await geometryIdentity({...input,frame:original}),await geometryIdentity({...input,frame:main}));
  const corrected={...main,sourceDepthRanges:{1:[1,100],2:[4,8]}};
  assert.equal(mainCharacterFrame(corrected),corrected);
});

test('all private Simple Blender camera inputs separate the two heroes from the crowd', {skip:!fs.existsSync('public/camera-review/review.json')},()=>{
  const original=JSON.parse(fs.readFileSync('public/camera-review/review.json','utf8'));
  const result=buildEditPreview(original,{id:'original',fps:12,resolution:[3840,1600],frames:[],paintLayers:[]});
  let black=0,crowd=0;
  for(const {source} of result.marks.get('simple-edit'))for(const part of source.parts){
    if(isBlackMainCharacter(part.name)){assert.equal(part.role,2);black++;}
    if(/crowd/i.test(part.name)){assert.equal(part.role,3);crowd++;}
  }
  assert.ok(black>0&&crowd>0);
  assert.deepEqual(result.marks.get('simple-edit').map(m=>m.source.parameterMark.cameraId),result.marks.get('simple-edit').map(m=>original.shots.find(s=>s.id===m.source.id).parameterMark.cameraId));
});
