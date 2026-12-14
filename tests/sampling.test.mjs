import test from "node:test";
import assert from "node:assert/strict";
import { blenderTransparencySample } from "../src/sampling.ts";

test("EEVEE transparency follows the base-7 Halton dimension, including carry boundaries", () => {
  const expected = [
    1 / 7,
    2 / 7,
    3 / 7,
    4 / 7,
    5 / 7,
    6 / 7,
    1 / 49,
    8 / 49,
    15 / 49,
    22 / 49,
  ];
  expected.forEach((value, index) =>
    assert.equal(blenderTransparencySample(index), Math.fround(value)),
  );
  assert.equal(blenderTransparencySample(48), Math.fround(1 / 343));
});
