import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import "./duets.css";

interface Sample {
  id: string;
  title: string;
  style: string;
  reviewReason: string;
  frames: number;
  fps: number;
  files: { preview: string; bundle?: string; fbx?: string };
}
interface Collection {
  samples: Sample[];
  parents: number[];
  sourceUrl: string;
  licenseUrl: string;
  credit: string;
}
const $ = <E extends HTMLElement>(selector: string) =>
  document.querySelector<E>(selector)!;
$("#app").innerHTML = `<main>
  <header><a class="brand" href="/mocap.html">r<span>·</span> <b>RED <i>/ MOTION LIBRARY</i></b></a><a href="/mocap.html">Back to solo motions ↗</a></header>
  <aside><span class="eyebrow">TWO PEOPLE, ONE PHRASE</span><h1>Move together.</h1><p class="intro">Three captured duets, chosen for soft lines, shared rhythm and space between two people.</p><nav id="samples" aria-label="Duet samples"></nav><footer><strong>DD100 / Duolando</strong><p>Original paired motion capture.<br>Non-commercial use; source notice included.</p><a id="source" target="_blank" rel="noreferrer">Source &amp; credits ↗</a> · <a id="license" target="_blank" rel="noreferrer">License ↗</a></footer></aside>
  <section class="workspace"><div class="heading"><div><span class="eyebrow">THE DUET COLLECTION</span><h2 id="title">Loading the collection…</h2><p id="description"></p></div><div class="legend"><span class="follower">● Follower</span><span class="leader">● Leader</span></div></div>
    <div class="stage" id="stage"><canvas id="viewport" aria-label="Paired motion capture skeleton preview"></canvas><span class="stage-label">CAPTURED SKELETONS / ORIGINAL SPACING</span><button id="reset">Reset view</button><p class="hint">Drag to orbit · Scroll to zoom</p><div id="loading" role="status">Loading paired motion…</div></div>
    <div class="transport"><button id="previous" aria-label="Previous frame" disabled>‹</button><button id="play" aria-label="Play duet" disabled>Play</button><button id="next" aria-label="Next frame" disabled>›</button><output id="time">0:00.00</output><label class="speed">Speed <select id="speed" aria-label="Playback speed"><option value="0.25">0.25×</option><option value="0.5" selected>0.5×</option><option value="1">1× original</option></select></label></div>
    <input id="scrubber" type="range" aria-label="Duet playhead frame" min="0" max="1" step="1" value="0" disabled><div class="timeline-meta"><span id="frame">Frame 0</span><span id="duration"></span></div>
    <div class="downloads"><div><span class="eyebrow">KEEP BOTH DANCERS TOGETHER</span><p>Original 30 fps timing and shared placement.<br>Source skeletons; these samples are not yet retargeted onto Red.</p></div><div class="download-buttons"><a id="fbx" class="primary" hidden download>Download paired FBX ↗</a><a id="bundle" hidden download>Two BVHs + source notice ↓</a></div></div>
    <p id="status" class="status" role="status" aria-live="polite"></p>
  </section></main>`;

let collection: Collection;
let current: Sample | undefined;
let positions: Float32Array | undefined;
let frame = 0,
  cursor = 0,
  playing = false,
  sequence = 0;
const canvas = $<HTMLCanvasElement>("#viewport");
const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = T.SRGBColorSpace;
const scene = new T.Scene();
const camera = new T.PerspectiveCamera(36, 1, 0.01, 200);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.49;
scene.add(new T.HemisphereLight(0xffffff, 0x5c465b, 3));
const light = new T.DirectionalLight(0xffe8dd, 3);
light.position.set(3, 6, 4);
scene.add(light);
const grid = new T.GridHelper(30, 60, 0x554650, 0x302c32);
grid.position.y = -0.02;
scene.add(grid);
const spheres = new T.SphereGeometry(0.025, 12, 8);
const cylinders = new T.CylinderGeometry(0.017, 0.017, 1, 8);
const actors = [0xe9919e, 0xe4d6b7].map((color) => {
  const material = new T.MeshStandardMaterial({ color, roughness: 0.65 });
  const joints = new T.InstancedMesh(spheres, material, 22);
  const bones = new T.InstancedMesh(cylinders, material, 21);
  joints.instanceMatrix.setUsage(T.DynamicDrawUsage);
  bones.instanceMatrix.setUsage(T.DynamicDrawUsage);
  joints.frustumCulled = bones.frustumCulled = false;
  const fingers = new T.LineSegments(
    new T.BufferGeometry(),
    new T.LineBasicMaterial({ color }),
  );
  fingers.geometry.setAttribute(
    "position",
    new T.BufferAttribute(new Float32Array(33 * 6), 3),
  );
  const head = new T.Mesh(new T.SphereGeometry(0.072, 16, 12), material);
  const group = new T.Group();
  group.add(joints, bones, fingers, head);
  group.visible = false;
  scene.add(group);
  return { group, joints, bones, fingers, head };
});
const dummy = new T.Object3D(),
  a = new T.Vector3(),
  b = new T.Vector3();
const up = new T.Vector3(0, 1, 0),
  delta = new T.Vector3();
const time = (value: number) =>
  `${Math.floor(value / 60)}:${(value % 60).toFixed(2).padStart(5, "0")}`;
let viewCenter = new T.Vector3(0, 1, 0),
  viewRadius = 3;
function resetView() {
  controls.target.copy(viewCenter);
  const vertical = T.MathUtils.degToRad(camera.fov / 2);
  const direction = new T.Vector3(0.55, 0.3, 1).normalize();
  const right = new T.Vector3().crossVectors(up, direction).normalize();
  const cameraUp = new T.Vector3().crossVectors(direction, right);
  const tanY = Math.tan(vertical),
    tanX = tanY * camera.aspect;
  let distance = viewRadius;
  // Fit the actual capture in camera space, including travel and depth. Using
  // a bounding sphere needlessly shrinks the dancers in this wide viewport.
  if (positions) {
    const point = new T.Vector3();
    for (let i = 0; i < positions.length; i += 3) {
      point.fromArray(positions, i).sub(viewCenter);
      const depth = point.dot(direction);
      distance = Math.max(
        distance,
        Math.abs(point.dot(right)) / tanX + depth,
        Math.abs(point.dot(cameraUp)) / tanY + depth,
      );
    }
  }
  camera.position
    .copy(viewCenter)
    .add(direction.multiplyScalar(distance * 1.12));
  controls.update();
}
function drawFrame() {
  if (!positions || !current) return;
  actors.forEach((actor, index) => {
    const offset = (frame * 2 + index) * 55 * 3;
    const point = (joint: number, target: T.Vector3) =>
      target.fromArray(positions!, offset + joint * 3);
    for (let joint = 0; joint < 22; joint++) {
      dummy.position.copy(point(joint, a));
      dummy.quaternion.identity();
      dummy.scale.setScalar(1);
      dummy.updateMatrix();
      actor.joints.setMatrixAt(joint, dummy.matrix);
      if (joint) {
        point(collection.parents[joint], b);
        dummy.position.copy(a).add(b).multiplyScalar(0.5);
        delta.copy(a).sub(b);
        dummy.scale.set(1, delta.length(), 1);
        dummy.quaternion.setFromUnitVectors(up, delta.normalize());
        dummy.updateMatrix();
        actor.bones.setMatrixAt(joint - 1, dummy.matrix);
      }
    }
    const attribute = actor.fingers.geometry.getAttribute(
      "position",
    ) as T.BufferAttribute;
    for (let joint = 22; joint < 55; joint++) {
      point(joint, a);
      point(collection.parents[joint], b);
      attribute.setXYZ((joint - 22) * 2, a.x, a.y, a.z);
      attribute.setXYZ((joint - 22) * 2 + 1, b.x, b.y, b.z);
    }
    attribute.needsUpdate = true;
    actor.fingers.geometry.computeBoundingSphere();
    actor.joints.instanceMatrix.needsUpdate =
      actor.bones.instanceMatrix.needsUpdate = true;
    actor.head.position.copy(point(15, a));
    actor.group.visible = true;
  });
  $<HTMLInputElement>("#scrubber").value = String(frame);
  $("#time").textContent = time(frame / current.fps);
  $("#frame").textContent = `Frame ${frame} / ${current.frames - 1}`;
}
function setPlaying(value: boolean) {
  playing = value;
  $("#play").textContent = value ? "Pause" : "Play";
  $("#play").setAttribute("aria-label", value ? "Pause duet" : "Play duet");
}
async function select(sample: Sample) {
  const request = ++sequence;
  setPlaying(false);
  positions = undefined;
  current = undefined;
  actors.forEach((actor) => (actor.group.visible = false));
  for (const selector of ["#scrubber", "#play", "#previous", "#next"])
    $<HTMLButtonElement>(selector).disabled = true;
  $("#loading").hidden = false;
  $("#title").textContent = sample.title;
  $("#description").textContent = sample.reviewReason;
  $("#status").textContent = "";
  $("#time").textContent = "0:00.00";
  document.querySelectorAll<HTMLButtonElement>(".sample").forEach((button) => {
    button.classList.toggle("active", button.dataset.id === sample.id);
    button.setAttribute(
      "aria-pressed",
      String(button.dataset.id === sample.id),
    );
  });
  for (const kind of ["fbx", "bundle"] as const) {
    const anchor = $<HTMLAnchorElement>(`#${kind}`);
    anchor.hidden = !sample.files[kind];
    if (sample.files[kind]) {
      anchor.href = sample.files[kind];
      anchor.download =
        sample.id + (kind === "fbx" ? "-paired.fbx" : "-paired-bvh.zip");
    }
  }
  try {
    const response = await fetch(sample.files.preview);
    if (!response.ok) throw new Error("The paired preview is unavailable.");
    const data = new Float32Array(await response.arrayBuffer());
    if (
      data.length !== sample.frames * 2 * 55 * 3 ||
      !data.every(Number.isFinite)
    )
      throw new Error("The paired preview is incomplete.");
    if (request !== sequence) return;
    positions = data;
    current = sample;
    frame = cursor = 0;
    const bounds = new T.Box3();
    for (let i = 0; i < data.length; i += 3)
      bounds.expandByPoint(a.fromArray(data, i));
    const sphere = bounds.getBoundingSphere(new T.Sphere());
    viewCenter.copy(sphere.center);
    viewRadius = sphere.radius;
    resetView();
    drawFrame();
    $<HTMLInputElement>("#scrubber").max = String(sample.frames - 1);
    $("#duration").textContent =
      `${time((sample.frames - 1) / sample.fps)} · 30 fps original`;
    for (const selector of ["#scrubber", "#play", "#previous", "#next"])
      $<HTMLButtonElement>(selector).disabled = false;
    $("#loading").hidden = true;
    $("#status").textContent =
      "Both actors loaded. Press Play or scrub to compare the movement.";
  } catch (error) {
    if (request !== sequence) return;
    $("#loading").hidden = true;
    $("#status").textContent = String(error);
  }
}
$("#play").onclick = () => current && setPlaying(!playing);
$("#reset").onclick = resetView;
$<HTMLInputElement>("#scrubber").oninput = (event) => {
  setPlaying(false);
  frame = cursor = Number((event.target as HTMLInputElement).value);
  drawFrame();
};
function step(value: number) {
  if (!current) return;
  setPlaying(false);
  frame = cursor = Math.max(0, Math.min(current.frames - 1, frame + value));
  drawFrame();
}
$("#previous").onclick = () => step(-1);
$("#next").onclick = () => step(1);
window.addEventListener("keydown", (event) => {
  if (
    event.target instanceof HTMLElement &&
    (event.target.matches("input,select,button,a") ||
      event.target.isContentEditable)
  )
    return;
  if (event.code === "Space" && current) {
    event.preventDefault();
    setPlaying(!playing);
  }
  if (event.code === "ArrowLeft") {
    event.preventDefault();
    step(-1);
  }
  if (event.code === "ArrowRight") {
    event.preventDefault();
    step(1);
  }
});
new ResizeObserver(() => {
  const { clientWidth: width, clientHeight: height } = $("#stage");
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  if (positions) resetView();
}).observe($("#stage"));
let previousTime = performance.now();
renderer.setAnimationLoop((now) => {
  const dt = Math.min((now - previousTime) / 1000, 0.1);
  previousTime = now;
  if (playing && current) {
    cursor =
      (cursor +
        dt * current.fps * Number($<HTMLSelectElement>("#speed").value)) %
      current.frames;
    const next = Math.floor(cursor);
    if (next !== frame) {
      frame = next;
      drawFrame();
    }
  }
  controls.update();
  renderer.render(scene, camera);
});
async function start() {
  const response = await fetch("/api/mocap/duets");
  if (!response.ok)
    throw new Error(
      "Start the local Motion Library service to view duet samples.",
    );
  collection = (await response.json()) as Collection;
  if (!collection.samples.length)
    throw new Error("No duet samples are installed in this private library.");
  if (collection.parents.length !== 55)
    throw new Error("Unsupported source skeleton.");
  $<HTMLAnchorElement>("#source").href = collection.sourceUrl;
  $<HTMLAnchorElement>("#license").href = collection.licenseUrl;
  for (const sample of collection.samples) {
    const button = document.createElement("button");
    button.className = "sample";
    button.dataset.id = sample.id;
    const genre = document.createElement("span");
    genre.className = "eyebrow";
    genre.textContent = `${sample.style.toUpperCase()} / ${time((sample.frames - 1) / sample.fps)}`;
    const title = document.createElement("strong");
    title.textContent = sample.title;
    const note = document.createElement("p");
    note.textContent = sample.reviewReason;
    button.append(genre, title, note);
    button.onclick = () => void select(sample);
    $("#samples").append(button);
  }
  await select(
    collection.samples.find((s) => s.id === "Ballet_002_001") ??
      collection.samples[0],
  );
}
void start().catch((error) => {
  $("#loading").hidden = true;
  $("#title").textContent = "Duet samples";
  $("#status").textContent = String(error);
});
