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
import {
  mergeLibraryCatalog,
  originalFiles,
  sourceFilePath,
} from "../tools/mocap-catalog.mjs";
import { validateMixamoSelection } from "../tools/import-mixamo.mjs";
import { verifyBvhSamples } from "../tools/mocap-bvh.mjs";

test("import verification rejects timing or pose changes between FBX samples and viewer BVH", () => {
  const text = `HIERARCHY
ROOT Hips
{
OFFSET 0 1 0
CHANNELS 6 Xposition Yposition Zposition Zrotation Yrotation Xrotation
JOINT Spine
{
OFFSET 0 1 0
CHANNELS 3 Zrotation Yrotation Xrotation
End Site
{
OFFSET 0 1 0
}
}
}
MOTION
Frames: 2
Frame Time: 0.0333333333333333
0 0 0 0 0 0 0 0 0
1 0 0 0 0 0 0 0 0
`;
  const source = [
    { Hips: [0, 1, 0], Spine: [0, 2, 0] },
    { Hips: [1, 1, 0], Spine: [1, 2, 0] },
  ];
  assert(verifyBvhSamples(text, source).maxPositionErrorMeters < 1e-6);
  assert.throws(() => verifyBvhSamples(text, source, 60), /timing/);
  assert.throws(
    () =>
      verifyBvhSamples(text, [source[0], { ...source[1], Spine: [1, 2.1, 0] }]),
    /differs/,
  );
});

test("curated Mixamo imports retain their own credits and do not change DanceDB receipts", () => {
  const raw = {
    data: [
      [
        "7",
        "",
        "Contemporary Dance",
        "A Dancer",
        "2020-01-01",
        "UCY",
        "PhaseSpace",
        "relaxed",
        '<a href="/index.php/file/download/Measured.bvh">BVH</a>',
      ],
    ],
  };
  const stored = {
    clips: [
      {
        id: "Measured",
        files: { bvh: { sha256: "original-digest", bytes: 500 } },
      },
    ],
  };
  const mixamo = {
    id: "Mixamo_108970901_Ballet_One",
    source: "Mixamo",
    title: "Ballet variation I",
    credit: "Adobe Mixamo",
    files: {
      fbx: {
        filename: "ballet.fbx",
        path: "imports/mixamo/originals/ballet.fbx",
        bytes: 700,
      },
      bvh: {
        filename: "ballet.bvh",
        path: "imports/mixamo/derived/ballet.bvh",
        role: "derived",
        bytes: 900,
      },
    },
  };
  const merged = mergeLibraryCatalog(stored, raw, {
    schema: "motion-library-import-1",
    clips: [mixamo],
  });
  assert.equal(merged.clips.length, 2);
  assert.equal(merged.clips[0].files.bvh.sha256, "original-digest");
  assert.equal(merged.clips[0].performer, "A Dancer");
  assert.equal(merged.clips[1].credit, "Adobe Mixamo");
  assert.equal(originalFiles(merged.clips).length, 2);
  assert.equal(
    originalFiles(merged.clips).reduce((n, f) => n + f.bytes, 0),
    1200,
  );
  assert.throws(
    () =>
      mergeLibraryCatalog(stored, raw, {
        schema: "motion-library-import-1",
        clips: [mixamo, mixamo],
      }),
    /Duplicate/,
  );
  assert.throws(() =>
    sourceFilePath("local/library", { path: "../../artist.blend" }),
  );
});

test("Mixamo import requires reviewed originals with explicit sampling settings", () => {
  const selection = {
    id: "Mixamo_108970901_Ballet_One",
    motionId: "108970901",
    title: "Ballet variation I",
    description: "Ballet Dance Variation One",
    curation: { reason: "Reviewed turning phrase" },
    file: "download.fbx",
    sourceUrl: "https://www.mixamo.com/#/?query=ballet",
    settings: { fps: 30, keyframeReduction: "none" },
  };
  assert.equal(validateMixamoSelection(selection), selection);
  assert.throws(() =>
    validateMixamoSelection({ ...selection, curation: undefined }),
  );
  assert.throws(() =>
    validateMixamoSelection({
      ...selection,
      settings: { fps: 24, keyframeReduction: "none" },
    }),
  );
  assert.throws(() =>
    validateMixamoSelection({
      ...selection,
      sourceUrl: "https://other.example/file.fbx",
    }),
  );
  assert.throws(() =>
    validateMixamoSelection({ ...selection, id: "../../artist" }),
  );
});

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
