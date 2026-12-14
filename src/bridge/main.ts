import * as T from "three";
import { GLTFLoader, type GLTF } from "three/addons/loaders/GLTFLoader.js";
import { PaintEngine } from "../engine";
import { ResourceCache } from "../resourceCache";
import { disposeGltf } from "../gltfResources";
import { frameKeys } from "./frameKeys";
import { PaintPreview } from "./paintPreview";
import { capturePaintScene } from "./paintSnapshot";
import { yieldTask } from "../tasks";
import type { Shot, Settings } from "../model";
import {
  parseProject,
  parseMetadata,
  frameAt,
  type BridgeProject,
  type BridgeShot,
  type BridgeMetadata,
} from "./project";
import "./style.css";
import "../previewViewport.css";
import { installPreviewViewport } from "../previewViewport";
import {
  defaultRenderLook,
  isRenderLook,
  originalProfile,
  type RenderLook,
} from "../renderProfile";

const $ = <E extends HTMLElement = HTMLElement>(s: string) =>
  document.querySelector<E>(s)!;
$("#app").innerHTML =
  `<header><a class="brand" href="/bridge.html"><b>R</b>ED</a><span class="divider"></span><div><div class="eyebrow">Simple Blender</div><div class="small">Author in Blender · Render in three.js</div></div><div class="grow"></div><div class="connection"><i class="dot"></i><span id="connection">Waiting for Blender</span></div><div class="header-actions"><button id="refresh">Refresh</button><button id="export" class="primary" disabled>Render frame</button></div></header><main class="shell"><section class="workspace"><div class="toolbar"><select id="shot" aria-label="Playback scope"><option value="">Full edit · 00_EDIT</option></select><div class="grow"></div><div class="segmented"><button id="source">Source</button><button id="paint" class="active">Paint</button></div><select id="quality" aria-label="Preview resolution"><option value="640">640 px · interactive</option><option value="960" selected>960 px · preview</option><option value="1280">1280 px · review</option><option value="1920">1920 px</option><option value="4096">4096 px · 4K</option></select></div><div class="stage"><div class="canvas-wrap"><canvas id="canvas"></canvas><div class="stage-label" id="stage-label">THREE.JS · LIVE PAINT</div></div><div id="empty" class="empty"><h1>Opening your Blender edit</h1><p id="load-message">Loading the real scene and original oil brush…</p></div></div><div class="transport"><div class="transport-row"><button id="play" disabled aria-label="Play">▶</button><button id="prev" disabled aria-label="Previous frame">‹</button><button id="next" disabled aria-label="Next frame">›</button><span class="clock" id="clock">00:00 / 00:00</span><input id="timeline" type="range" min="1" max="360" value="1" step="1" aria-label="Timeline frame" disabled><input id="frame" type="number" value="1" aria-label="Frame number" disabled></div><div class="timeline" id="cuts" aria-label="Master edit"></div><div class="footer-line"><div class="status grow" id="status" role="status">Connecting…</div><div class="performance" id="performance"></div></div></div></section><aside class="sidebar"><div class="eyebrow">Render treatment</div><h2>Original demo oil</h2><label class="small" for="render-look">Paint style</label><select id="render-look" aria-label="Paint style"><option value="original-dance">Original demo · Dance</option><option value="original-kiss">Original demo · Kiss</option><option value="s013">S013 · Original oil</option></select><label class="small" for="layer">Paint layer</label><select id="layer" aria-label="Paint layer"></select><div id="controls"></div><div class="section"><label class="control" style="margin-top:0"><span class="row">Emboss <output id="emboss-value">0.30</output></span><input id="emboss" type="range" min="0" max="2" step="0.01" value="0.3"></label><div class="row-buttons"><button id="save-preset">Save preset</button><button id="load-preset">Load preset</button></div><input id="preset-file" type="file" accept="application/json"></div><div class="section"><div class="eyebrow">Output</div><label class="control"><span class="row">Frame width</span><select id="output-width"><option value="1920">1920 px</option><option value="4096" selected>4096 px · 4K</option><option value="960">960 px · test</option></select></label><button id="render-clip" style="width:100%;margin-top:12px" disabled>Render selected sequence</button><button id="cancel" class="hidden" style="width:100%;margin-top:8px">Stop after frame</button><p id="render-progress"></p><p class="note">Source opens immediately for layout. Paint uses the original brush density; lower its preview resolution for speed. Exports always paint with 16 film samples.</p></div><details><summary>Blender → browser</summary><p>In Blender’s N sidebar, choose Simple Blender → Push to three.js. The edit refreshes here automatically. Use Push Edit Only after trimming or rearranging strips.</p><p>Paint settings stay in this browser. Geometry, camera, lights, animation, crowd placement, and cut timing come from Blender.</p><a href="/" class="small">Dance / Kiss studio ↗</a><br><a href="/?checkpoint=s013" class="small">S013 studio ↗</a></details></aside></main>`;

installPreviewViewport($(".stage"), $(".canvas-wrap"));
const paintCanvas = document.createElement("canvas");
paintCanvas.id = "paint-canvas";
paintCanvas.className = "paint-bitmap";
paintCanvas.hidden = true;
$(".canvas-wrap").append(paintCanvas);
const bitmapContext = paintCanvas.getContext("bitmaprenderer");
const fallbackPaintContext = bitmapContext
  ? null
  : paintCanvas.getContext("2d");
let paintOutputSequence = 0,
  paintedSequence = 0;
function hidePaint() {
  paintCanvas.hidden = true;
  paintCanvas.dataset.previewActive = "false";
  $("#canvas").dataset.previewActive = "true";
}
async function presentPaint(
  bitmap: ImageBitmap,
  epoch: number,
  sequence: number,
) {
  const display = await createImageBitmap(bitmap);
  if (
    epoch !== paintEpoch ||
    exporting ||
    playing ||
    sequence < paintedSequence
  ) {
    display.close();
    return false;
  }
  paintedSequence = sequence;
  paintCanvas.width = display.width;
  paintCanvas.height = display.height;
  if (bitmapContext) bitmapContext.transferFromImageBitmap(display);
  else {
    fallbackPaintContext!.drawImage(display, 0, 0);
    display.close();
  }
  paintCanvas.hidden = false;
  paintCanvas.dataset.previewActive = "true";
  $("#canvas").dataset.previewActive = "false";
  displayedView = "paint";
  frameLabel("PAINT");
  $("#performance").textContent =
    `${paintCanvas.width} × ${paintCanvas.height}`;
  $("#paint").classList.add("active");
  $("#source").classList.remove("active");
  return true;
}
const paintProgress = document.createElement("output");
paintProgress.className = "paint-progress";
paintProgress.setAttribute("aria-label", "Paint preparation");
paintProgress.hidden = true;
$(".stage").append(paintProgress);

let project: BridgeProject | null = null,
  engine: PaintEngine,
  base: Shot,
  position = 1,
  scope: string | null = null,
  playing = false,
  loading = false,
  exporting = false,
  cancel = false,
  seekVersion = 0,
  loadedKey = "";
let desiredView: "source" | "paint" = "source",
  displayedView: "source" | "paint" = "source";
const paintPreview = new PaintPreview();
let paintTimer: ReturnType<typeof setTimeout> | undefined,
  paintEpoch = 0;
let fullPaintTimer: ReturnType<typeof setTimeout> | undefined;
let paintSchedule = 0,
  parameterRevision = 0;
const heldPointers = new Set<number>();
let interactionUntil = 0;
function progress(fraction: number | null) {
  paintProgress.hidden = fraction === null;
  if (fraction !== null)
    paintProgress.textContent = `Paint ${Math.round(fraction * 100)}%`;
}
function cancelPaint() {
  paintEpoch++;
  paintSchedule++;
  clearTimeout(paintTimer);
  clearTimeout(fullPaintTimer);
  paintTimer = undefined;
  paintPreview.cancel();
  progress(null);
}
function frameLabel(mode: string) {
  const found = project && frameAt(project, position, scope);
  if (found)
    $("#stage-label").textContent =
      `${found.shot.id} · FRAME ${found.frame} · THREE.JS ${mode}`;
}
function showSource(fast = true) {
  if (!engine?.ready || !appliedSourceKey) return;
  hidePaint();
  engine.setMode("source");
  const width = Number($<HTMLSelectElement>("#quality").value);
  engine.resize(fast ? Math.min(960, width) : width);
  const found = frameAt(project!, position, scope);
  if (!found) return;
  const key =
      previewKey(appliedSourceKey, "source", found.frame) +
      (fast ? "/interactive" : "/review"),
    cached = previewCache.get(key);
  if (cached?.type === "source") {
    engine.presentPreview(cached.texture);
    previewStats.hits++;
  } else {
    const shadows = engine.renderer.shadowMap.enabled;
    // Layout interaction does not need to redraw two full crowd shadow maps.
    // Restore the authored setting for worker snapshots and explicit exports.
    if (fast) engine.renderer.shadowMap.enabled = false;
    try {
      engine.render();
      capturePreview(key);
    } finally {
      engine.renderer.shadowMap.enabled = shadows;
      if (fast) engine.invalidateLiveScene(false, false);
    }
    previewStats.sourceRenders++;
    previewStats.misses++;
  }
  displayedView = "source";
  $("#performance").textContent =
    `${engine.canvas.width} × ${engine.canvas.height}`;
  frameLabel("SOURCE");
  $("#source").classList.add("active");
  $("#paint").classList.remove("active");
}
function schedulePaint(parameters = false) {
  clearTimeout(paintTimer);
  if (exporting || playing || !engine?.ready) return;
  const epoch = paintEpoch;
  const scheduled = ++paintSchedule;
  if (desiredView === "paint") progress(0);
  paintTimer = setTimeout(
    async () => {
      paintTimer = undefined;
      if (epoch !== paintEpoch || exporting || playing) return;
      if (
        !parameters &&
        (heldPointers.size || performance.now() < interactionUntil)
      ) {
        schedulePaint();
        return;
      }
      if (desiredView === "source") {
        showSource(false);
        return;
      }
      // Parameter edits queue only the latest values behind a short paint pass.
      // Keep its worker, evaluated geometry, contour cache and current bitmap.
      await paintPreview.waitForIdle();
      if (
        epoch !== paintEpoch ||
        scheduled !== paintSchedule ||
        exporting ||
        playing
      )
        return;
      const revision = parameterRevision;
      const outputSequence = ++paintOutputSequence;
      const found = project && frameAt(project, position, scope);
      if (!found) return;
      const selectedWidth = Number($<HTMLSelectElement>("#quality").value);
      const width = parameters ? Math.min(960, selectedWidth) : selectedWidth;
      const finishParameters = () => {
        if (
          parameters &&
          width < selectedWidth &&
          revision === parameterRevision &&
          epoch === paintEpoch
        )
          fullPaintTimer = setTimeout(() => schedulePaint(), 200);
      };
      // Keys use the requested final size; the temporary Source canvas is smaller.
      const key = previewKey(appliedSourceKey, "paint", found.frame, width);
      try {
        const cached = previewCache.get(key);
        if (cached?.type === "paint") {
          if (!(await presentPaint(cached.bitmap, epoch, outputSequence)))
            return;
          progress(null);
          previewStats.hits++;
          finishParameters();
          return;
        }
        progress(0);
        // Serialization starts only after input has settled. CPU geometry work,
        // visibility tests, stroke generation and paint rendering run in the worker.
        const sourceKey = JSON.stringify([loadedKey, appliedSourceKey]);
        const snapshotStart = performance.now(),
          snapshot = paintPreview.hasSource(sourceKey)
            ? undefined
            : capturePaintScene(engine.scene);
        previewStats.snapshotMs = performance.now() - snapshotStart;
        const dispatchStart = performance.now();
        const task = paintPreview.render(
          {
            shot: structuredClone({ ...engine.shot, post: base.post }),
            sourceKey,
            parameters,
            scene: snapshot?.scene,
            colors: snapshot?.colors,
            roles: snapshot
              ? [...engine.roleMap].map(([mesh, role]) => [mesh.uuid, role])
              : undefined,
            camera: {
              matrixWorld: engine.camera.matrixWorld.toArray(),
              projection: engine.camera.projectionMatrix.toArray(),
              near: engine.camera.near,
              far: engine.camera.far,
            },
            time: engine.time,
            width,
            settings: [...layerSettings].map(([name, s]) => [
              name,
              structuredClone({ ...s, "Fill Coverage": false }),
            ]),
            shadows: engine.renderer.shadowMap.enabled,
          },
          (fraction) => {
            if (epoch === paintEpoch) progress(fraction);
          },
          snapshot?.transfer,
        );
        previewStats.dispatchMs = performance.now() - dispatchStart;
        const bitmap = await task;
        if (!bitmap) return;
        if (epoch !== paintEpoch || exporting || playing) {
          bitmap.close();
          return;
        }
        if (!(await presentPaint(bitmap, epoch, outputSequence))) {
          bitmap.close();
          return;
        }
        previewCache.set(
          key,
          { type: "paint", bitmap },
          bitmap.width * bitmap.height * 4,
        );
        progress(1);
        previewStats.paintRenders++;
        finishParameters();
        $("#paint").classList.add("active");
        $("#source").classList.remove("active");
        setTimeout(() => {
          if (epoch === paintEpoch) progress(null);
        }, 200);
      } catch (error) {
        if (epoch === paintEpoch) {
          progress(null);
          status(`Source · ${errorMessage(error)}`, true);
        }
      }
    },
    parameters ? 16 : 450,
  );
}
function parameterPaint() {
  if (exporting || playing || !engine?.ready) return;
  parameterRevision++;
  clearTimeout(fullPaintTimer);
  // Interrupt a large review render cooperatively, preserving worker caches.
  // Short slider previews finish so continuous dragging still shows feedback.
  if (paintPreview.width > 960) paintPreview.supersede();
  schedulePaint(true);
}
function interact(event?: Event) {
  if (exporting || !engine?.ready) return;
  if (event?.target instanceof Element && event.target.closest(".sidebar"))
    return;
  // Fit/1:1 inspect the already completed bitmap. Preserve its pixel dimensions
  // while those buttons calculate their scale.
  if (
    displayedView === "paint" &&
    !paintPreview.busy &&
    event?.target instanceof Element &&
    event.target.closest(".preview-navigation")
  )
    return;
  interactionUntil = performance.now() + 450;
  cancelPaint();
  if (displayedView === "paint") showSource();
  schedulePaint();
}
document.addEventListener("wheel", interact, { capture: true, passive: true });
document.addEventListener("scroll", interact, { capture: true, passive: true });
document.addEventListener("input", interact, { capture: true });
document.addEventListener("keydown", interact, { capture: true });
for (const type of ["gesturestart", "gesturechange"])
  document.addEventListener(type, interact, { capture: true, passive: true });
document.addEventListener(
  "pointerdown",
  (event) => {
    if (event.target instanceof Element && event.target.closest(".sidebar"))
      return;
    heldPointers.add(event.pointerId);
    interact(event);
  },
  { capture: true },
);
document.addEventListener(
  "pointermove",
  (event) => {
    if (event.buttons) interact(event);
  },
  { capture: true },
);
for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
  document.addEventListener(
    type,
    (event) => {
      const held = heldPointers.delete((event as PointerEvent).pointerId);
      if (held && !heldPointers.size) schedulePaint();
    },
    { capture: true },
  );
window.addEventListener("blur", () => {
  heldPointers.clear();
  cancelPaint();
});
window.addEventListener("focus", () => schedulePaint());
window.addEventListener("pagehide", () => {
  cancelPaint();
  paintPreview.dispose();
});
const models = new Map<
  string,
  Promise<{ gltf: GLTF; metadata: BridgeMetadata }>
>();
type PreviewImage =
  | { type: "source"; texture: T.FramebufferTexture }
  | { type: "paint"; bitmap: ImageBitmap };
const previewCache = new ResourceCache<PreviewImage>(
  128 * 1024 * 1024,
  (image) =>
    image.type === "source" ? image.texture.dispose() : image.bitmap.close(),
);
const previewStats = {
  hits: 0,
  misses: 0,
  poseUpdates: 0,
  sourceRenders: 0,
  paintRenders: 0,
  lastMs: 0,
  snapshotMs: 0,
  dispatchMs: 0,
};
const keysByMetadata = new WeakMap<
  BridgeMetadata,
  ReturnType<typeof frameKeys>
>();
const loadedModels = new Map<string, GLTF>();
let appliedSourceKey = "",
  appliedGeometryKey = "",
  requestedKey = "";
function trimModels() {
  for (const [key, gltf] of loadedModels) {
    if (models.size <= 3) break;
    if (key === loadedKey || key === requestedKey) continue;
    loadedModels.delete(key);
    models.delete(key);
    disposeGltf(gltf);
  }
}
function sourceKey(metadata: BridgeMetadata, shot: BridgeShot, frame: number) {
  const key = keysByMetadata.get(metadata)![frame - shot.frameRange[0]];
  return {
    source: `${shot.id}:${shot.revision}/${key.source}`,
    geometry: `${shot.id}:${shot.revision}/${key.geometry}`,
  };
}
const audio = new Map<string, HTMLAudioElement>();
const layerSettings = new Map<string, Settings>();
function previewKey(
  input: string,
  mode: "paint" | "source",
  frame: number,
  width = engine.canvas.width,
) {
  const treatment =
    mode === "paint"
      ? {
          look: renderLook,
          layers: Object.fromEntries(layerSettings),
          post: base.post,
          frame: [...layerSettings.values()].some(
            (s) => s["Random Seed Per Frame"],
          )
            ? frame
            : null,
        }
      : { post: base.post };
  return JSON.stringify([
    input,
    mode,
    width,
    Math.round(width / engine.aspect),
    treatment,
  ]);
}
function capturePreview(key: string) {
  if (!engine.renderer.getContext().isContextLost())
    previewCache.set(
      key,
      { type: "source", texture: engine.capturePreview() },
      engine.canvas.width * engine.canvas.height * 4,
    );
}

let selectedLayer = "Red",
  lastTick = 0,
  carry = 0;
let renderLook: RenderLook = defaultRenderLook;
try {
  const saved = localStorage.getItem("simple-blender.render-look/1");
  if (isRenderLook(saved)) renderLook = saved;
} catch {}
const storeKey = () =>
  renderLook === "s013"
    ? "simple-blender.paint/1"
    : `simple-blender.paint/2/${renderLook}`;
let sourceShot: Shot;
function loadLook() {
  let saved: any = null;
  try {
    saved = JSON.parse(localStorage.getItem(storeKey()) ?? "null");
  } catch {}
  const profile =
    renderLook === "s013" ? null : originalProfile(base.layers, renderLook);
  layerSettings.clear();
  for (const layer of base.layers) {
    const original = sourceShot.layers.find((l) => l.id === layer.id)!;
    layer.settings = {
      ...structuredClone(profile?.layers[layer.name] ?? original.settings),
      "Viewport Density": profile
        ? profile.layers[layer.name]["Viewport Density"]
        : 6,
      ...saved?.layers?.[layer.name],
    };
    if (profile)
      Object.assign(layer.settings, {
        "Original Demo": true,
        "Fill Coverage": false,
      });
    else delete layer.settings["Original Demo"];
    layerSettings.set(layer.name, layer.settings);
  }
  base.post = {
    ...structuredClone(profile?.post ?? sourceShot.post),
    ...saved?.post,
  };
  $<HTMLSelectElement>("#render-look").value = renderLook;
  $("h2").textContent = profile ? "Original demo oil" : "Oil on canvas";
}
function applyRoles() {
  for (const [mesh, role] of engine.roleMap) {
    const authored = mesh.userData.bridgePaintRole ?? role;
    mesh.userData.bridgePaintRole = authored;
    const name = mesh.userData.bridge_name ?? mesh.name;
    // Original Kiss paints both leads as Main; crowd remains Environment.
    const mainBlack = /(?:^|[._])Black[._]Control(?:[._]|$)/.test(name);
    engine.roleMap.set(mesh, renderLook !== "s013" && mainBlack ? 2 : authored);
  }
}
function layerOptions() {
  $("#layer").innerHTML = base.layers
    .map(
      (l) =>
        `<option value="${escaped(l.name)}">${escaped(renderLook !== "s013" ? ({ Red: "Main · Red + Black", Black: "Crowd" }[l.name] ?? l.name) : l.name)}</option>`,
    )
    .join("");
  $<HTMLSelectElement>("#layer").value = selectedLayer;
}

const escaped = (s: string) =>
  s.replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ]!,
  );
function status(message: string, error = false) {
  $("#status").textContent = message;
  $("#status").classList.toggle("error", error);
}
function errorMessage(e: unknown) {
  return e instanceof Error ? e.message : String(e);
}
async function json(url: string) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}
const projectRoot = new URLSearchParams(location.search).has("qa")
  ? "/bridge/qa/"
  : "/bridge/";
function asset(path: string) {
  return new URL(projectRoot + path, location.href).href;
}
function range(): [number, number] {
  return scope
    ? project!.shots.find((s) => s.id === scope)!.frameRange
    : project!.edit.frameRange;
}
function fps() {
  return scope
    ? project!.shots.find((s) => s.id === scope)!.fps
    : project!.edit.fps;
}
function timecode(frame: number, rate: number) {
  const seconds = Math.floor(frame / rate);
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}
function updateTransport() {
  if (!project) return;
  const [start, end] = range();
  $("#clock").textContent =
    `${timecode(position - start, fps())} / ${timecode(end - start + 1, fps())}`;
  $<HTMLInputElement>("#timeline").value = String(position);
  $<HTMLInputElement>("#frame").value = String(position);
  for (const b of document.querySelectorAll<HTMLButtonElement>(".cut"))
    b.classList.toggle(
      "current",
      position >= Number(b.dataset.start) && position < Number(b.dataset.end),
    );
}
function configure() {
  if (!project) return;
  $("#shot").innerHTML =
    '<option value="">Full edit · 00_EDIT</option>' +
    project.shots
      .map(
        (s) => `<option value="${escaped(s.id)}">${escaped(s.label)}</option>`,
      )
      .join("");
  $<HTMLSelectElement>("#shot").value = scope ?? "";
  const [start, end] = range();
  for (const selector of ["#timeline", "#frame"]) {
    const input = $<HTMLInputElement>(selector);
    input.min = String(start);
    input.max = String(end);
    input.disabled = false;
  }
  for (const selector of ["#play", "#prev", "#next", "#export", "#render-clip"])
    $<HTMLButtonElement>(selector).disabled = false;
  $("#cuts").innerHTML = project.edit.clips
    .map(
      (c) =>
        `<button class="cut" style="flex:${c.end - c.start}" data-start="${c.start}" data-end="${c.end}" title="${escaped(c.id)}">${escaped(c.shot)}<span>${c.start}–${c.end - 1}</span></button>`,
    )
    .join("");
  for (const b of document.querySelectorAll<HTMLButtonElement>(".cut"))
    b.onclick = () => {
      if (exporting) return;
      scope = null;
      configure();
      pause();
      void seek(Number(b.dataset.start));
    };
  updateTransport();
}
function pause() {
  playing = false;
  $("#play").textContent = "▶";
  $("#play").setAttribute("aria-label", "Play");
  for (const a of audio.values()) a.pause();
  if (engine?.ready && !exporting) schedulePaint();
}
function syncAudio() {
  if (!project) return;
  const active = new Set<string>();
  if (!scope)
    for (const clip of project.edit.audio) {
      if (position < clip.start || position >= clip.end) continue;
      active.add(clip.id);
      let a = audio.get(clip.id);
      if (!a) {
        a = new Audio(asset(clip.asset));
        a.preload = "auto";
        audio.set(clip.id, a);
      }
      a.volume = Math.min(1, clip.volume);
      const time =
        clip.sourceStart + (position - clip.start) / project.edit.fps;
      if (Math.abs(a.currentTime - time) > 0.12) a.currentTime = time;
      if (playing)
        void a
          .play()
          .catch(() =>
            status("Click Play again to enable soundtrack playback."),
          );
      else a.pause();
    }
  for (const [id, a] of audio) if (!active.has(id)) a.pause();
}
async function load(shot: BridgeShot) {
  const key = shot.id + ":" + shot.revision;
  let promise = models.get(key);
  if (!promise) {
    promise = Promise.all([
      new GLTFLoader().loadAsync(asset(shot.scene)),
      json(asset(shot.metadata)).then((m) => parseMetadata(m, shot)),
    ]).then(([gltf, metadata]) => {
      keysByMetadata.set(
        metadata,
        frameKeys(
          metadata,
          gltf.animations.some((a) => a.tracks.length > 0),
        ),
      );
      loadedModels.set(key, gltf);
      return { gltf, metadata };
    });
    models.set(key, promise);
    promise.catch(() => models.delete(key));
  } else {
    models.delete(key);
    models.set(key, promise);
    const gltf = loadedModels.get(key);
    if (gltf) {
      loadedModels.delete(key);
      loadedModels.set(key, gltf);
    }
  }
  return promise;
}
let activeMetadata: BridgeMetadata | null = null,
  activeGltf: GLTF | null = null;
const nodeMap = new Map<string, T.Object3D>(),
  materialMap = new Map<string, T.Material[]>();
let environment: T.AmbientLight | null = null;
function attach(gltf: GLTF, metadata: BridgeMetadata) {
  engine.setGltf(gltf, true, true);
  appliedSourceKey = "";
  appliedGeometryKey = "";
  applyRoles();
  engine.sourceMode = "gltf";
  engine.controls.enabled = false;
  nodeMap.clear();
  materialMap.clear();
  gltf.scene.traverse((o) => {
    nodeMap.set(o.userData.bridge_name ?? o.name, o);
    if ((o as T.Mesh).isMesh)
      for (const material of Array.isArray((o as T.Mesh).material)
        ? ((o as T.Mesh).material as T.Material[])
        : [(o as T.Mesh).material as T.Material]) {
        const list = materialMap.get(material.name) ?? [];
        if (!list.includes(material)) list.push(material);
        materialMap.set(material.name, list);
      }
    if ((o as T.Light).isLight) {
      const light = o as T.DirectionalLight;
      light.castShadow = true;
      light.shadow.mapSize.set(1024, 1024);
      light.shadow.bias = -0.0003;
      if (light.shadow.camera instanceof T.OrthographicCamera) {
        Object.assign(light.shadow.camera, {
          left: -25,
          right: 25,
          top: 25,
          bottom: -25,
          near: 0.1,
          far: 150,
        });
        light.shadow.camera.updateProjectionMatrix();
      }
    }
  });
  if (environment) engine.scene.remove(environment);
  environment = new T.AmbientLight(
    new T.Color().fromArray(metadata.world.color),
    metadata.world.strength,
  );
  engine.scene.add(environment);
  engine.scene.background = new T.Color().fromArray(metadata.world.color);
  engine.renderer.shadowMap.enabled = true;
  engine.renderer.shadowMap.type = T.PCFShadowMap;
  if (gltf.animations[0]) {
    const action = engine.mixer!.clipAction(gltf.animations[0]);
    action.setLoop(T.LoopOnce, 1);
    action.clampWhenFinished = true;
  }
  activeMetadata = metadata;
  activeGltf = gltf;
}
function applyTracks(
  metadata: BridgeMetadata,
  shot: BridgeShot,
  frame: number,
) {
  const i = frame - shot.frameRange[0],
    track = metadata.tracks[i];
  const keys = sourceKey(metadata, shot, frame);
  if (keys.source === appliedSourceKey) {
    engine.setPaintTime(frame / shot.fps, shot.fps);
    return keys.source;
  }
  previewStats.poseUpdates++;
  engine.setLiveFrame(
    (frame - shot.frameRange[0]) / shot.fps,
    track.camera,
    shot.resolution,
    keys.geometry !== appliedGeometryKey,
  );
  for (const [name, node] of nodeMap)
    node.visible = !track.hidden.includes(name);
  for (const c of metadata.crowds) {
    const agents = new Map(c.frames[i].agents.map((a) => [a.id, a]));
    for (const [name, node] of nodeMap) {
      if (!name.startsWith(c.prefix)) continue;
      const suffix = name.slice(c.prefix.length);
      if (!/^\d+$/.test(suffix)) continue;
      const agent = agents.get(Number(suffix));
      node.visible = !!agent;
      node.traverse((child) => {
        if ((child as T.Mesh).isMesh) child.visible = !!agent;
      });
      if (agent) {
        node.position.fromArray(agent.position);
        node.quaternion.fromArray(agent.rotation);
        node.scale.fromArray(agent.scale);
        node.updateMatrixWorld(true);
      }
    }
  }
  for (const item of track.materials) {
    for (const material of materialMap.get(item.name) ?? []) {
      const m = material as T.MeshStandardMaterial;
      m.color?.fromArray(item.color);
      if ("roughness" in m) m.roughness = item.roughness;
      if ("metalness" in m) m.metalness = item.metalness;
    }
  }
  for (const item of track.lights) {
    const root = nodeMap.get(item.node);
    root?.traverse((o) => {
      if (!(o as T.Light).isLight) return;
      const light = o as T.Light;
      light.color.fromArray(item.color);
      light.intensity =
        item.type === "SUN" ? item.energy : item.energy / (4 * Math.PI);
    });
  }
  activeGltf?.scene.updateMatrixWorld(true);
  engine.setPaintTime(frame / shot.fps, shot.fps);
  appliedSourceKey = keys.source;
  appliedGeometryKey = keys.geometry;
  return keys.source;
}
async function seek(frame: number) {
  if (!project || !engine?.ready) return;
  cancelPaint();
  const serial = ++seekVersion;
  position = Math.max(range()[0], Math.min(range()[1], Math.round(frame)));
  updateTransport();
  const found = frameAt(project, position, scope);
  if (!found) {
    hidePaint();
    loading = false;
    requestedKey = "";
    engine.renderer.setRenderTarget(null);
    engine.renderer.setClearColor(0, 1);
    engine.renderer.clear();
    $("#stage-label").textContent = "GAP IN MASTER EDIT";
    $("#empty").classList.add("hidden");
    status("Gap in master edit · black frame");
    syncAudio();
    return;
  }
  loading = true;
  requestedKey = found.shot.id + ":" + found.shot.revision;
  const start = performance.now();
  try {
    // Timeline input can arrive in bursts. Let the latest event replace this work.
    if (!exporting) await yieldTask();
    if (serial !== seekVersion) return;
    const result = await load(found.shot);
    if (serial !== seekVersion) {
      trimModels();
      return;
    }
    const key = found.shot.id + ":" + found.shot.revision;
    if (key !== loadedKey) {
      attach(result.gltf, result.metadata);
      loadedKey = key;
    }
    const inputKey = applyTracks(result.metadata, found.shot, found.frame);
    trimModels();
    applyPaintSettings(exporting);
    $("#empty").classList.add("hidden");
    if (!exporting) {
      showSource();
      schedulePaint();
    }
    previewStats.lastMs = performance.now() - start;
    $("#stage-label").textContent =
      `${found.shot.id} · FRAME ${found.frame} · THREE.JS ${displayedView.toUpperCase()}`;
    $("#empty").classList.add("hidden");
    status(
      `${found.shot.label} · ${found.shot.fps} fps · ${scope ? "Shot" : "Full edit"}${playing ? " · playing" : ""}`,
    );
    $("#performance").textContent =
      `${engine.canvas.width} × ${engine.canvas.height} · ${Math.round(previewStats.lastMs)} ms`;
    syncAudio();
  } catch (e) {
    if (serial !== seekVersion) return;
    pause();
    status(errorMessage(e), true);
    throw e;
  } finally {
    if (serial === seekVersion) loading = false;
  }
}
function persist() {
  localStorage.setItem("simple-blender.render-look/1", renderLook);
  localStorage.setItem(
    storeKey(),
    JSON.stringify({
      layers: Object.fromEntries(layerSettings),
      post: base.post,
    }),
  );
}
function applyPaintSettings(full = false) {
  for (const [name, settings] of layerSettings)
    engine.updateLayer(name, {
      ...settings,
      "Fill Coverage": full ? settings["Fill Coverage"] : false,
    });
}
const controlDefs: [string, string, number, number, number][] = [
  ["Viewport Density", "Preview density", 0, 16, 1],
  ["Render Density", "Render density", 0, 16, 1],
  ["Min Stroke Length", "Min length", 0.001, 1, 0.001],
  ["Max Stroke Length", "Max length", 0.001, 2, 0.001],
  ["Min Stroke Width", "Min width", 0.001, 3, 0.001],
  ["Max Stroke Width", "Max width", 0.001, 5, 0.001],
  ["Bump Strength", "Brush relief", 0, 3, 0.01],
];
function drawControls() {
  const settings = layerSettings.get(selectedLayer)!;
  $<HTMLInputElement>("#emboss").value = String(base.post.embossStrength);
  $("#emboss-value").textContent = base.post.embossStrength.toFixed(2);
  $("#controls").innerHTML = controlDefs
    .map(
      ([key, label, min, max, step], i) =>
        `<label class="control"><span class="row">${label}<output id="value-${i}">${Number(settings[key] ?? min).toFixed(step === 1 ? 0 : 3)}</output></span><input data-key="${key}" id="control-${i}" type="range" min="${min}" max="${max}" step="${step}" value="${settings[key] ?? min}"></label>`,
    )
    .join("");
  for (const [i, input] of [
    ...document.querySelectorAll<HTMLInputElement>("#controls input"),
  ].entries())
    input.oninput = () => {
      settings[input.dataset.key!] = Number(input.value);
      $(`#value-${i}`).textContent = Number(input.value).toFixed(
        input.step === "1" ? 0 : 3,
      );
      engine.updateLayer(selectedLayer, settings);
      persist();
      if (input.dataset.key !== "Render Density") parameterPaint();
    };
}
function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
async function renderFrame(width: number, downloadResult = true) {
  pause();
  hidePaint();
  const wasExporting = exporting;
  exporting = true;
  for (const selector of [".toolbar", ".sidebar", ".transport"])
    $(selector).setAttribute("inert", "");
  try {
    await seek(position);
    const found = frameAt(project!, position, scope);
    if (!found) throw new Error("Choose a frame containing a shot.");
    applyPaintSettings(true);
    const blob = await engine.exportPng(width, 16, true, (done, total) => {
      $("#render-progress").textContent =
        `Frame ${position} · sample ${done}/${total}`;
    });
    if (downloadResult)
      download(blob, `${found.shot.id}_${found.frame}_${width}.png`);
    $("#render-progress").textContent = "Frame rendered";
    return blob;
  } finally {
    applyPaintSettings(false);
    exporting = wasExporting;
    for (const selector of [".toolbar", ".sidebar", ".transport"])
      $(selector).removeAttribute("inert");
    if (!exporting) void seek(position);
  }
}
async function post(url: string, value: unknown) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? "Render request failed");
  return data;
}
async function outputCanvas(width: number, height: number, image?: Blob) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "#000";
  context.fillRect(0, 0, width, height);
  if (image) {
    const bitmap = await createImageBitmap(image);
    const scale = Math.min(width / bitmap.width, height / bitmap.height);
    const w = bitmap.width * scale,
      h = bitmap.height * scale;
    context.drawImage(bitmap, (width - w) / 2, (height - h) / 2, w, h);
    bitmap.close();
  }
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob(
      (blob) =>
        blob ? resolve(blob) : reject(new Error("Frame compositing failed")),
      "image/png",
    ),
  );
}
async function renderClip(
  limit?: number,
  widthOverride?: number,
  samples = 16,
) {
  hidePaint();
  if (exporting || !project) return;
  pause();
  exporting = true;
  cancel = false;
  const initial = position,
    oldWidth = engine.canvas.width;
  const [start, end] = range(),
    width =
      widthOverride ?? Number($<HTMLSelectElement>("#output-width").value);
  const size = scope
    ? project.shots.find((s) => s.id === scope)!.resolution
    : project.edit.resolution;
  const height = Math.round((width * size[1]) / size[0]);
  for (const selector of [
    ".toolbar",
    ".sidebar",
    "#shot",
    "#timeline",
    "#frame",
    "#play",
    "#prev",
    "#next",
    "#export",
    "#refresh",
  ])
    $(selector).setAttribute("inert", "");
  $("#cancel").classList.remove("hidden");
  $(".sidebar").removeAttribute("inert");
  const disabled = new Map<
    HTMLInputElement | HTMLButtonElement | HTMLSelectElement,
    boolean
  >();
  for (const input of document.querySelectorAll<
    HTMLInputElement | HTMLButtonElement | HTMLSelectElement
  >(".sidebar input,.sidebar button,.sidebar select"))
    if (input.id !== "cancel") {
      disabled.set(input, input.disabled);
      input.disabled = true;
    }
  let job: any;
  let failure = "";
  try {
    job = await post("/__bridge/renders", {
      width,
      height,
      fps: fps(),
      start,
      audio: scope
        ? []
        : project.edit.audio.map((track) => ({
            ...track,
            asset: new URL(asset(track.asset)).pathname.slice(
              "/bridge/".length,
            ),
          })),
    });
    let count = 0;
    for (
      let frame = start;
      frame <= end && (!limit || count < limit);
      frame++
    ) {
      await seek(frame);
      const found = frameAt(project, frame, scope);
      $("#render-progress").textContent =
        `Frame ${frame - start + 1}/${end - start + 1} · ${width} px`;
      let blob = found
        ? await engine.exportPng(width, samples, false, (done, total) => {
            $("#render-progress").textContent =
              `Frame ${frame - start + 1}/${end - start + 1} · sample ${done}/${total} · ${width} px`;
          })
        : await outputCanvas(width, height);
      if (found && engine.canvas.height !== height)
        blob = await outputCanvas(width, height, blob);
      const response = await fetch(
        `/__bridge/renders/${job.id}/frames/${count}`,
        {
          method: "POST",
          headers: { "Content-Type": "image/png" },
          body: blob,
        },
      );
      if (!response.ok) throw new Error((await response.json()).error);
      count++;
      if (cancel) break;
    }
    await post(`/__bridge/renders/${job.id}/finish`, {});
    for (let tries = 0; tries < 400; tries++) {
      const result = await json(`/__bridge/renders/${job.id}`);
      if (result.status === "failed") throw new Error(result.error);
      if (result.status === "complete") {
        $("#render-progress").innerHTML =
          `${count} frames rendered · <a href="${result.video}" download="Simple-Blender.mp4">Download MP4 ↓</a>`;
        return result;
      }
      $("#render-progress").textContent = `Encoding ${count} painted frames…`;
      await new Promise((r) => setTimeout(r, 1000));
    }
    throw new Error(
      "Encoding is still running. Frames are preserved in local/bridge-renders.",
    );
  } catch (e) {
    failure = errorMessage(e);
    status(errorMessage(e), true);
    throw e;
  } finally {
    engine.renderQuality = false;
    applyPaintSettings(false);
    engine.resize(oldWidth);
    for (const selector of [
      ".toolbar",
      ".sidebar",
      "#shot",
      "#timeline",
      "#frame",
      "#play",
      "#prev",
      "#next",
      "#export",
      "#refresh",
    ])
      $(selector).removeAttribute("inert");
    $("#cancel").classList.add("hidden");
    for (const [input, wasDisabled] of disabled) input.disabled = wasDisabled;
    exporting = false;
    await seek(initial);
    if (failure) {
      status(failure, true);
      $("#render-progress").textContent =
        "Render failed · completed frames are preserved.";
    }
  }
}
async function refresh(force = false) {
  if (exporting) return;
  const previousProject = project;
  const previousScope = scope;
  try {
    const next = parseProject(await json(projectRoot + "project.json"));
    $("#connection").textContent = "Connected · watching Blender";
    if (!force && project?.revision === next.revision) return;
    const previous = project?.revision;
    project = next;
    if (scope && !project.shots.some((s) => s.id === scope)) scope = null;
    configure();
    await seek(position);
    if (previous && previous !== next.revision)
      status("Updated from Blender · paint settings preserved");
  } catch (e) {
    project = previousProject;
    scope = previousScope;
    if (project) configure();
    if (!project) {
      $("#load-message").textContent =
        "Push your project from Blender’s Simple Blender sidebar to start the preview.";
      status(errorMessage(e), true);
    } else
      status(
        "Update rejected; keeping the current preview. " + errorMessage(e),
        true,
      );
  }
}

$("#shot").onchange = () => {
  if (exporting) return;
  pause();
  scope = $<HTMLSelectElement>("#shot").value || null;
  configure();
  void seek(range()[0]);
};
$("#play").onclick = () => {
  if (exporting) return;
  if (playing) {
    pause();
    return;
  }
  playing = true;
  lastTick = performance.now();
  carry = 0;
  $("#play").textContent = "Ⅱ";
  $("#play").setAttribute("aria-label", "Pause");
  syncAudio();
};
$("#prev").onclick = () => {
  if (exporting) return;
  pause();
  void seek(position - 1);
};
$("#next").onclick = () => {
  if (exporting) return;
  pause();
  void seek(position + 1);
};
for (const selector of ["#timeline", "#frame"])
  $<HTMLInputElement>(selector).oninput = () => {
    if (exporting) return;
    pause();
    void seek(Number($<HTMLInputElement>(selector).value));
  };
$("#source").onclick = () => {
  desiredView = "source";
  $("#source").classList.add("active");
  $("#paint").classList.remove("active");
  void seek(position);
};
$("#paint").onclick = () => {
  desiredView = "paint";
  $("#paint").classList.add("active");
  $("#source").classList.remove("active");
  void seek(position);
};
$("#quality").onchange = () => {
  void seek(position);
};
$("#refresh").onclick = () => void refresh(true);
$("#layer").onchange = () => {
  selectedLayer = $<HTMLSelectElement>("#layer").value;
  drawControls();
};
$<HTMLInputElement>("#emboss").oninput = () => {
  base.post.embossStrength = Number($<HTMLInputElement>("#emboss").value);
  $("#emboss-value").textContent = base.post.embossStrength.toFixed(2);
  engine.updatePost(base.post);
  persist();
  parameterPaint();
};
$("#export").onclick = async () => {
  if (exporting) return;
  exporting = true;
  try {
    await renderFrame(Number($<HTMLSelectElement>("#output-width").value));
  } catch (e) {
    status(errorMessage(e), true);
  } finally {
    exporting = false;
    void seek(position);
  }
};
$("#save-preset").onclick = () =>
  download(
    new Blob(
      [
        JSON.stringify(
          {
            schema: "simple-blender-paint/1",
            renderLook,
            layers: Object.fromEntries(layerSettings),
            post: base.post,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
    "Simple-Blender-paint.json",
  );
$("#load-preset").onclick = () => $<HTMLInputElement>("#preset-file").click();
$("#preset-file").onchange = async () => {
  const file = $<HTMLInputElement>("#preset-file").files?.[0];
  if (!file) return;
  try {
    const p = JSON.parse(await file.text());
    if (p.schema !== "simple-blender-paint/1")
      throw new Error("Choose a Simple Blender paint preset.");
    const presetLook = p.renderLook ?? "s013";
    if (!isRenderLook(presetLook))
      throw new Error("Unknown paint style in preset.");
    if (presetLook !== renderLook) await changeLook(presetLook);
    for (const [name, settings] of layerSettings) {
      if (p.layers[name]) {
        for (const [key, , min, max] of controlDefs) {
          const value = p.layers[name][key];
          if (
            typeof value === "number" &&
            Number.isFinite(value) &&
            value >= min &&
            value <= max
          )
            settings[key] = value;
        }
        engine.updateLayer(name, settings);
      }
    }
    if (
      p.post &&
      Number.isFinite(p.post.embossStrength) &&
      p.post.embossStrength >= 0 &&
      p.post.embossStrength <= 2
    ) {
      base.post.embossStrength = p.post.embossStrength;
      engine.updatePost(base.post);
    }
    drawControls();
    persist();
    await seek(position);
  } catch (e) {
    status(errorMessage(e), true);
  }
};

async function changeLook(next: RenderLook) {
  if (exporting) return;
  pause();
  persist();
  if (next !== "s013") await engine.loadOriginalCanvas();
  renderLook = next;
  loadLook();
  engine.updatePost(base.post);
  applyRoles();
  engine.invalidateLiveScene();
  layerOptions();
  drawControls();
  applyPaintSettings(false);
  persist();
  await seek(position);
}
$("#render-look").onchange = () => {
  const next = $<HTMLSelectElement>("#render-look").value;
  if (isRenderLook(next))
    void changeLook(next).catch((e) => status(errorMessage(e), true));
};

async function initialize() {
  base = await json("/shot/shot.json");
  sourceShot = structuredClone(base);
  loadLook();
  engine = new PaintEngine($<HTMLCanvasElement>("#canvas"), base);
  engine.renderQuality = false;
  engine.interactivePreview = true;
  engine.resize(960);
  await engine.loadLive((message) => {
    $("#load-message").textContent = message;
  });
  engine.setMode("source");
  $("#source").classList.add("active");
  $("#paint").classList.remove("active");
  applyPaintSettings(false);
  selectedLayer = layerSettings.has("Red") ? "Red" : base.layers[0].name;
  layerOptions();
  drawControls();
  await refresh(true);
  setTimeout(() => {
    if (project && !exporting)
      for (const shot of project.shots.slice(0, 3))
        void load(shot).catch(() => {});
  }, 100);
  engine.canvas.addEventListener("webglcontextrestored", () =>
    previewCache.clear(),
  );
  setInterval(() => {
    if (!loading && !exporting) void refresh();
  }, 1500);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !exporting) void refresh();
  });
  requestAnimationFrame(tick);
}
function tick(now: number) {
  requestAnimationFrame(tick);
  if (!playing || loading || exporting || !project) return;
  carry += ((now - lastTick) * fps()) / 1000;
  lastTick = now;
  if (carry >= 1) {
    const step = Math.floor(carry);
    carry -= step;
    const next = position + step;
    if (next > range()[1]) {
      pause();
      void seek(range()[0]);
    } else void seek(next);
  }
}
$("#render-clip").onclick = () => void renderClip().catch(() => {});
$("#cancel").onclick = () => {
  cancel = true;
  $("#render-progress").textContent = "Stopping after this frame…";
};

(window as any).simpleBridge = {
  state: () => ({
    renderLook,
    revision: project?.revision,
    scope,
    position,
    loadedKey,
    view: desiredView,
    displayedView,
    previewResolution:
      displayedView === "paint"
        ? [paintCanvas.width, paintCanvas.height]
        : [engine?.canvas.width, engine?.canvas.height],
    paintPending:
      desiredView === "paint" &&
      (paintPreview.busy || paintTimer !== undefined),
    paintWorking: paintPreview.busy,
    playing,
    loading,
    exporting,
    shots: project?.shots.map((s) => s.id),
    camera: engine?.camera.matrixWorld.toArray(),
    projection: engine?.camera.projectionMatrix.toArray(),
    heroRoots: [...nodeMap]
      .filter(
        ([name]) =>
          name.endsWith(".Red.Control") || name.endsWith(".Black.Control"),
      )
      .map(([name, node]) => ({
        name,
        position: node.getWorldPosition(new T.Vector3()).toArray(),
      })),
    forearms: (() => {
      const result: { name: string; quaternion: number[] }[] = [];
      activeGltf?.scene.traverse((node) => {
        if (
          (node as T.Bone).isBone &&
          node.name.toLowerCase().includes("forearm")
        )
          result.push({
            name: node.name,
            quaternion: node.quaternion.toArray(),
          });
      });
      return result;
    })(),
    crowds: activeMetadata?.crowds.map((c) => ({
      prefix: c.prefix,
      count: c.frames[0].agents.length,
    })),
    nativeSources: engine?.nativeSeedRevision,
    preview: {
      ...previewStats,
      worker: paintPreview.stats,
      entries: previewCache.size,
      bytes: previewCache.bytes,
      models: models.size,
    },
    layers: Object.fromEntries(layerSettings),
    post: base?.post,
    nativeRoles: [...(engine?.roleMap ?? [])].map(([mesh, role]) => [
      mesh.name,
      role,
    ]),
    graphics: engine?.graphicsInfo(),
    contextLost: engine?.renderer.getContext().isContextLost(),
  }),
  seek: async (frame: number, shotId: string | null = scope) => {
    pause();
    scope = shotId;
    configure();
    await seek(frame);
  },
  look: changeLook,
  refresh: () => refresh(true),
  view: async (mode: "source" | "paint") => {
    desiredView = mode;
    $("#paint").classList.toggle("active", mode === "paint");
    $("#source").classList.toggle("active", mode === "source");
    await seek(position);
  },
  render: async (width = 960) => {
    const blob = await renderFrame(width, false);
    return { size: blob.size, type: blob.type };
  },
  renderClip,
  inspect: () => ({
    lights: engine.scene.children.flatMap((o) => {
      const a: any[] = [];
      o.traverse((n) => {
        if ((n as T.Light).isLight)
          a.push({
            name: n.name,
            intensity: (n as T.Light).intensity,
            color: (n as T.Light).color.toArray(),
          });
      });
      return a;
    }),
    materials: [...materialMap].map(([name, materials]) => ({
      name,
      colors: materials.map((m) =>
        (m as T.MeshStandardMaterial).color?.toArray(),
      ),
    })),
    meshes: engine.roleMap.size,
  }),
  diagnostics: (compact = true) => engine.exportDiagnostics(compact),
};
void initialize().catch((e) => {
  $("#load-message").textContent = errorMessage(e);
  status(errorMessage(e), true);
});
