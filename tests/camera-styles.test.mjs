import test from "node:test";
import assert from "node:assert/strict";
import {
  equivalentConfiguration,
  matchMarkPreset,
  stableStringify,
} from "../src/camera-marks.ts";
import {
  findCameraStyle,
  storeCameraStyle,
  parseCameraStyles,
} from "../src/camera-styles.ts";
import { PaintPreviewCache, previewKey } from "../src/paint-preview-cache.ts";
import { AnimationAssets } from "../src/sequences.ts";
const id = (c) => "mark-" + c.repeat(20);
const config = {
  schema: "camera-configuration/1",
  scene: "Shot",
  cameraName: "Main",
  fields: { lens: 50.000049, x: 1 },
};
const mark = {
  markId: id("a"),
  cameraId: "camera-" + "1".repeat(20),
  configuration: config,
  anchorIds: ["b".repeat(20)],
  frame: 1,
  frameRange: [1, 10],
  interpolation: "CONSTANT",
  anchors: [],
};
const preset = {
  schema: "custom-paint-preset/1",
  global: {},
  scene: {},
  layers: { Red: { "Min Stroke Width": 1 } },
  post: {
    embossStrength: 0,
    embossDirection: 0,
    aberration: 0,
    noise: 0,
    chromaNoise: 0,
  },
};

test("content matching survives retiming, recreated anchors and numeric rounding boundaries", () => {
  const noisy = {
    ...mark,
    markId: id("c"),
    cameraId: "camera-" + "2".repeat(20),
    anchorIds: ["d".repeat(20)],
    frame: 999,
    configuration: { ...config, fields: { lens: 50.000051, x: 1.00003 } },
  };
  assert.ok(equivalentConfiguration(mark.configuration, noisy.configuration));
  const entries = storeCameraStyle({}, mark, preset);
  assert.deepEqual(findCameraStyle(noisy, entries).preset, preset);
  const updated = storeCameraStyle(entries, noisy, {
    ...preset,
    global: { Seed: 12 },
  });
  assert.equal(Object.keys(updated).length, 1);
  assert.equal(findCameraStyle(mark, updated).preset.global.Seed, 12);
  for (const configuration of [
    { ...config, cameraName: "Different" },
    { ...config, fields: { ...config.fields, lens: 55 } },
    { ...config, fields: { ...config.fields, x: 2 } },
  ]) {
    assert.equal(
      findCameraStyle({ ...mark, configuration }, entries),
      undefined,
      "Changed content must not fall back to the same anchor",
    );
  }
});
test("legacy migration retains unrelated styles and rejects ambiguous content conflicts", () => {
  const legacy = {
    markId: mark.markId,
    anchorIds: mark.anchorIds,
    frame: 1,
    frameRange: [1, 10],
    anchors: [],
    interpolation: "CONSTANT",
  };
  const entries = storeCameraStyle({}, legacy, preset);
  assert.deepEqual(findCameraStyle(mark, entries).preset, preset);
  const next = storeCameraStyle(entries, mark, preset);
  assert.equal(Object.keys(next).length, 1);
  const parsed = parseCameraStyles(next, [], ["Red"]);
  assert.deepEqual(findCameraStyle(mark, parsed).preset, preset);
  assert.throws(
    () =>
      parseCameraStyles(
        {
          [mark.cameraId]: { mark, preset: { ...preset, hiddenLayers: false } },
        },
        [],
        ["Red"],
      ),
    /hidden/,
  );
  const conflicts = {
    ...next,
    [id("e")]: {
      mark: { ...mark, markId: id("e") },
      preset: { ...preset, global: { Seed: 99 } },
    },
  };
  assert.throws(() => findCameraStyle(mark, conflicts), /Conflicting/);
  assert.throws(
    () =>
      parseCameraStyles(
        {
          [id("e")]: {
            mark: {
              ...mark,
              configuration: { ...config, fields: { bad: Infinity } },
            },
            preset,
          },
        },
        [],
        ["Red"],
      ),
    /Invalid/,
  );
});
test("paint cache deduplicates work, bounds memory and keys every style/source/quality change", async () => {
  const cache = new PaintPreviewCache(8);
  let renders = 0,
    release;
  const wait = new Promise((r) => (release = r));
  const render = async () => {
    renders++;
    await wait;
    return new Blob(["1234"]);
  };
  const a = cache.resolve("camera", render),
    b = cache.resolve("camera", render);
  release();
  assert.equal(await a, await b);
  assert.equal(renders, 1);
  await cache.resolve("camera", render);
  assert.equal(renders, 1);
  await cache.put("b", new Blob(["56789"]));
  assert.ok(cache.byteLength <= 8);
  assert.equal(await cache.get("camera"), undefined);
  const base = {
    geometry: "inputs/v1/a.bin",
    lighting: "inputs/v1/a.exr",
    preset,
    width: 640,
    samples: 4,
  };
  const key = await previewKey(base);
  assert.equal(
    key,
    await previewKey({
      samples: 4,
      width: 640,
      preset,
      lighting: base.lighting,
      geometry: base.geometry,
    }),
  );
  for (const change of [
    { geometry: "inputs/v2/a.bin" },
    { lighting: "inputs/v2/a.exr" },
    { preset: { ...preset, global: { Seed: 2 } } },
    { width: 1280 },
  ])
    assert.notEqual(key, await previewKey({ ...base, ...change }));
  assert.equal(
    stableStringify({ a: 1, b: 2 }),
    stableStringify({ b: 2, a: 1 }),
  );
});
test("in-flight source reads deduplicate and clear cannot repopulate the old cache", async () => {
  let reads = 0,
    release;
  const wait = new Promise((r) => (release = r));
  const assets = new AnimationAssets(async () => {
    reads++;
    await wait;
    return new ArrayBuffer(4);
  }, 16);
  const first = assets.get("a.bin"),
    second = assets.get("a.bin");
  assets.clear();
  release();
  assert.equal(await first, await second);
  assert.equal(reads, 1);
  assert.equal(assets.byteLength, 0);
  await assets.get("a.bin");
  assert.equal(reads, 2);
  assert.equal(assets.byteLength, 4);
});
