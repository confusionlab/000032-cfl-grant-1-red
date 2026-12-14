import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';
import * as T from 'three';
import { WebGLGeometries } from 'three/src/renderers/webgl/WebGLGeometries.js';

// Exercise the actual renderer methods without constructing a GPU context.
const server = await createServer({ configFile: false, server: { middlewareMode: true }, logLevel: 'silent' });
let PaintEngine, StrokeLayer;
try { ({ PaintEngine, StrokeLayer } = await server.ssrLoadModule('/src/engine.ts')); }
finally { await server.close(); }

const settings = { 'Original Demo': true, 'Min Stroke Length': .1, 'Bump Strength': 0 };
function renderer() {
  return Object.assign(Object.create(PaintEngine.prototype), {
    settings: new Map([['Red', structuredClone(settings)], ['Black', structuredClone(settings)]]),
    changedLayers: new Set(), stateDirty: false, layers: [], fills: [], hiddenLayers: new Set(),
    requestRender() {},
  });
}
function nextLayer(engine, value = .2) {
  engine.updateLayer('Red', { ...settings, 'Min Stroke Length': value });
}
test('a growing viewport stroke cloud releases the previous GPU draw limit and instance buffer', () => {
  let cloud = [{ x: .4, y: .5, id: 1, depth: 12, role: 2 }];
  const geometry = new T.InstancedBufferGeometry(), removed = [], released = [];
  const gpu = WebGLGeometries({}, { remove(attribute) { removed.push(attribute); } }, { memory: { geometries: 0 } }, { releaseStatesOfGeometry(g) { released.push(g); } });
  const layer = Object.assign(Object.create(StrokeLayer.prototype), {
    engine: {
      renderQuality: false, time: 0, shot: { fps: 24 }, aspect: 16/9,
      nativeSeedRevision: 1, layerBounds: new Map(),
      camera: new T.PerspectiveCamera(45, 16/9),
      renderer: { capabilities: { maxTextureSize: 4096 } },
      assignedSourceSeeds() { return cloud; },
    },
    description: { id: 2 }, coveragePass: 0, seedKey: '',
    randomTextures: [], seeds: new T.DataTexture(),
    state: { setSize() {} }, mesh: { geometry },
    uniforms: Object.fromEntries(['uNativeSeedDepth','uSeedShape','uSeedStyle','uSeeds'].map(name => [name, { value: null }])),
  });
  layer.uniforms.uStateSize = { value: new T.Vector2() };
  layer.reseed(settings);
  gpu.get(layer.mesh, geometry);
  // This is the capacity cached by the real WebGLBindingStates after a draw.
  geometry._maxInstanceCount = geometry.attributes.aIndex.count;
  const old = geometry.attributes.aIndex;
  cloud = Array.from({ length: 8 }, (_, i) => ({ x: .4, y: .5, id: i + 1, depth: 12, role: 2 }));
  layer.engine.nativeSeedRevision++;
  layer.reseed(settings);
  assert.equal(geometry.instanceCount, 8);
  assert.equal(geometry._maxInstanceCount, undefined, 'The previous one-stroke limit must not truncate a later frame');
  assert.ok(removed.includes(old), 'Release the replaced GPU buffer');
  assert.deepEqual(released, [geometry], 'Release the stale vertex binding');
  const current = geometry.attributes.aIndex;
  layer.reseed(settings);
  assert.equal(geometry.attributes.aIndex, current, 'Unchanged frames keep their buffers');
  const seeds = layer.seeds;
  layer.reseed({ ...settings, 'Min Stroke Length': .4, 'Max Stroke Width': 3 });
  assert.equal(layer.seeds, seeds, 'Width and length are GPU stroke parameters, not a new mesh cloud');
  assert.equal(geometry.attributes.aIndex, current, 'Width and length reuse the instance buffer');
  layer.seeds.dispose(); layer.randomTextures.forEach(t => t.dispose()); geometry.dispose();
});
test('frame/camera invalidation survives a slider edit before painting, including another edit after source preparation', () => {
  const engine = renderer();
  engine.invalidateLiveScene(false, true);
  nextLayer(engine);
  assert.equal(engine.stateDirty, true);
  assert.equal(engine.changedLayers.size, 0, 'Every layer must use the new camera');
  nextLayer(engine, .3);
  assert.equal(engine.changedLayers.size, 0);
  engine.setLayerVisible('Black', false);
  assert.equal(engine.changedLayers.size, 0, 'Visibility must not narrow a full rebuild');
});
test('ordinary parameter changes retain the fast individual-layer update', () => {
  const engine = renderer();
  nextLayer(engine);
  assert.deepEqual([...engine.changedLayers], ['Red']);
  engine.updateLayer('Black', { ...settings, 'Min Stroke Length': .4 });
  assert.deepEqual([...engine.changedLayers], ['Red', 'Black']);
});
test('changing source treatment rebuilds all source-derived layers even after a partial edit', () => {
  const engine = renderer();
  nextLayer(engine);
  engine.updateLayer('Black', { ...settings, 'Original Demo': false });
  assert.equal(engine.paintSourceDirty, true);
  assert.equal(engine.liveOriginalDirty, true);
  assert.equal(engine.changedLayers.size, 0);
});
test('appearance-only edits leave a pending full camera rebuild intact', () => {
  const engine = renderer();
  engine.invalidateLiveScene(true, true);
  engine.updateLayer('Red', { ...settings, 'Bump Strength': 1 });
  assert.equal(engine.stateDirty, true);
  assert.equal(engine.changedLayers.size, 0);
});
test('export density does not invalidate interactive strokes or source geometry', () => {
  const engine=renderer();
  engine.updateLayer('Red',{...settings,'Render Density':16});
  assert.equal(engine.stateDirty,false);
  assert.equal(engine.changedLayers.size,0);
  assert.equal(engine.settings.get('Red')['Render Density'],16);
});
test('preparing source for a new camera rebuilds every layer while retaining cached geometry', () => {
  const engine = renderer();
  const source = { data: new Float32Array(), triangles: new Uint32Array(), parts: [], topology: [], cornerIds: new Uint32Array() };
  Object.assign(engine, {
    liveOriginalDirty: true, liveGeometryDirty: false, liveGeometrySource: source,
    scene: { updateMatrixWorld() {} }, nativeWorldUp: new T.Vector3(),
    nativeVisibility: null, nativeSeedRevision: 1, nativeSeedCache: new Map(),
    nativeContourCache: new Map(), nativeDepthRanges: new Map(),
    shot: { resolution: [1920,1080] }, camera: new T.PerspectiveCamera(),
    updateTransmissionSurface() {},
  });
  nextLayer(engine);
  assert.deepEqual([...engine.changedLayers], ['Red']);
  engine.prepareLiveOriginal();
  assert.equal(engine.stateDirty, true);
  assert.equal(engine.changedLayers.size, 0);
  assert.equal(engine.liveGeometrySource, source, 'Camera-only changes keep the fast geometry cache');
  assert.equal(engine.nativeSeedRevision, 2);
});
test('changing preview dimensions cannot leave another layer at the previous resolution', () => {
  const engine = renderer();
  const target = () => ({ setSize() {} });
  Object.assign(engine, {
    canvas: { width: 960, height: 540 }, aspect: 16/9, sourceMode: 'gltf', ready: true,
    renderer: { setSize() {} }, postMaterial: { uniforms: { uPixel: { value: new T.Vector2() } } },
    ...Object.fromEntries(['colorTarget','labelTarget','normalTarget','sourceDepthTarget','originalWinnerTarget','coverageTarget','paintTarget'].map(k=>[k,target()])),
  });
  nextLayer(engine);
  engine.resize(4096);
  assert.equal(engine.stateDirty, true);
  assert.equal(engine.changedLayers.size, 0);
});
test('source preparation yields between passes and only the color pass updates shadows',()=>{
  const engine=renderer(),mesh=new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial()),original=mesh.material;
  const background=new T.Color(.75,.75,.75),renders=[];
  Object.assign(engine,{
    sourceMode:'gltf',renderMode:'paint',liveSourceDirty:true,paintSourceDirty:true,sequenceRestore:null,
    sequenceLighting:null,scene:{background,updateMatrixWorld(){}},camera:new T.PerspectiveCamera(),
    roleMap:new Map([[mesh,2]]),originalMaterials:new Map([[mesh,original]]),labelMaterials:new Map(),
    normalMaterial:new T.MeshNormalMaterial(),sourceDepthMaterial:new T.MeshBasicMaterial(),
    colorTarget:{texture:{}},labelTarget:{texture:{}},normalTarget:{texture:{}},sourceDepthTarget:{},
    prepareLiveOriginal(){},shot:{layers:[]},guideVersion:0,
    renderer:{shadowMap:{autoUpdate:true},setRenderTarget(){},render(){renders.push({material:mesh.material,shadows:this.shadowMap.autoUpdate});}},
  });
  assert.equal([...engine.renderSourceSteps()].length,4);
  assert.deepEqual(renders.map(r=>r.shadows),[true,false,false,false]);
  assert.equal(mesh.material,original);assert.equal(engine.scene.background,background);
  assert.equal(engine.renderer.shadowMap.autoUpdate,true);
  mesh.geometry.dispose();original.dispose();engine.normalMaterial.dispose();engine.sourceDepthMaterial.dispose();
  for(const material of engine.labelMaterials.values())material.dispose();
});
test('4K preview tiles cover every row with film-filter overlap and a bounded pixel budget',async()=>{
  const engine=renderer(),tiles=[],sizes=[],coverageReuse=[];
  const target=()=>({scissor:new T.Vector4(),setSize(width,height){this.width=width;this.height=height},scissorTest:false});
  const gl={SYNC_GPU_COMMANDS_COMPLETE:1,ALREADY_SIGNALED:2,CONDITION_SATISFIED:3,WAIT_FAILED:4,fenceSync(){return{}},flush(){},isContextLost(){return false},clientWaitSync(){return 2},deleteSync(){}};
  Object.assign(engine,{
    canvas:{width:640,height:360},colorTarget:{width:640,height:360},aspect:16/9,previewFilm:[],
    layers:[{description:{name:'Red'},updateAppearance(){}}],paintTarget:target(),originalWinnerTarget:target(),
    postMaterial:{uniforms:{uPixel:{value:new T.Vector2()}}},
    resize(width){sizes.push(width);this.colorTarget.width=width;this.colorTarget.height=Math.round(width/this.aspect)},prepareInteractivePaint:async()=>{engine.stateDirty=false},
    renderer:{setSize(w,h){engine.canvas.width=w;engine.canvas.height=h},setScissorTest(){},setScissor(x,y,w,h){tiles.push([x,y,w,h])},getContext(){return gl}},
    render(){assert.equal(this.paintTarget.scissorTest,true);coverageReuse.push(this.reuseInteractiveWinner)},
  });
  await engine.renderInteractivePreview(4096);
  assert.deepEqual(sizes,[960]);assert.equal(engine.canvas.width,4096);
  assert.equal(tiles[0][1],0);let row=0;
  for(const [,y,width,height] of tiles){assert.equal(y,row);assert.ok(width*height<=131072);row+=height;}
  assert.equal(row,2304);assert.equal(engine.paintTarget.scissorTest,false);
  sizes.length=0;tiles.length=0;coverageReuse.length=0;
  nextLayer(engine);
  await engine.renderInteractivePreview(4096);
  assert.deepEqual(sizes,[], 'A slider edit at 4K must retain the existing underpainting buffers');
  assert.ok(coverageReuse.every(value=>!value),'Width changes redraw strokes');
  coverageReuse.length=0;
  engine.updateLayer('Red',{...engine.settings.get('Red'),'Bump Strength':1});
  await engine.renderInteractivePreview(4096);
  assert.deepEqual(sizes,[]);
  assert.ok(coverageReuse.every(Boolean),'Relief changes reuse completed stroke coverage');
  engine.previewCancelled=()=>true;
  await assert.rejects(engine.renderInteractivePreview(4096),{name:'AbortError'});
  assert.equal(engine.paintTarget.scissorTest,false);
  engine.previewFilm.forEach(t=>t.dispose());
});
