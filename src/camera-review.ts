import './style.css';
import * as T from 'three';
import { EXRLoader } from 'three/addons/loaders/EXRLoader.js';
import { PaintEngine } from './engine';
import type { Settings, Shot } from './model';
import { gpuInfo } from './gpu';

const hardwareCapture = new URLSearchParams(location.search).get('capture') === 'hardware';
const captureSink = 'http://127.0.0.1:5177';
let device: ReturnType<typeof gpuInfo> | undefined;
const completed: unknown[] = [];
async function report(state: string, extra: Record<string, unknown> = {}) {
  if (!hardwareCapture) return;
  const response = await fetch(captureSink + '/status', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state, gpu: device, completed, ...extra }) });
  if (!response.ok) throw new Error('Capture status could not be saved.');
}

interface CameraStill {
  id: string; scene: string; cameraName: string; frameRange: number[];
  frame: number; fps: number; resolution: [number, number]; geometry: string; lighting: string;
  parts: { name: string; role: number; offset: number; vertices: number }[];
  camera: { matrixWorld: number[]; projection: number[] }; settings: Settings;
}
const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
$('#app').innerHTML = `<main style="padding:24px;display:grid;gap:16px"><header><strong>Simple Blender · Camera approval stills</strong> <a href="/">Paint studio</a> · <a href="/camera-stills.html">View rendered stills</a></header><p>Original meshes, cameras and lighting. Three.js paint with the original oil brush. Each camera segment has its own stroke preset. Full animation waits for approval.</p><div id="device"></div><select id="shot" aria-label="Camera segment"></select><div id="controls" style="display:flex;gap:16px;flex-wrap:wrap"></div><div><button id="paint" disabled>Render 4K still</button> <button id="all" disabled>Render all approval stills</button> <button id="save">Save camera presets</button></div><div id="status" role="status">Loading…</div><canvas id="canvas" style="width:100%;height:auto"></canvas></main>`;
let engine: PaintEngine, base: Shot, shots: CameraStill[];
const exr = new EXRLoader().setDataType(T.HalfFloatType);
const status = (s: string) => $('#status').textContent = s;
const fields = ['Min Stroke Width', 'Max Stroke Width', 'Min Stroke Length', 'Max Stroke Length', 'Render Density'];
function selected() { return shots[Number($<HTMLSelectElement>('#shot').value)]; }
function controls() {
  const s = selected();
  $('#controls').replaceChildren();
  for (const key of fields) {
    const label = document.createElement('label'); label.textContent = key + ' ';
    const input = document.createElement('input'); input.type = 'number'; input.min = '0.01'; input.step = '.05';
    input.value = String(s.settings[key]); input.style.width = '80px';
    input.onchange = () => { const n = Number(input.value); if (Number.isFinite(n) && n > 0) s.settings[key] = n; };
    label.append(input); $('#controls').append(label);
  }
  status(`${s.scene} · ${s.cameraName} · frames ${s.frameRange.join('–')} · representative frame ${s.frame}`);
}
async function paint(s: CameraStill) {
  const started = performance.now();
  status(`Painting ${s.id} · frame ${s.frame}…`);
  const response = await fetch('/camera-review/' + s.geometry);
  if (!response.ok) throw new Error('Missing geometry ' + s.geometry);
  const [data, lighting] = await Promise.all([response.arrayBuffer(), exr.loadAsync('/camera-review/' + s.lighting)]);
  engine.setSequenceFrame(s, new Float32Array(data), lighting, s.fps, s.resolution);
  for (const layer of base.layers) {
    const settings = { ...layer.settings };
    if (layer.id === 2 || layer.id === 3) Object.assign(settings, s.settings);
    // Use neutral surface shading from this file's lighting, without old-shot emboss.
    settings['Value Variation'] = 0;
    engine.updateLayer(layer.name, settings);
  }
  const png = await engine.exportPng(3840, 16, false, (done, total) => status(`Painting ${s.id} · sample ${done}/${total}`));
  const destination = hardwareCapture ? `${captureSink}/stills/${s.id}.png` : `http://127.0.0.1:5174/preview/${s.id}-${s.frame}.png`;
  const saved = await fetch(destination, { method: 'POST', body: png });
  if (!saved.ok) throw new Error('Could not save still: ' + await saved.text());
  status(`Saved ${s.id} · ${engine.canvas.width} × ${engine.canvas.height}`);
  const result = { id: s.id, frame: s.frame, width: engine.canvas.width, height: engine.canvas.height, settings: s.settings, seconds: (performance.now() - started) / 1000 };
  if (hardwareCapture) { completed.push(result); await report('rendering'); }
  return result;
}
async function run(all: boolean) {
  for (const id of ['#paint', '#all', '#shot', '#controls input']) document.querySelectorAll(id).forEach(e => e.setAttribute('disabled', ''));
  try { for (const s of all ? shots : [selected()]) await paint(s); }
  catch (e) { status(String(e)); throw e; }
  finally { document.querySelectorAll('[disabled]').forEach(e => e.removeAttribute('disabled')); }
}
$('#shot').onchange = controls;
$('#paint').onclick = () => void run(false);
$('#all').onclick = () => void run(true);
$('#save').onclick = () => {
  const blob = new Blob([JSON.stringify({ schema: 'custom-paint-camera-presets/1', shots: shots.map(s => ({ id: s.id, scene: s.scene, cameraName: s.cameraName, frameRange: s.frameRange, settings: s.settings })) }, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob), a = document.createElement('a'); a.href = url; a.download = 'camera-presets.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
};
async function start() {
  try {
    const responses = await Promise.all([fetch('/shot/shot.json'), fetch('/camera-review/review.json')]);
    if (responses.some(r => !r.ok)) throw new Error('Export camera-review inputs first.');
    base = await responses[0].json(); shots = (await responses[1].json()).shots;
    if (!shots.length) throw new Error('No camera segments exported.');
    base.resolution = shots[0].resolution; base.camera = { ...base.camera, ...shots[0].camera };
    base.post = { embossStrength: 0, embossDirection: 0, aberration: 0, noise: 0, chromaNoise: 0 };
    engine = new PaintEngine($<HTMLCanvasElement>('#canvas'), base);
    device = gpuInfo(engine.renderer.getContext());
    $('#device').textContent = 'GPU: ' + device.renderer;
    await report('initializing');
    if (hardwareCapture && !device.hardware) throw new Error('Hardware capture refused: ' + device.renderer);
    const requiredGpu = new URLSearchParams(location.search).get('gpu');
    if (hardwareCapture && requiredGpu && !device.renderer.toLowerCase().includes(requiredGpu.toLowerCase())) throw new Error(`Required GPU ${requiredGpu}, received ${device.renderer}`);
    await engine.load(status); engine.playing = false;
    $<HTMLSelectElement>('#shot').innerHTML = shots.map((s, i) => `<option value="${i}">${s.id} · ${s.cameraName} · ${s.frameRange.join('–')}</option>`).join('');
    controls(); $('#paint').removeAttribute('disabled'); $('#all').removeAttribute('disabled');
    Object.assign(window, { cameraReview: { paint, shots, engine, renderAll: () => run(true) } });
    if (hardwareCapture) { await run(true); await report('complete'); }
    else if (new URLSearchParams(location.search).get('capture') === '1') await run(true);
  } catch (e) { status(String(e)); console.error(e); await report('error', { error: String(e) }); }
}
void start();
