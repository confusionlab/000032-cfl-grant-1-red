import test from 'node:test';
import assert from 'node:assert/strict';
import { parseMarkPresets, matchMarkPreset, parametersAtFrame } from '../src/camera-marks.ts';
const id = 'mark-' + 'a'.repeat(20), anchor = 'b'.repeat(20);
const settings = {'Min Stroke Width': .5, 'Max Stroke Width': 2, 'Min Stroke Length': .3, 'Max Stroke Length': 1, 'Render Density': 9};

test('source-anchored settings follow a keyframe when its frame and segment order change', () => {
  const bank = parseMarkPresets({schema:'custom-paint-camera-presets/2',marks:[{markId:id,anchorIds:[anchor],settings}]});
  const mark = {markId:id,anchorIds:[anchor],frame:200,frameRange:[200,300],interpolation:'CONSTANT',anchors:[]};
  assert.deepEqual(matchMarkPreset(mark, bank).settings, settings);
  assert.equal(matchMarkPreset({...mark,markId:'mark-'+'c'.repeat(20)},bank).markId,id);
  assert.equal(matchMarkPreset({...mark,markId:'mark-'+'d'.repeat(20),anchorIds:['e'.repeat(20)]},bank),undefined);
});

test('style switches on the exact cut without interpolating across it', () => {
  const shots=[{frameRange:[1,19],settings:{width:1}},{frameRange:[20,30],settings:{width:5}}];
  assert.equal(parametersAtFrame(shots,19).width,1);
  assert.equal(parametersAtFrame(shots,19.75).width,1);
  assert.equal(parametersAtFrame(shots,20).width,5);
  assert.throws(()=>parametersAtFrame(shots,31));
  assert.throws(()=>parametersAtFrame([...shots,shots[0]],5));
});

test('ambiguous anchors and invalid or legacy presets do not silently reassign styles', () => {
  const bank={schema:'custom-paint-camera-presets/2',marks:[{markId:id,anchorIds:[anchor],settings},{markId:'mark-'+'c'.repeat(20),anchorIds:[anchor],settings}]};
  assert.throws(()=>matchMarkPreset({markId:'mark-'+'d'.repeat(20),anchorIds:[anchor]},bank));
  assert.throws(()=>parseMarkPresets({schema:'custom-paint-camera-presets/1',shots:[]}));
  assert.throws(()=>parseMarkPresets({...bank,marks:[{...bank.marks[0],settings:{...settings,'Render Density':Infinity}}]}));
  assert.throws(()=>parseMarkPresets({...bank,marks:[{...bank.marks[0],settings:{...settings,'Min Stroke Width':20}}]}));
});
