import {STUDIO_RENDER_SAMPLES} from './render-policy';
import {mainCharacterFrame} from './paint-roles';
import './style.css';
import * as T from 'three';
import { EXRLoader } from 'three/addons/loaders/EXRLoader.js';
import { PaintEngine } from './engine';
import type { Settings, Shot } from './model';
import { gpuInfo } from './gpu';
import { strokeFields, parseMarkPresets, matchMarkPreset, equivalentConfiguration, parametersAtFrame, type ParameterMark, type MarkPresetBank } from './camera-marks';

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
  parameterMark?: ParameterMark;
}
const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
$('#app').innerHTML = `<main style="padding:24px;display:grid;gap:16px"><header><strong>Simple Blender · Camera approval stills</strong> <a href="/">Paint studio</a> · <a href="/camera-stills.html">View rendered stills</a></header><p>Camera switches and Constant-keyframe jumps each have a separate stroke preset. Parameter marks follow source keyframes when the Blender snapshot is re-exported. Full animation waits for approval.</p><div id="device"></div><select id="shot" aria-label="Camera segment"></select><div id="controls" style="display:flex;gap:16px;flex-wrap:wrap"></div><div><button id="paint" disabled>Render 4K still</button> <button id="all" disabled>Render all approval stills</button> <button id="save">Save camera presets</button> <label>Load camera presets <input id="presets" type="file" accept="application/json,.json"></label></div><div id="status" role="status">Loading…</div><canvas id="canvas" style="width:100%;height:auto"></canvas></main>`;
let engine: PaintEngine, base: Shot, shots: CameraStill[];
let paintedMark: string | null = null;
const syncStatus = document.createElement('div'); syncStatus.setAttribute('role', 'status'); $('#device').after(syncStatus);
const exr = new EXRLoader().setDataType(T.HalfFloatType);
const status = (s: string) => $('#status').textContent = s;
const fields = strokeFields;
const storageKey = 'custom-paint-camera-presets/2';
let savedBank: MarkPresetBank = { schema: 'custom-paint-camera-presets/2', marks: [] };
function currentBank(): MarkPresetBank {
  const bank = structuredClone(savedBank);
  const seen:ParameterMark[]=[];
  for (const shot of shots) if (shot.parameterMark) {
    const mark = shot.parameterMark;
    if(seen.some(m=>equivalentConfiguration(mark.configuration,m.configuration)))continue;
    seen.push(mark);
    const entry = { markId: mark.markId, anchorIds: [...mark.anchorIds], cameraId:mark.cameraId,configuration:mark.configuration,settings: Object.fromEntries(fields.map(k => [k, Number(shot.settings[k])])) };
    bank.marks = bank.marks.filter(existing => existing.markId !== mark.markId&&!equivalentConfiguration(mark.configuration,existing.configuration)); bank.marks.push(entry);
  }
  return parseMarkPresets(bank);
}
function applyBank(bank: MarkPresetBank) {
  const updates = shots.map(shot => shot.parameterMark ? matchMarkPreset(shot.parameterMark, bank) : undefined);
  updates.forEach((preset, i) => { if (preset) Object.assign(shots[i].settings, preset.settings); }); savedBank = bank;
  const used = new Set(updates.filter(Boolean).map(entry => entry!.markId));
  syncStatus.textContent = `${used.size} saved styles matched to current source marks; ${bank.marks.length - used.size} unmatched saved styles retained. Timing comes from this source export.`;
}
function selected() { return shots[Number($<HTMLSelectElement>('#shot').value)]; }
function controls() {
  const s = selected();
  $('#controls').replaceChildren();
  for (const key of fields) {
    const label = document.createElement('label'); label.textContent = key + ' ';
    const input = document.createElement('input'); input.type = 'number'; input.min = '0.01'; input.step = '.05';
    input.value = String(s.settings[key]); input.style.width = '80px';
    input.onchange = () => {
      const group=shots.filter(other=>other===s||equivalentConfiguration(s.parameterMark?.configuration,other.parameterMark?.configuration));
      const old=group.map(other=>other.settings[key]);group.forEach(other=>other.settings[key]=Number(input.value));
      try { savedBank = currentBank(); localStorage.setItem(storageKey, JSON.stringify(savedBank)); }
      catch (error) { group.forEach((other,i)=>other.settings[key]=old[i]);input.value=String(s.settings[key]);status(String(error)); }
    };
    label.append(input); $('#controls').append(label);
  }
  const reason = s.parameterMark?.anchors.map(a => a.kind).filter((v, i, all) => all.indexOf(v) === i).join(' + ') ?? 'legacy segment';
  status(`${s.scene} · ${s.cameraName} · parameter mark at ${s.frameRange[0]} (${reason}) · frames ${s.frameRange.join('–')} · still frame ${s.frame}`);
}
async function paint(s: CameraStill) {
  const started = performance.now();
  status(`Painting ${s.id} · frame ${s.frame}…`);
  if (paintedMark !== null) {
    // Still approval marks must not inherit preview/repair state from another cut.
    engine.dispose(); engine = new PaintEngine($<HTMLCanvasElement>('#canvas'), base);
    await engine.load(status); engine.playing = false;
  }
  paintedMark = s.id;
  const response = await fetch('/camera-review/' + s.geometry);
  if (!response.ok) throw new Error('Missing geometry ' + s.geometry);
  const [data, lighting] = await Promise.all([response.arrayBuffer(), exr.loadAsync('/camera-review/' + s.lighting)]);
  for (const layer of base.layers) {
    const settings = { ...layer.settings };
    if (layer.id === 2 || layer.id === 3) Object.assign(settings, parametersAtFrame(shots.filter(shot => shot.scene === s.scene), s.frame));
    // Use neutral surface shading from this file's lighting, without old-shot emboss.
    settings['Value Variation'] = 0;
    engine.updateLayer(layer.name, settings);
  }
  // A new camera/source invalidates every layer, including unchanged settings.
  // Apply presets first so partial setting invalidation cannot retain old paths.
  engine.setSequenceFrame(s, new Float32Array(data), lighting, s.fps, s.resolution);
  const png = await engine.exportPng(3840, STUDIO_RENDER_SAMPLES, false, (done, total) => status(`Painting ${s.id} · sample ${done}/${total}`));
  const destination = hardwareCapture ? `${captureSink}/stills/${s.id}.png` : `http://127.0.0.1:5174/preview/${s.id}-${s.frame}.png`;
  const saved = await fetch(destination, { method: 'POST', body: png });
  if (!saved.ok) throw new Error('Could not save still: ' + await saved.text());
  status(`Saved ${s.id} · ${engine.canvas.width} × ${engine.canvas.height}`);
  const result = { id: s.id, frame: s.frame, width: engine.canvas.width, height: engine.canvas.height, samples: STUDIO_RENDER_SAMPLES, settings: s.settings, seconds: (performance.now() - started) / 1000 };
  if (hardwareCapture) { completed.push(result); await report('rendering'); }
  return result;
}
async function run(all: boolean) {
  for (const id of ['#paint', '#all', '#shot', '#presets', '#controls input']) document.querySelectorAll(id).forEach(e => e.setAttribute('disabled', ''));
  const plan = all ? [...shots] : [selected()];
  if (hardwareCapture && new URLSearchParams(location.search).get('order') === 'reverse') plan.reverse();
  try { for (const s of plan) await paint(s); }
  catch (e) { status(String(e)); throw e; }
  finally { document.querySelectorAll('[disabled]').forEach(e => e.removeAttribute('disabled')); }
}
$('#shot').onchange = controls;
$('#paint').onclick = () => void run(false);
$('#all').onclick = () => void run(true);
$('#save').onclick = () => {
  const blob = new Blob([JSON.stringify(currentBank(), null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob), a = document.createElement('a'); a.href = url; a.download = 'camera-presets.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
};
$('#presets').onchange = async () => {
  const file = $<HTMLInputElement>('#presets').files?.[0]; if (!file) return;
  try { if (file.size > 2_000_000) throw new Error('Preset file is too large.'); applyBank(parseMarkPresets(JSON.parse(await file.text()))); localStorage.setItem(storageKey, JSON.stringify(savedBank)); controls(); }
  catch (error) { status(String(error)); }
};
async function start() {
  try {
    const responses = await Promise.all([fetch('/shot/shot.json'), fetch('/camera-review/review.json')]);
    if (responses.some(r => !r.ok)) throw new Error('Export camera-review inputs first.');
    base = await responses[0].json(); shots = (await responses[1].json()).shots.map(mainCharacterFrame);
    if (!shots.length) throw new Error('No camera segments exported.');
    const stored = localStorage.getItem(storageKey); if (stored) applyBank(parseMarkPresets(JSON.parse(stored)));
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
    const selector = $<HTMLSelectElement>('#shot'); selector.replaceChildren(...shots.map((s, i) => { const option = document.createElement('option'); option.value = String(i); option.textContent = `${s.scene} · ${s.cameraName} · mark ${s.frameRange[0]} · ${s.frameRange.join('–')}`; return option; }));
    controls(); $('#paint').removeAttribute('disabled'); $('#all').removeAttribute('disabled');
    Object.assign(window, { cameraReview: { paint, shots, get engine() { return engine; }, renderAll: () => run(true) } });
    if (hardwareCapture) { await run(true); await report('complete'); }
    else if (new URLSearchParams(location.search).get('capture') === '1') await run(true);
  } catch (e) { status(String(e)); console.error(e); await report('error', { error: String(e) }); }
}
void start();
