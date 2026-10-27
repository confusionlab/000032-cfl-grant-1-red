import * as T from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { canonical, type MotionInfo } from "./retarget.ts";
import "./style.css";

interface SourceFile {
  filename: string;
  url: string;
  bytes?: number;
  status?: string;
}
interface Entry {
  id: string;
  title?: string;
  description?: string;
  source?: string;
  sourceUrl?: string;
  licenseUrl?: string;
  credit?: string;
  curation?: { reason: string };
  performer: string;
  dance: string;
  date: string;
  tags: string[];
  files: Record<string, SourceFile>;
}
interface Catalog {
  clips: Entry[];
  recordedEntries: number;
  library: string;
  token: string;
  download: { total: number; complete: number; bytes: number };
}
interface SavedRange {
  id: string;
  start: number;
  end: number;
  label: string;
  inPlace: boolean;
}
const $ = <E extends HTMLElement>(selector: string) =>
  document.querySelector<E>(selector)!;
const esc = (s: string) =>
  s.replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ]!,
  );
const time = (frames: number, fps = 30) =>
  `${Math.floor(frames / fps / 60)}:${((frames / fps) % 60).toFixed(2).padStart(5, "0")}`;
const human = (s: string) => s.replaceAll("_", " ").replace(/-0?1$/, "");
const badge = (entry: Entry) =>
  entry.title ||
  entry.tags.filter((t) => !["version", "2"].includes(t)).join(" · ") ||
  "Contemporary";
$("#app").innerHTML = `<main class="library-app">
  <header class="topbar"><a class="brand" href="/mocap.html"><span class="brand-mark">r<span>·</span></span><span>RED <span class="brand-light">/ MOTION LIBRARY</span></span></a><div class="top-meta"><a href="/duets.html">Duet samples</a><span class="live-dot"></span><span id="collection-state">Connecting to your collection</span><a href="/" id="folder-link" title="Private library location">Private collection ↗</a></div></header>
  <aside class="library"><div class="library-heading"><div><span class="eyebrow">THE COLLECTION</span><h1>Find a movement.</h1></div><span class="count" id="count">—</span></div>
    <label class="search"><span>⌕</span><input id="search" type="search" placeholder="Search dance, mood, performer…" aria-label="Search motions"><kbd>/</kbd></label>
    <div class="filters"><select id="performer" aria-label="Filter by performer"><option value="">All performers</option></select><select id="mood" aria-label="Filter by mood"><option value="">All moods & styles</option></select><select id="source" aria-label="Filter by source"><option value="">All sources</option></select></div>
    <div class="library-tabs"><button id="all" class="active">All motions</button><button id="favorites">★ Favorites</button><button id="saved-tab">Saved ranges</button></div>
    <div id="motion-list" class="motion-list" aria-label="Motion captures"></div><footer class="library-credit"><span id="source-credit">Original source credits retained</span><br><a id="source-license" href="https://dancedb.cs.ucy.ac.cy/main/performances" target="_blank" rel="noreferrer">Source &amp; usage terms</a></footer>
  </aside>
  <section class="workspace"><div class="clip-heading"><div><span class="eyebrow" id="clip-performer">DANCE, THROUGH RED</span><h2 id="clip-title">Choose a motion</h2><p id="clip-subtitle">Original performances. A new point of view.</p><p id="curation-note" class="curation-note" hidden></p></div><button id="favorite" class="icon-button" aria-label="Favorite this motion" title="Favorite this motion">☆</button></div>
    <div class="stage" id="stage"><canvas id="viewport" aria-label="Red motion preview"></canvas><div class="stage-label"><span class="live-dot"></span>RED / LIVE 3D</div><div class="view-tools"><button id="reset-view">Reset view</button><label><input type="checkbox" id="skeleton"> Skeleton</label><label><input type="checkbox" id="in-place"> In place</label></div><div id="loading" class="loading">Loading Red…</div><div class="stage-hint">Drag to orbit · Scroll to zoom</div></div>
    <section class="transport"><div class="playback"><div class="play-buttons"><button id="back" aria-label="Previous frame">‹</button><button id="play" class="play-button" aria-label="Play or pause" disabled>▶</button><button id="forward" aria-label="Next frame">›</button><output id="playhead-time">0:00.00</output><span class="muted" id="total-time">/ 0:00.00</span></div><div class="play-options"><label>Speed <select id="speed" aria-label="Playback speed"><option value="0.25">0.25×</option><option value="0.5">0.5×</option><option value="0.75">0.75×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option></select></label><label><input type="checkbox" id="loop" checked> Loop selection</label></div></div>
      <div class="timeline"><canvas id="motion-wave" aria-hidden="true"></canvas><div id="range-band"></div><div id="cursor"></div><input type="range" id="scrubber" min="0" max="1" value="0" step="1" aria-label="Playhead frame" disabled></div>
      <div class="timeline-labels"><span>0:00</span><span id="frame-state">—</span><span id="end-label">—</span></div>
    </section><details class="reference"><summary>Original performance video <span>Reference from DanceDB</span></summary><video id="reference-video" controls preload="none"></video></details>
  </section>
  <aside class="selection-panel"><span class="eyebrow">MAKE IT YOURS</span><h2>Keep the good part.</h2><p class="panel-intro">Mark a passage, watch it loop, then bring it into your animation.</p>
    <div class="range-summary"><span>SELECTED PASSAGE</span><strong id="range-duration">—</strong><span id="range-frames">Mark the beginning and end</span></div>
    <div class="range-fields"><label>IN <span id="in-time">0:00.00</span><input type="number" id="range-in" min="0" value="0" step="1" aria-label="Selection start frame"><button id="mark-in">Set at playhead <kbd>I</kbd></button></label><label>OUT <span id="out-time">0:00.00</span><input type="number" id="range-out" min="0" value="0" step="1" aria-label="Selection end frame"><button id="mark-out">Set at playhead <kbd>O</kbd></button></label></div>
    <div class="range-slider"><label>Start<input type="range" id="in-slider" min="0" max="1" value="0" aria-label="Selection start handle"></label><label>End<input type="range" id="out-slider" min="0" max="1" value="1" aria-label="Selection end handle"></label></div>
    <button id="watch-range" class="secondary">↻ Watch selection</button><button id="save-range" class="text-button">＋ Save this range</button>
    <div class="send-block"><button id="send" class="primary" disabled>Copy to Cascadeur <span>↗</span></button><button id="export" class="secondary" disabled>Download selected FBX</button><p>Opens the passage on Red in its own Cascadeur tab, ready to paste into your scene.</p><a id="download-result" hidden>Download selected FBX ↗</a></div>
    <div id="status" class="status" role="status" aria-live="polite">Loading your library…</div><details class="paste-help"><summary>How to paste into my scene</summary><p>Switch to your scene, select one of Red’s AutoPosing controllers and the destination interval, then use <strong>Edit → Retargeting paste</strong>. Select the same number of frames to retain timing. This also works when Red is in a scene with other characters.</p><p>Cascadeur can adjust limb poses when it builds the editing rig. The exact preview FBX and a Reference.casc are also saved in the selection folder.</p></details>
    <footer class="shortcuts"><kbd>Space</kbd> Play / pause <span>·</span> <kbd>← →</kbd> Step</footer>
  </aside></main>`;

let catalog: Catalog,
  current: Entry | undefined,
  info: MotionInfo | undefined,
  motion: T.AnimationClip | undefined;
let mixer: T.AnimationMixer,
  model: T.Group,
  skeleton: T.SkeletonHelper | undefined;
let playing = false,
  frame = 0,
  start = 0,
  end = 0,
  position = 0,
  loadSequence = 0,
  busy = false,
  tab = "all";
const readStored = <V>(key: string, fallback: V): V => {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
};
const favorites = new Set<string>(readStored("red-motion-favorites", []));
let ranges = readStored<SavedRange[]>("red-motion-ranges", []);
const renderer = new T.WebGLRenderer({
  canvas: $<HTMLCanvasElement>("#viewport"),
  antialias: true,
});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = T.SRGBColorSpace;
renderer.toneMapping = T.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.25;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = T.PCFShadowMap;
const scene = new T.Scene();
scene.background = new T.Color("#191a1d");
scene.fog = new T.Fog("#191a1d", 9, 24);
const camera = new T.PerspectiveCamera(36, 1, 0.01, 100);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.maxDistance = 18;
orbit.minDistance = 0.6;
orbit.maxPolarAngle = Math.PI * 0.92;
scene.add(new T.HemisphereLight(0xf2e9e3, 0x474656, 2.6));
const key = new T.DirectionalLight(0xffe9dd, 4);
key.position.set(3, 6, 4);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.camera.left = -5;
key.shadow.camera.right = 5;
key.shadow.camera.top = 5;
key.shadow.camera.bottom = -5;
key.shadow.bias = -0.0001;
scene.add(key);
const rim = new T.DirectionalLight(0xaaaaff, 2);
rim.position.set(-4, 2, -3);
scene.add(rim);
const floor = new T.Mesh(
  new T.PlaneGeometry(200, 200),
  new T.MeshStandardMaterial({ color: 0x252629, roughness: 0.98 }),
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.012;
floor.receiveShadow = true;
scene.add(floor);
const grid = new T.GridHelper(20, 40, 0x454349, 0x333338);
grid.position.y = -0.01;
scene.add(grid);
function resetView() {
  camera.position.set(2.5, 1.8, 3.7);
  orbit.target.set(0, 0.85, 0);
  orbit.update();
}
resetView();
new ResizeObserver(() => {
  const box = $("#stage").getBoundingClientRect();
  renderer.setSize(box.width, box.height, false);
  camera.aspect = box.width / box.height;
  camera.updateProjectionMatrix();
  drawWave();
}).observe($("#stage"));
const status = (message: string, error = false) => {
  $("#status").textContent = message;
  $("#status").classList.toggle("error", error);
};
const persist = () => {
  try {
    localStorage.setItem(
      "red-motion-favorites",
      JSON.stringify([...favorites]),
    );
    localStorage.setItem("red-motion-ranges", JSON.stringify(ranges));
  } catch {
    status("Browser storage is full; this range is not saved.", true);
  }
};
function renderList() {
  if (!catalog) return;
  const q = $<HTMLInputElement>("#search").value.toLowerCase(),
    performer = $<HTMLSelectElement>("#performer").value,
    mood = $<HTMLSelectElement>("#mood").value,
    source = $<HTMLSelectElement>("#source").value;
  const matches = catalog.clips.filter(
    (c) =>
      (!q ||
        [
          c.id,
          c.title ?? "",
          c.description ?? "",
          c.source ?? "DanceDB",
          c.performer,
          ...c.tags,
        ]
          .join(" ")
          .toLowerCase()
          .includes(q)) &&
      (!performer || c.performer === performer) &&
      (!mood || c.tags.includes(mood)) &&
      (!source || (c.source ?? "DanceDB") === source) &&
      (tab !== "favorites" || favorites.has(c.id)),
  );
  $("#count").textContent = String(matches.length);
  const list = $("#motion-list");
  list.replaceChildren();
  const make = (entry: Entry, range?: SavedRange) => {
    const button = document.createElement("button");
    button.className =
      "motion-item" + (current?.id === entry.id ? " selected" : "");
    button.dataset.clipId = entry.id;
    button.innerHTML = `<span class="motion-glyph">${esc(
      entry.performer
        .split(" ")
        .map((s) => s[0])
        .slice(0, 2)
        .join(""),
    )}</span><span class="motion-copy"><strong>${esc(range?.label ?? badge(entry))}</strong><span>${esc(entry.performer)}</span><small>${range ? `${time(range.start)} – ${time(range.end)}` : esc(human(entry.id).replace(entry.performer, "").trim())}</small></span><span class="motion-star">${favorites.has(entry.id) ? "★" : "↗"}</span>`;
    button.onclick = () => void choose(entry, range);
    list.append(button);
  };
  if (tab === "saved") {
    for (const range of ranges) {
      const entry = matches.find((c) => c.id === range.id);
      if (entry) make(entry, range);
    }
  } else for (const entry of matches) make(entry);
  if (!list.childElementCount)
    list.innerHTML = '<p class="empty-list">No motions here yet.</p>';
}
function lock() {
  const unavailable = !motion || busy;
  for (const id of [
    "send",
    "export",
    "play",
    "scrubber",
    "save-range",
    "watch-range",
    "mark-in",
    "mark-out",
    "range-in",
    "range-out",
    "in-slider",
    "out-slider",
  ])
    $<HTMLButtonElement>("#" + id).disabled = unavailable;
}
async function choose(entry: Entry, range?: SavedRange) {
  const sequence = ++loadSequence;
  playing = false;
  motion = undefined;
  info = undefined;
  current = entry;
  lock();
  renderList();
  $("#loading").hidden = false;
  $("#loading").textContent = "Preparing this performance on Red…";
  $("#clip-performer").textContent = entry.performer.toUpperCase();
  $("#clip-title").textContent = range?.label ?? badge(entry);
  $("#clip-subtitle").textContent = [
    entry.description ?? human(entry.id),
    entry.source,
    entry.date,
  ]
    .filter(Boolean)
    .join(" · ");
  $("#curation-note").textContent = entry.curation?.reason ?? "";
  $("#curation-note").hidden = !entry.curation;
  $("#source-credit").textContent = entry.credit ?? entry.performer;
  const sourceLink = $<HTMLAnchorElement>("#source-license");
  sourceLink.href =
    entry.licenseUrl ?? "https://dancedb.cs.ucy.ac.cy/main/performances";
  sourceLink.textContent = `${entry.source ?? "DanceDB"} · source & usage terms ↗`;
  $("#favorite").textContent = favorites.has(entry.id) ? "★" : "☆";
  $("#favorite").setAttribute("aria-pressed", String(favorites.has(entry.id)));
  const video =
    entry.files.mp4 ?? entry.files.m4v ?? entry.files.mov ?? entry.files.avi;
  $(".reference summary span").textContent =
    entry.source === "GVHMR"
      ? "Original source video"
      : `Reference from ${entry.source ?? "DanceDB"}`;
  $<HTMLVideoElement>("#reference-video").pause();
  $<HTMLVideoElement>("#reference-video").src = video
    ? "/api/mocap/original/" + encodeURIComponent(video.filename)
    : "";
  $(".reference").hidden = !video;
  try {
    const response = await fetch(
      "/api/mocap/motion/" + encodeURIComponent(entry.id),
    );
    if (!response.ok) throw new Error((await response.json()).error);
    const data = await response.json();
    if (sequence !== loadSequence) return;
    info = data.info;
    motion = T.AnimationClip.parse(data.clip);
    mixer.stopAllAction();
    mixer.uncacheRoot(model);
    const action = mixer.clipAction(motion);
    action.setLoop(T.LoopOnce, 1);
    action.clampWhenFinished = true;
    action.play();
    start = range?.start ?? 0;
    end = Math.min(range?.end ?? info!.frames - 1, info!.frames - 1);
    position = start;
    frame = start;
    $<HTMLInputElement>("#in-place").checked = range?.inPlace ?? false;
    for (const id of [
      "scrubber",
      "in-slider",
      "out-slider",
      "range-in",
      "range-out",
    ])
      $<HTMLInputElement>("#" + id).max = String(info!.frames - 1);
    $("#total-time").textContent = "/ " + time(info!.frames - 1, info!.fps);
    $("#end-label").textContent = time(info!.frames - 1, info!.fps);
    $("#loading").hidden = true;
    lock();
    updateRange();
    applyPose();
    drawWave();
    status(
      `${info!.mappedBones} joints retargeted · ${info!.sourceFps} fps source · ${info!.fps} fps preview & export`,
    );
  } catch (error) {
    if (sequence === loadSequence) {
      $("#loading").textContent = "This capture could not be loaded.";
      status(String(error), true);
      lock();
    }
  }
}
function applyPose() {
  if (!motion || !info) return;
  mixer.setTime(position / info.fps);
  if ($<HTMLInputElement>("#in-place").checked) {
    const hip = model.getObjectByName("mixamorigHips");
    if (hip) {
      hip.position.x = 0;
      hip.position.z = 0;
    }
  }
  frame = Math.round(position);
  $<HTMLInputElement>("#scrubber").value = String(frame);
  $("#playhead-time").textContent = time(frame, info.fps);
  $("#frame-state").textContent =
    `FRAME ${frame} / ${info.frames - 1} · ${info.fps} FPS`;
  $("#cursor").style.left = `${(position / (info.frames - 1)) * 100}%`;
  $("#play").textContent = playing ? "Ⅱ" : "▶";
}
function updateRange() {
  if (!info) return;
  start = Math.max(0, Math.min(start, info.frames - 1));
  end = Math.max(start, Math.min(end, info.frames - 1));
  for (const id of ["range-in", "in-slider"])
    $<HTMLInputElement>("#" + id).value = String(start);
  for (const id of ["range-out", "out-slider"])
    $<HTMLInputElement>("#" + id).value = String(end);
  $("#in-time").textContent = time(start, info.fps);
  $("#out-time").textContent = time(end, info.fps);
  $("#range-duration").textContent =
    `${((end - start) / info.fps).toFixed(2)} s`;
  $("#range-frames").textContent =
    `${end - start + 1} frames · ${info.fps} fps · inclusive`;
  $("#range-band").style.left = `${(start / (info.frames - 1)) * 100}%`;
  $("#range-band").style.width =
    `${((end - start) / (info.frames - 1)) * 100}%`;
}
function drawWave() {
  const canvas = $<HTMLCanvasElement>("#motion-wave"),
    context = canvas.getContext("2d")!;
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
  context.clearRect(0, 0, canvas.width, canvas.height);
  if (!motion) return;
  const track = motion.tracks.find((t) => t.name.endsWith(".position"));
  if (!track) return;
  const values = track.values;
  context.strokeStyle = "#6e6265";
  context.lineWidth = devicePixelRatio;
  context.beginPath();
  const n = values.length / 3;
  for (let x = 0; x < canvas.width; x += 3 * devicePixelRatio) {
    const i = Math.min(n - 2, Math.floor((x / canvas.width) * (n - 1)));
    const v = Math.hypot(
      values[i * 3 + 3] - values[i * 3],
      values[i * 3 + 4] - values[i * 3 + 1],
      values[i * 3 + 5] - values[i * 3 + 2],
    );
    const h = (Math.min(0.9, 0.12 + v * 15) * canvas.height) / 2;
    context.moveTo(x, canvas.height / 2 - h);
    context.lineTo(x, canvas.height / 2 + h);
  }
  context.stroke();
}
function togglePlay() {
  if (!motion) return;
  if (!playing && (position >= end || position < start)) position = start;
  playing = !playing;
  applyPose();
}
$("#play").onclick = togglePlay;
$("#back").onclick = () => {
  playing = false;
  position = Math.max(0, frame - 1);
  applyPose();
};
$("#forward").onclick = () => {
  if (info) {
    playing = false;
    position = Math.min(info.frames - 1, frame + 1);
    applyPose();
  }
};
$("#scrubber").oninput = () => {
  position = Number($<HTMLInputElement>("#scrubber").value);
  applyPose();
};
for (const id of ["range-in", "in-slider"])
  $("#" + id).oninput = () => {
    const v = Number($<HTMLInputElement>("#" + id).value);
    if (Number.isFinite(v)) {
      start = Math.round(v);
      if (start > end) end = start;
      updateRange();
    }
  };
for (const id of ["range-out", "out-slider"])
  $("#" + id).oninput = () => {
    const v = Number($<HTMLInputElement>("#" + id).value);
    if (Number.isFinite(v)) {
      end = Math.round(v);
      if (end < start) start = end;
      updateRange();
    }
  };
$("#mark-in").onclick = () => {
  start = frame;
  if (start > end) end = start;
  updateRange();
};
$("#mark-out").onclick = () => {
  end = frame;
  if (end < start) start = end;
  updateRange();
};
$("#watch-range").onclick = () => {
  if (motion) {
    position = start;
    playing = true;
    applyPose();
  }
};
$("#in-place").onchange = applyPose;
$("#skeleton").onchange = () => {
  if (skeleton) skeleton.visible = $<HTMLInputElement>("#skeleton").checked;
};
$("#reset-view").onclick = resetView;
$("#favorite").onclick = () => {
  if (!current) return;
  if (favorites.has(current.id)) favorites.delete(current.id);
  else favorites.add(current.id);
  persist();
  $("#favorite").textContent = favorites.has(current.id) ? "★" : "☆";
  $("#favorite").setAttribute(
    "aria-pressed",
    String(favorites.has(current.id)),
  );
  renderList();
};
$("#save-range").onclick = () => {
  if (!current || !info) return;
  const range = {
    id: current.id,
    start,
    end,
    inPlace: $<HTMLInputElement>("#in-place").checked,
    label: `${badge(current)} · ${time(start, info.fps)}–${time(end, info.fps)}`,
  };
  ranges = ranges.filter(
    (r) => !(r.id === range.id && r.start === start && r.end === end),
  );
  ranges.unshift(range);
  persist();
  renderList();
  status("Range saved. Find it under Saved ranges.");
};
for (const id of ["search", "performer", "mood", "source"])
  $("#" + id).addEventListener(
    id === "search" ? "input" : "change",
    renderList,
  );
for (const [id, value] of [
  ["all", "all"],
  ["favorites", "favorites"],
  ["saved-tab", "saved"],
])
  $("#" + id).onclick = () => {
    tab = value;
    for (const item of document.querySelectorAll(".library-tabs button"))
      item.classList.toggle("active", item.id === id);
    renderList();
  };
async function send(cascadeur: boolean) {
  if (!current || !info || busy) return;
  busy = true;
  playing = false;
  lock();
  $("#download-result").hidden = true;
  const selection = { id: current.id, start, end };
  try {
    const response = await fetch("/api/mocap/export", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Motion-Token": catalog.token,
      },
      body: JSON.stringify({
        id: current.id,
        start,
        end,
        inPlace: $<HTMLInputElement>("#in-place").checked,
        cascadeur,
      }),
    });
    let job = await response.json();
    if (!response.ok) throw new Error(job.error);
    status(job.message);
    const deadline = Date.now() + 600000;
    while (job.status === "running") {
      await new Promise((resolve) => setTimeout(resolve, 800));
      if (Date.now() > deadline)
        throw new Error(
          "Export is still running. Check the Selections folder before sending again.",
        );
      const poll = await fetch("/api/mocap/jobs/" + job.id);
      job = await poll.json();
      status(job.message);
    }
    const link = $<HTMLAnchorElement>("#download-result");
    if (job.file) {
      link.href = job.file;
      link.download = `${selection.id}-${selection.start}-${selection.end}.fbx`;
      link.hidden = false;
    }
    if (job.status !== "completed") throw new Error(job.message);
    if (!cascadeur) link.click();
    status(job.message);
  } catch (error) {
    status(String(error), true);
  } finally {
    busy = false;
    lock();
    applyPose();
  }
}
$("#send").onclick = () => void send(true);
$("#export").onclick = () => void send(false);
document.addEventListener("keydown", (event) => {
  if (
    (event.target as HTMLElement).matches("input,select,textarea") ||
    event.ctrlKey ||
    event.metaKey ||
    event.altKey
  )
    return;
  if (event.code === "Space") {
    event.preventDefault();
    togglePlay();
  } else if (event.key.toLowerCase() === "i") $("#mark-in").click();
  else if (event.key.toLowerCase() === "o") $("#mark-out").click();
  else if (event.key === "ArrowLeft") {
    event.preventDefault();
    $("#back").click();
  } else if (event.key === "ArrowRight") {
    event.preventDefault();
    $("#forward").click();
  } else if (event.key === "/") {
    event.preventDefault();
    $("#search").focus();
  }
});
let previous = performance.now();
function animate(now: number) {
  requestAnimationFrame(animate);
  const dt = Math.min((now - previous) / 1000, 0.1);
  previous = now;
  if (playing && info) {
    position += dt * info.fps * Number($<HTMLSelectElement>("#speed").value);
    const loop = $<HTMLInputElement>("#loop").checked;
    const limit = loop ? end : info.frames - 1;
    if (position > limit) {
      if (loop) position = start;
      else {
        position = limit;
        playing = false;
      }
    }
    applyPose();
  }
  orbit.update();
  renderer.render(scene, camera);
}
requestAnimationFrame(animate);
async function bootstrap() {
  try {
    const [response, gltf] = await Promise.all([
      fetch("/api/mocap/catalog"),
      new GLTFLoader().loadAsync("/api/mocap/model"),
    ]);
    if (!response.ok)
      throw new Error(
        "The local library server is unavailable. Start Motion Library.",
      );
    catalog = await response.json();
    model = gltf.scene;
    model.traverse((object) => {
      if (object instanceof T.Mesh) {
        object.castShadow = true;
        object.receiveShadow = true;
      }
    });
    scene.add(model);
    mixer = new T.AnimationMixer(model);
    const hip = model.getObjectByName("mixamorigHips");
    if (!hip) throw new Error("The exported model does not contain Red’s rig.");
    skeleton = new T.SkeletonHelper(model);
    skeleton.visible = false;
    scene.add(skeleton);
    const state = () =>
      `${catalog.clips.length} motions · ${catalog.download.complete}/${catalog.download.total} files`;
    $("#collection-state").textContent = state();
    $("#folder-link").textContent = "Copy folder path";
    $("#folder-link").title = catalog.library;
    $("#folder-link").onclick = (event) => {
      event.preventDefault();
      void navigator.clipboard
        .writeText(catalog.library)
        .then(() => status("Private library folder path copied."))
        .catch((error) => status(String(error), true));
    };
    for (const [id, values] of [
      ["performer", [...new Set(catalog.clips.map((c) => c.performer))].sort()],
      [
        "source",
        [...new Set(catalog.clips.map((c) => c.source ?? "DanceDB"))].sort(),
      ],
      [
        "mood",
        [...new Set(catalog.clips.flatMap((c) => c.tags))]
          .filter((t) => !["version", "2"].includes(t))
          .sort(),
      ],
    ] as const) {
      for (const value of values) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = value;
        $<HTMLSelectElement>("#" + id).append(option);
      }
    }
    renderList();
    const requested = new URLSearchParams(location.search).get("motion");
    const initial =
      catalog.clips.find((c) => c.id === requested) ??
      catalog.clips.find((c) => c.id === "Ballet_Ioanna_Tacha_Piano") ??
      catalog.clips[0];
    await choose(initial);
    Object.assign(window, {
      motionLibraryState: () => ({
        id: current?.id,
        info,
        frame,
        start,
        end,
        playing,
        hip: hip.position.toArray(),
        bones: (hip as T.Bone).children.map((b) => ({
          name: b.name,
          quaternion: b.quaternion.toArray(),
        })),
      }),
    });
    setInterval(
      () =>
        void fetch("/api/mocap/catalog")
          .then((r) => r.json())
          .then((data) => {
            catalog.download = data.download;
            $("#collection-state").textContent = state();
          })
          .catch(() => {}),
      15000,
    );
  } catch (error) {
    status(String(error), true);
    $("#loading").textContent = String(error);
  }
}
void bootstrap();
