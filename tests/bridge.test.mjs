import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import {
  parseProject,
  parseMetadata,
  frameAt,
  safeAsset,
} from "../src/bridge/project.ts";
const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const shot = (id) => ({
  id,
  label: id,
  revision: "v1",
  scene: `shots/${id}.glb`,
  metadata: `shots/${id}.json`,
  fps: 24,
  frameRange: [1, 120],
  resolution: [1920, 1080],
});
const fixture = () => ({
  schema: "simple-blender-project/1",
  revision: "one",
  label: "test",
  shots: [shot("SH010"), shot("SH020")],
  edit: {
    fps: 24,
    frameRange: [1, 20],
    resolution: [1920, 1080],
    audio: [],
    clips: [
      {
        id: "a",
        shot: "SH010",
        start: 1,
        end: 11,
        sourceStart: 21,
        channel: 2,
        opacity: 1,
        blend: "REPLACE",
      },
      {
        id: "b",
        shot: "SH020",
        start: 11,
        end: 21,
        sourceStart: 1,
        channel: 2,
        opacity: 1,
        blend: "REPLACE",
      },
    ],
  },
});
test("master cuts map trimmed source frames at exact cut boundaries", () => {
  const p = parseProject(fixture());
  assert.deepEqual(frameAt(p, 1, null), { shot: p.shots[0], frame: 21 });
  assert.equal(frameAt(p, 10, null).frame, 30);
  assert.equal(frameAt(p, 11, null).shot.id, "SH020");
  assert.equal(frameAt(p, 11, null).frame, 1);
  assert.equal(frameAt(p, 21, null), null);
  assert.equal(frameAt(p, 120, "SH010").frame, 120);
});
test("top channel wins and gaps remain explicit", () => {
  const p = fixture();
  p.edit.clips.push({ ...p.edit.clips[1], start: 5, end: 8, channel: 3 });
  assert.equal(frameAt(parseProject(p), 6, null).shot.id, "SH020");
  p.edit.clips = p.edit.clips.filter((c) => c.id !== "a");
  assert.equal(frameAt(parseProject(p), 1, null), null);
});
test("bridge rejects unsafe assets, duplicate shots, invalid trims and frame rates", () => {
  for (const v of [
    "../file",
    "https://host/file",
    "/file",
    "shots/../../secret",
    "a\\b",
    "a?b",
  ])
    assert.throws(() => safeAsset(v));
  let p = fixture();
  p.shots[1].id = "SH010";
  assert.throws(() => parseProject(p));
  p = fixture();
  p.edit.clips[0].sourceStart = 120;
  assert.throws(() => parseProject(p));
  p = fixture();
  p.shots[1].fps = 30;
  assert.throws(() => parseProject(p));
  p = fixture();
  p.edit.clips[0].opacity = 0.5;
  assert.throws(() => parseProject(p));
});
test("metadata rejects missing frames and malformed camera/crowd transforms", () => {
  const s = { ...shot("SH010"), frameRange: [1, 1] };
  const make = () => ({
    id: "SH010",
    fps: 24,
    world: { color: [0.7, 0.7, 0.7], strength: 0.35 },
    tracks: [
      {
        frame: 1,
        camera: {
          matrixWorld: identity,
          projection: identity,
          near: 0.1,
          far: 200,
        },
        lights: [],
        materials: [],
        hidden: [],
      },
    ],
    crowds: [],
  });
  assert.equal(parseMetadata(make(), s).id, "SH010");
  let m = make();
  m.tracks[0].camera.projection = [NaN];
  assert.throws(() => parseMetadata(m, s));
  m = make();
  m.crowds = [
    {
      prefix: "Crowd.",
      frames: [
        {
          agents: [
            {
              id: 1,
              position: [NaN, 0, 0],
              scale: [1, 1, 1],
              rotation: [0, 0, 0, 1],
            },
          ],
        },
      ],
    },
  ];
  assert.throws(() => parseMetadata(m, s));
});
test(
  "exported Simple Blender GLBs contain one shot, real meshes, upright crowds, role IDs and both rigs",
  { skip: !existsSync("public/bridge/project.json") },
  () => {
    const project = parseProject(
      JSON.parse(readFileSync("public/bridge/project.json")),
    );
    for (const s of project.shots) {
      const meta = parseMetadata(
        JSON.parse(readFileSync("public/bridge/" + s.metadata)),
        s,
      );
      const agentCount = meta.crowds.reduce(
        (sum, c) => sum + c.frames[0].agents.length,
        0,
      );
      assert.ok(
        agentCount > 0,
        "Exported crowd must contain the authored agents",
      );
      for (const a of meta.crowds[0].frames[0].agents) {
        assert.ok(
          Math.abs(a.rotation[0]) < 1e-5 && Math.abs(a.rotation[2]) < 1e-5,
          "Blender Z-up crowd rotation must be converted to glTF Y-up",
        );
      }
      const blob = readFileSync("public/bridge/" + s.scene);
      assert.equal(blob.readUInt32LE(0), 0x46546c67);
      const doc = JSON.parse(blob.subarray(20, 20 + blob.readUInt32LE(12)));
      assert.equal(doc.scenes.length, 1);
      assert.equal(doc.skins.length, 2);
      assert.ok(doc.meshes.length >= 4);
      const roles = doc.nodes
        .filter((n) => n.mesh !== undefined)
        .map((n) => n.extras?.custom_paint_layer);
      assert.ok(roles.includes(1) && roles.includes(2) && roles.includes(3));
      assert.equal(
        doc.nodes.filter((n) =>
          /\.Agent\.\d+$/.test(n.extras?.bridge_name ?? ""),
        ).length,
        agentCount,
      );
    }
  },
);
