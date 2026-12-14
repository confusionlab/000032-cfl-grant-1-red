import test from 'node:test';
import assert from 'node:assert/strict';
import { FlowGuide } from '../src/flow.ts';

test('mesh segment guides and empty contours avoid raster passes while point-only fallback remains available', () => {
  const guide=new FlowGuide();let passes=0;
  const pass=()=>passes++;
  guide.updateSamples([{x:0,y:0,tx:1,ty:0,next:{x:1,y:0,tx:1,ty:0}}],1,2770,1,pass);
  assert.equal(passes,0);assert.ok(guide.segmentUniforms.uContourCount.value>0);
  assert.deepEqual(guide.size.toArray(),[1,1]);
  guide.updateSamples([],1,2770,2,pass);
  assert.equal(passes,0);assert.equal(guide.segmentUniforms.uContourCount.value,0);
  assert.deepEqual([...guide.textures(false,1024).surface.image.data],[0,0,0,0]);
  guide.updateSamples([{x:.5,y:.5,tx:1,ty:0}],1,64,3,pass);
  assert.ok(passes>0);assert.equal(guide.size.x,64);
  guide.dispose();
});
