import test from "node:test";
import assert from "node:assert/strict";
import { handBleedAt, validateHandBleed } from "../src/hand-bleed.ts";
import { geometryIdentity } from "../src/geometry-cache.ts";
const effect = {
  schema: "custom-paint-hand-bleed/1",
  sourceFrame: 720,
  center: [1, 2, 3],
  maxRadius: 2.5,
  feather: 0.2,
  start: 685,
  peak: 797,
  end: 826,
};
test("hand pigment grows in source frames and reverses exactly over 797–826", () => {
  validateHandBleed(effect);
  for (const frame of [0, 684, 685, 826, 1312])
    assert.equal(handBleedAt(effect, frame).strength, 0);
  assert.equal(handBleedAt(effect, 797).radius, 2.5);
  assert.equal(handBleedAt(effect, 797).strength, 1);
  assert.equal(handBleedAt(effect, 826).radius, 0);
  let radius = 0;
  for (let frame = 685; frame <= 797; frame++) {
    const next = handBleedAt(effect, frame).radius;
    assert.ok(next >= radius);
    radius = next;
  }
  for (let frame = 798; frame <= 826; frame++) {
    const next = handBleedAt(effect, frame).radius;
    assert.ok(next <= radius);
    radius = next;
  }
  assert.deepEqual(handBleedAt(effect), handBleedAt(effect, 720));
});
test("invalid pigment spheres cannot reach GPU uniforms", () => {
  for (const patch of [
    { center: [1, 2, NaN] },
    { maxRadius: 0 },
    { feather: 3 },
    { peak: 827 },
    { sourceFrame: Infinity },
  ])
    assert.throws(() => validateHandBleed({ ...effect, ...patch }));
});
test("anatomical pigment bounds validate and retain the same reversal timing", () => {
  const arm = Array.from({ length: 3 }, () => ({
    start: [0, 0, 0],
    end: [1, 0, 0],
    radius: 0.1,
  }));
  const bounded = { ...effect, arm, armFeather: 0.02 };
  validateHandBleed(bounded);
  assert.deepEqual(handBleedAt(bounded, 797), handBleedAt(effect, 797));
  assert.equal(handBleedAt(bounded, 826).strength, 0);
  for (const patch of [
    { arm: [] },
    { armFeather: 0 },
    { armFeather: 0.2 },
    { arm: [...arm.slice(0, 2), { ...arm[2], end: [NaN, 0, 0] }] },
  ])
    assert.throws(() => validateHandBleed({ ...bounded, ...patch }));
});
test("pigment timing and sphere changes retain the exact geometry cache identity", async () => {
  const frame = {
    frame: 100,
    camera: { matrixWorld: Array(16).fill(0), projection: Array(16).fill(0) },
    parts: [{ role: 2, offset: 0, vertices: 3 }],
  };
  const input = {
    frame,
    data: new Float32Array(18),
    triangles: new Uint32Array(3),
    topology: [],
    resolution: [3840, 1600],
  };
  const base = await geometryIdentity(input);
  for (const sourceFrame of [685, 720, 797, 810, 826])
    assert.equal(
      await geometryIdentity({
        ...input,
        frame: {
          ...frame,
          handBleed: {
            ...effect,
            sourceFrame,
            arm: Array.from({ length: 3 }, () => ({
              start: [0, 0, 0],
              end: [1, 0, 0],
              radius: 0.1,
            })),
            armFeather: 0.02,
          },
        },
      }),
      base,
    );
});
