import test from "node:test";
import assert from "node:assert/strict";
import {
  AnimationClip,
  QuaternionKeyframeTrack,
  VectorKeyframeTrack,
} from "three";
import { trimMotion, animatedGlb, parseGlb } from "../src/mocap/retarget.ts";
import { parseCatalog, plain, catalogURL } from "../tools/dancedb-download.mjs";
import { resolvePrivate } from "../tools/mocap-server.mjs";

test("DanceDB preserves visible attribution without HTML tooltip content and deduplicates source takes", () => {
  const text =
    '<span data-content="<b>Gender:</b> female" data-original-title="<strong>Ioanna Tacha</strong>">Ioanna Tacha</span>';
  assert.equal(plain(text), "Ioanna Tacha");
  const row = [
    "1",
    "",
    "Contemporary Dance",
    text,
    "2015-10-03",
    "UCY GXRLab",
    "PhaseSpace X2",
    "<span>ballet</span>",
    '<a href="/index.php/file/download/Ballet.bvh">BVH</a><a href="https://other.example/evil.fbx">FBX</a>',
  ];
  const entries = parseCatalog({ data: [row, ["2", ...row.slice(1)]] });
  assert.equal(entries.length, 1);
  assert.deepEqual(entries[0].sourceIds, ["1", "2"]);
  assert.equal(entries[0].performer, "Ioanna Tacha");
  assert.deepEqual(Object.keys(entries[0].files), ["bvh"]);
  assert.equal(new URL(catalogURL()).searchParams.get("length"), "1000");
});

function fixture() {
  return new AnimationClip("Measured clip", 1, [
    new VectorKeyframeTrack(
      "mixamorigHips.position",
      [0, 0.5, 1],
      [4, 1, 7, 5, 1.2, 8, 6, 1.1, 9],
    ),
    new QuaternionKeyframeTrack(
      "mixamorigHips.quaternion",
      [0, 0.5, 1],
      [
        0,
        0,
        0,
        1,
        0,
        Math.sin(0.2),
        0,
        Math.cos(0.2),
        0,
        Math.sin(0.4),
        0,
        Math.cos(0.4),
      ],
    ),
  ]);
}
test("range selection keeps inclusive samples, exact boundaries and original timing", () => {
  const source = fixture();
  const before = source.tracks[0].values.slice();
  const trimmed = trimMotion(source, 15, 30, 30);
  assert.equal(trimmed.duration, 0.5);
  assert.equal(trimmed.tracks[0].times.length, 16);
  assert.deepEqual(Array.from(trimmed.tracks[0].values.slice(0, 3)), [
    0,
    Math.fround(1.2),
    0,
  ]);
  assert.deepEqual(Array.from(trimmed.tracks[0].values.slice(-3)), [
    1,
    Math.fround(1.1),
    1,
  ]);
  assert.deepEqual(source.tracks[0].values, before);
  for (const [a, b] of [
    [-1, 10],
    [10, 31],
    [20, 10],
    [NaN, 20],
    [1.5, 20],
  ])
    assert.throws(() => trimMotion(source, a, b, 30));
});
test("in-place clips remove horizontal travel while keeping height and joint motion", () => {
  const selected = trimMotion(fixture(), 0, 30, 30, true);
  const positions = selected.tracks[0].values;
  for (let i = 0; i < positions.length; i += 3) {
    assert.equal(positions[i], 0);
    assert.equal(positions[i + 2], 0);
  }
  assert(
    Math.max(...Array.from(positions).filter((_, i) => i % 3 === 1)) > 1.1,
  );
  assert(
    selected.tracks[1].values.some(
      (value, i) => value !== selected.tracks[1].values[i % 4],
    ),
  );
});
function tinyGlb() {
  const doc = {
    asset: { version: "2.0" },
    nodes: [{ name: "mixamorig:Hips" }],
    skins: [{ joints: [0] }],
    scenes: [{ nodes: [0] }],
    buffers: [{ byteLength: 4 }],
    bufferViews: [],
    accessors: [],
  };
  const raw = Buffer.from(JSON.stringify(doc));
  const json = Buffer.alloc(Math.ceil(raw.length / 4) * 4, 32);
  raw.copy(json);
  const blob = Buffer.alloc(28 + json.length + 4);
  blob.writeUInt32LE(0x46546c67, 0);
  blob.writeUInt32LE(2, 4);
  blob.writeUInt32LE(blob.length, 8);
  blob.writeUInt32LE(json.length, 12);
  blob.writeUInt32LE(0x4e4f534a, 16);
  json.copy(blob, 20);
  blob.writeUInt32LE(4, 20 + json.length);
  blob.writeUInt32LE(0x004e4942, 24 + json.length);
  blob.set([5, 6, 7, 8], 28 + json.length);
  return blob;
}
test("GLB selection export retains source bytes and writes frame-aligned animation accessors", () => {
  const model = tinyGlb(),
    before = Buffer.from(model);
  const result = animatedGlb(model, trimMotion(fixture(), 15, 30, 30));
  assert.deepEqual(model, before);
  const parsed = parseGlb(result);
  assert.deepEqual(Array.from(parsed.binary.slice(0, 4)), [5, 6, 7, 8]);
  assert.equal(parsed.document.animations[0].channels.length, 2);
  assert(parsed.document.accessors.every((a) => a.count === 16));
  assert.equal(parsed.document.accessors[0].max[0], 0.5);
});
test("private file paths reject traversal outside the configured collection", () => {
  assert.throws(() => resolvePrivate("local/library", "../../artist.blend"));
  assert.throws(() => resolvePrivate("local/library", ".."));
  assert(
    resolvePrivate("local/library", "originals/motion.bvh").endsWith(
      "motion.bvh",
    ),
  );
});
