import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync, openSync, readSync, closeSync } from 'node:fs';
import { parseMarkPresets, parametersAtFrame } from '../src/camera-marks.ts';

const root = new URL('../public/camera-review/', import.meta.url), manifest = new URL('review.json', root);
test('floor-free imports omit floor geometry while retaining camera and character inputs', {skip: !existsSync(manifest)}, t => {
  const data=JSON.parse(readFileSync(manifest,'utf8'));
  if(data.importPolicy?.floor!=='excluded/1'){t.skip('Existing private inputs predate floor-free import; refresh to verify integration.');return;}
  assert.ok(Array.isArray(data.importPolicy.excludedObjects));
  for(const shot of data.shots){
    assert.ok(!shot.parts.some(p=>/(?:^|[.:/\\\s_-])(?:ground|floor)(?:[._-]\d+)?$/i.test(p.name??'')));
    assert.ok(shot.parts.some(p=>p.role===2||p.role===3));
    assert.ok(shot.parameterMark.cameraId);
  }
});
test('private camera export links contiguous source marks to matching evaluated inputs', {skip: !existsSync(manifest)}, () => {
  const data = JSON.parse(readFileSync(manifest, 'utf8'));
  const scenes = new Map(), ids = new Set();
  parseMarkPresets({schema:'custom-paint-camera-presets/2', marks:data.shots.map(s => ({markId:s.parameterMark.markId,anchorIds:s.parameterMark.anchorIds,settings:s.settings}))});
  for (const shot of data.shots) {
    assert.ok(!ids.has(shot.parameterMark.markId)); ids.add(shot.parameterMark.markId);
    assert.equal(shot.parameterMark.frame, shot.frameRange[0]);
    assert.deepEqual(shot.parameterMark.frameRange, shot.frameRange);
    assert.equal(shot.parameterMark.interpolation, 'CONSTANT');
    assert.ok(shot.frame >= shot.frameRange[0] && shot.frame <= shot.frameRange[1]);
    for (const field of ['geometry','lighting']) assert.match(shot[field], /^(?:imports\/[a-f0-9-]{36}\/)?inputs\/[\d-]+\/[\w-]+\.(bin|exr)$/);
    let vertices = 0;
    for (const part of shot.parts) { assert.equal(part.offset, vertices); assert.equal(part.vertices % 3, 0); vertices += part.vertices; }
    assert.equal(statSync(new URL(shot.geometry, root)).size, vertices * 6 * 4);
    const fd = openSync(new URL(shot.lighting, root)), header = Buffer.alloc(4);
    try { assert.equal(readSync(fd,header,0,4,0),4); assert.equal(header.readUInt32LE(),20000630); } finally { closeSync(fd); }
    scenes.set(shot.scene,[...(scenes.get(shot.scene)??[]),shot]);
  }
  for (const shots of scenes.values()) {
    shots.sort((a,b)=>a.frameRange[0]-b.frameRange[0]);
    for (let i=0;i<shots.length;i++) {
      if (i) assert.equal(shots[i-1].frameRange[1]+1,shots[i].frameRange[0]);
      assert.deepEqual(parametersAtFrame(shots,shots[i].frameRange[0]),shots[i].settings);
    }
  }
});
