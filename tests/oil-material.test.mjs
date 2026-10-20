import test from "node:test";
import assert from "node:assert/strict";
import {
  ks,
  reflectance,
  colorKS,
  toRGB,
  massMix,
} from "../src/oilLab/spectral.ts";
import {
  checkedOil,
  features,
  withFeature,
  methodOrder,
  migrateLegacyMethod,
  impastoOil,
} from "../src/oilLab/types.ts";

test("spectral absorption inversion is stable from white to dense black", () => {
  for (const r of [0.0001, 0.001, 0.01, 0.1, 0.5, 0.99, 0.9999])
    assert.ok(Math.abs(reflectance(ks(r)) - r) < 1e-10);
});

test("all eight combinations are distinct and switches are independent", () => {
  assert.deepEqual([...methodOrder].sort(), [0, 1, 2, 3, 4, 5, 6, 7]);
  const flags = methodOrder.map(features);
  assert.equal(new Set(flags.map((f) => JSON.stringify(f))).size, 8);
  assert.deepEqual(features(2), { mixing: false, pickup: true, flow: false });
  assert.deepEqual(features(4), { mixing: false, pickup: false, flow: true });
  assert.deepEqual(features(5), { mixing: true, pickup: false, flow: true });
  for (const m of methodOrder)
    for (const bit of [1, 2, 4]) {
      assert.equal(
        withFeature(withFeature(m, bit, true), bit, false),
        m & ~bit,
      );
      assert.equal(withFeature(m, bit, !!(m & bit)), m);
    }
  for (const bad of [-1, 8, 1.5, "3", NaN]) assert.throws(() => features(bad));
});
test("cumulative schema-1 labels are migrated explicitly, never reinterpreted", () => {
  assert.deepEqual([0, 1, 2, 3].map(migrateLegacyMethod), [0, 1, 3, 7]);
  assert.throws(() => migrateLegacyMethod(7));
});
test("pigment concentrations respect deposited mass rather than RGB averaging", () => {
  const blue = colorKS([0.08, 0.25, 0.7]),
    yellow = colorKS([0.96, 0.83, 0.1]);
  const a = massMix(blue, 2, yellow, 3),
    b = massMix(yellow, 3, blue, 2);
  assert.deepEqual(a, b);
  assert.deepEqual(massMix(blue, 0, yellow, 4), yellow);
  const green = toRGB(massMix(blue, 1, yellow, 1));
  assert.ok(green[1] > green[0] && green[1] > green[2], green.join(","));
  for (const v of a) assert.ok(Number.isFinite(v) && v >= 0 && v < 65504);
});
test("sequential spectral mass mixing agrees with combining pigment batches", () => {
  const a = colorKS([0.9, 0.12, 0.05]),
    b = colorKS([0.05, 0.25, 0.8]),
    c = colorKS([0.98, 0.9, 0.72]);
  const left = massMix(massMix(a, 2, b, 3), 5, c, 4),
    right = massMix(a, 2, massMix(b, 3, c, 4), 7);
  left.forEach((v, i) => assert.ok(Math.abs(v - right[i]) < 1e-10));
});
test("oil controls reject invalid values without coercion or unbounded allocation", () => {
  for (const [key, value] of Object.entries(impastoOil))
    assert.equal(checkedOil(key, value), value);
  assert.ok(
    !Object.hasOwn(impastoOil, "method"),
    "The impasto preset must not override the feature switches",
  );
  for (const v of [NaN, Infinity, -1, 1.21, "0.5", true, null])
    assert.throws(() => checkedOil("load", v));
  assert.throws(() => checkedOil("method", 2.5));
  assert.equal(checkedOil("method", 3), 3);
  assert.equal(checkedOil("pressure", 0), 0);
  assert.equal(checkedOil("relief", 3), 3);
});
