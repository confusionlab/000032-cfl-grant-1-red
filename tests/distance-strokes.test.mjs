import test from 'node:test';
import assert from 'node:assert/strict';
import {studioControls,resolveSettings,parsePreset} from '../src/model.ts';
import {copyLayerProperties,presetWithLayerProperties} from '../src/layer-properties.ts';
import {pathSettings} from '../src/stroke-path-cache.ts';

const key='Distance Stroke Scale';
const preset={schema:'custom-paint-preset/1',global:{},scene:{},layers:{Red:{},Black:{[key]:1}}};
test('old camera styles retain zero distance scaling and reusable path keys',()=>{
 const p=parsePreset(preset,studioControls,['Red','Black']);
 const effective=resolveSettings(p.global,{},p.scene,p.layers.Red);
 assert.equal(effective[key],0);
 assert.deepEqual(pathSettings(effective),{});
 assert.notDeepEqual(pathSettings({...effective,[key]:.5}),pathSettings(effective));
});
test('distance scaling inherits across scopes and copies a default zero over an enabled layer',()=>{
 assert.equal(resolveSettings({[key]:.2},{},{[key]:.4})[key],.4);
 assert.equal(resolveSettings({[key]:.2},{},{[key]:.4},{[key]:.8})[key],.8);
 const copy=copyLayerProperties(resolveSettings({}, {}, {}, preset.layers.Red),studioControls);
 const pasted=presetWithLayerProperties(preset,'Black',copy,studioControls,['Red','Black']);
 assert.equal(pasted.layers.Black[key],0);
 assert.equal(preset.layers.Black[key],1);
 for(const value of [-.1,1.1,NaN,Infinity,true])
  assert.throws(()=>presetWithLayerProperties(preset,'Black',{[key]:value},studioControls,['Red','Black']));
 const enabled=presetWithLayerProperties(preset,'Red',{[key]:.65},studioControls,['Red','Black']);
 assert.equal(parsePreset(JSON.parse(JSON.stringify(enabled)),studioControls,['Red','Black']).layers.Red[key],.65);
});
