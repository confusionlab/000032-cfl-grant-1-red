import test from 'node:test';
import assert from 'node:assert/strict';
import {copyLayerProperties,presetWithLayerProperties} from '../src/layer-properties.ts';

const controls=[
  {label:'Seed',type:'NodeSocketInt',min_value:0,max_value:10000},
  {label:'Min Stroke Length',type:'NodeSocketFloat',min_value:0,max_value:1},
  {label:'Straighten',type:'NodeSocketBool'},
];
const preset={schema:'custom-paint-preset/1',global:{Seed:7},scene:{Straighten:true},layers:{Red:{Seed:23,'Min Stroke Length':4.2,'Original Demo':true},Black:{Seed:2,'Original Demo':true,'Source Role':3}},post:{embossStrength:0,embossDirection:0,aberration:0,noise:.01,chromaNoise:0},hiddenLayers:['Black']};

test('layer copy captures effective controls without copying source metadata',()=>{
  const settings={...preset.global,...preset.scene,...preset.layers.Red};
  const copy=copyLayerProperties(settings,controls);
  assert.deepEqual(copy,{Seed:23,'Min Stroke Length':4.2,Straighten:true});
  settings.Seed=99;
  const result=presetWithLayerProperties(preset,'Black',copy,controls,['Red','Black']);
  assert.equal(result.layers.Black.Seed,23);
  assert.equal(result.layers.Black['Min Stroke Length'],4.2);
  assert.equal(result.layers.Black['Source Role'],3);
  assert.deepEqual(result.layers.Red,preset.layers.Red);
  assert.deepEqual(result.global,preset.global);
  assert.deepEqual(result.scene,preset.scene);
  assert.deepEqual(result.post,preset.post);
  assert.deepEqual(result.hiddenLayers,preset.hiddenLayers);
  assert.equal(preset.layers.Black.Seed,2);
});

test('invalid layer properties fail atomically under destination validation',()=>{
  const before=structuredClone(preset);
  for(const properties of [{Seed:10001},{Seed:1.5},{Straighten:1},{'Source Role':2},{Seed:NaN},{Seed:Infinity},{Seed:[]},{},null]){
    assert.throws(()=>presetWithLayerProperties(preset,'Black',properties,controls,['Red','Black']));
    assert.deepEqual(preset,before);
  }
  assert.throws(()=>presetWithLayerProperties(preset,'Missing',{Seed:1},controls,['Red','Black']));
  const normalized=structuredClone(preset);delete normalized.layers.Black['Original Demo'];
  assert.throws(()=>presetWithLayerProperties(normalized,'Black',{'Min Stroke Length':4.2},controls,['Red','Black']));
});
