import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import { createHash } from "node:crypto";
import {
  cameraClipPlan,
  cameraClipVideoFilter,
  cameraClipRenderSchedule,
  CameraClipService,
  cameraClipPlugin,
  atomicJSON,
} from "../tools/camera-clips.mjs";

const matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
function inputs() {
  const frame = {
    frame: 104,
    geometry: "input.bin",
    lighting: "input.exr",
    parts: [
      { name: "black.control.Black.body", role: 3, offset: 0, vertices: 3 },
    ],
    camera: { matrixWorld: matrix, projection: matrix },
  };
  const profile = {
    id: "original",
    label: "Original",
    fps: 24,
    resolution: [3840, 1600],
    frames: [frame],
  };
  const markId = "mark-" + "a".repeat(20);
  const review = {
    schema: "custom-paint-camera-review/1",
    editInfo: { name: "00_EDIT", fps: 12, frameRange: [51, 60] },
    edit: [
      {
        name: "Opening",
        scene: "SH010",
        start: 51,
        endExclusive: 61,
        frameStart: 48,
        sourceStart: 100,
        channel: 3,
        mute: false,
      },
    ],
    shots: [
      {
        ...frame,
        id: "opening",
        scene: "SH010",
        cameraName: "Camera",
        frameRange: [100, 112],
        fps: 24,
        resolution: [3840, 1600],
        settings: {},
        parameterMark: {
          markId,
          anchorIds: ["b".repeat(20)],
          frame: 100,
          frameRange: [100, 112],
          interpolation: "CONSTANT",
          anchors: [],
        },
      },
    ],
  };
  const preset = {
    schema: "custom-paint-preset/1",
    global: {},
    scene: {},
    layers: { Main: { Seed: 7 } },
    hiddenLayers: [],
  };
  const request = { markId, editRange: [51, 60], preset, includeAudio: true };
  return { review, profile, preset, request };
}
test("SH010 holds one Studio frame for the full trimmed duration at edit FPS", () => {
  const f = inputs(),
    plan = cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]);
  assert.equal(plan.frameCount, 10);
  assert.equal(plan.staticHold, true);
  assert.equal(plan.renderFrameCount, 1);
  assert.equal(plan.renderSourceStart, 104);
  assert.equal(plan.renderEditStart, 52);
  assert.match(cameraClipVideoFilter(plan), /tpad=stop_mode=clone:stop=9$/);
  assert.equal(plan.sourceStart, 103);
  assert.equal(plan.fps, 12);
  assert.equal(plan.width, 4096);
  assert.equal(plan.height, 1707);
  assert.equal(plan.samples, 3);
  assert.equal(plan.includeAudio, true);
  assert.equal(plan.point.parts[0].role, 2);
  f.preset.layers.Main.Seed = 99;
  assert.equal(plan.preset.layers.Main.Seed, 7);
  assert.equal(f.review.shots[0].parts[0].role, 3);
});
test("SH020 and other scene names still evaluate and paint every frame", () => {
  for (const scene of [
    "SH020_Running",
    "SH030_Exit",
    "SH0100",
    "Other_SH010",
  ]) {
    const f = inputs();
    f.review.shots[0].scene = scene;
    f.review.edit[0].scene = scene;
    const plan = cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]);
    assert.equal(plan.staticHold, false);
    assert.equal(plan.renderFrameCount, 10);
    assert.equal(plan.renderSourceStart, 103);
    assert.equal(plan.renderEditStart, 51);
    assert.doesNotMatch(cameraClipVideoFilter(plan), /tpad/);
  }
});
test("SH010 approval holds follow clip retiming and keep exact one-frame durations", () => {
  const f = inputs();
  f.review.shots[0].scene = "SH010_Opening";
  f.review.edit[0].scene = "SH010_Opening";
  f.review.edit[0].start += 20;
  f.review.edit[0].endExclusive += 20;
  f.review.edit[0].frameStart += 20;
  f.request.editRange = [71, 80];
  let plan = cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]);
  assert.equal(plan.renderSourceStart, 104);
  assert.equal(plan.renderEditStart, 72);
  assert.equal(plan.frameCount, 10);
  f.review.edit[0].start = 72;
  f.review.edit[0].endExclusive = 73;
  f.request.editRange = [72, 72];
  plan = cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]);
  assert.equal(plan.frameCount, 1);
  assert.equal(plan.renderFrameCount, 1);
  assert.doesNotMatch(cameraClipVideoFilter(plan), /tpad/);
});
test("requests from an older running app receive the same static render schedule", () => {
  const f = inputs(),
    plan = cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]);
  const legacy = structuredClone(plan);
  for (const key of [
    "staticHold",
    "renderFrameCount",
    "renderSourceStart",
    "renderEditStart",
  ])
    delete legacy[key];
  const schedule = cameraClipRenderSchedule(legacy);
  assert.deepEqual(schedule, {
    staticHold: true,
    renderFrameCount: 1,
    renderSourceStart: 104,
    renderEditStart: 52,
  });
});
test("camera clip refuses stale ranges, arbitrary paths, ambiguous IDs and malformed settings", () => {
  const f = inputs();
  for (const request of [
    { ...f.request, editRange: [50, 60] },
    { ...f.request, source: "artist.blend" },
    { ...f.request, includeAudio: "true" },
    { ...f.request, preset: null },
  ])
    assert.throws(() =>
      cameraClipPlan(f.review, f.profile, request, [], ["Main"]),
    );
  f.review.edit[0].frameStart += 10;
  f.review.edit[0].start += 10;
  f.review.edit[0].endExclusive += 10;
  assert.throws(
    () => cameraClipPlan(f.review, f.profile, f.request, [], ["Main"]),
    /camera point changed/,
  );
});
async function fixture(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "paint-camera-clip-"));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  for (const p of ["camera-review", "animation", "shot"])
    await fs.mkdir(path.join(root, "public", p), { recursive: true });
  const f = inputs();
  f.review.source = path.join(root, "imported.blend");
  await fs.writeFile(f.review.source, "original imported snapshot");
  f.review.sourceSha256 = createHash("sha256")
    .update("original imported snapshot")
    .digest("hex");
  for (const [file, value] of [
    ["camera-review/review.json", f.review],
    ["animation/original.json", { shots: [f.profile] }],
    ["shot/shot.json", { layers: [{ name: "Main" }] }],
    ["shot/controls.json", []],
  ])
    await atomicJSON(path.join(root, "public", file), value);
  let config;
  const service = new CameraClipService({
    projectRoot: root,
    directory: root,
    disabled: false,
    discover: async () => ({
      blender: "blender",
      chrome: "chrome",
      ffmpeg: "ffmpeg",
    }),
    launch: async (value) => {
      config = value;
    },
  });
  return {
    ...f,
    root,
    service,
    get config() {
      return config;
    },
  };
}
test("PC export isolates imported source, prevents duplicate jobs and cancels only its own job", async (t) => {
  const f = await fixture(t),
    status = await f.service.start(f.request, "http://127.0.0.1:5187");
  assert.equal(status.phase, "starting");
  assert.equal((await f.service.status()).id, status.id);
  assert.notEqual(f.config.source, f.review.source);
  assert.equal(
    await fs.readFile(f.config.source, "utf8"),
    "original imported snapshot",
  );
  assert.deepEqual(f.config.editRange, [51, 60]);
  assert.equal(f.config.sourceStart, 103);
  await assert.rejects(
    f.service.start(f.request, "http://127.0.0.1:5187"),
    /Another camera clip/,
  );
  await f.service.cancel(status.id);
  assert.equal(
    await fs.readFile(path.join(f.config.directory, "cancel.request"), "utf8"),
    "cancel",
  );
  assert.equal(
    await fs.readFile(f.review.source, "utf8"),
    "original imported snapshot",
  );
  await assert.rejects(
    f.service.status("../../artist.blend"),
    /Invalid export ID/,
  );
});
test("a stopped PC worker is reported and its lock permits a new export", async (t) => {
  const f = await fixture(t),
    first = await f.service.start(f.request, "http://127.0.0.1:5187");
  await atomicJSON(path.join(f.config.directory, "status.json"), {
    id: first.id,
    phase: "rendering",
    pid: 2147483647,
  });
  await atomicJSON(path.join(f.service.directory, ".active-export"), {
    id: first.id,
    pid: 2147483647,
  });
  assert.equal((await f.service.status()).phase, "error");
  const second = await f.service.start(f.request, "http://127.0.0.1:5187");
  assert.notEqual(second.id, first.id);
});

test("altered imported snapshots fail without leaving the export locked", async (t) => {
  const f = await fixture(t);
  await fs.writeFile(f.review.source, "changed");
  await assert.rejects(
    f.service.start(f.request, "http://127.0.0.1:5187"),
    /snapshot changed/,
  );
  await assert.rejects(
    fs.access(path.join(f.service.directory, ".active-export")),
  );
});
test("clip HTTP endpoint requires same-origin intent and never returns a Vite post-hook", async (t) => {
  let middleware;
  assert.equal(
    cameraClipPlugin({ disabled: true }).configureServer({
      middlewares: {
        use: (fn) => {
          middleware = fn;
          return () => assert.fail("Must not return post-hook");
        },
      },
    }),
    undefined,
  );
  const server = http.createServer((req, res) =>
    middleware(req, res, () => res.end()),
  );
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  t.after(() => new Promise((r) => server.close(r)));
  const base = `http://127.0.0.1:${server.address().port}`,
    url = base + "/api/camera-clips";
  assert.equal((await (await fetch(url)).json()).phase, "unavailable");
  const headers = {
    "Content-Type": "application/json",
    "X-Custom-Paint-Request": "1",
  };
  assert.equal(
    (
      await fetch(url, {
        method: "POST",
        headers: { ...headers, Origin: "https://other.example" },
        body: "{}",
      })
    ).status,
    403,
  );
  assert.equal(
    (
      await fetch(url, {
        method: "POST",
        headers: { ...headers, Origin: base },
        body: "{}",
      })
    ).status,
    400,
  );
});
