import test from "node:test";
import assert from "node:assert/strict";
import { zoomPreview } from "../src/previewViewport.ts";

test("preview pinch keeps the same image point under an off-center cursor after panning", () => {
  const before = { x: 80, y: -35, scale: 2 },
    point = { x: 210, y: 125 };
  const after = zoomPreview(before, 1.4, point);
  assert.equal(after.scale, 2.8);
  for (const axis of ["x", "y"])
    assert.ok(
      Math.abs(
        (point[axis] - before[axis]) / before.scale -
          (point[axis] - after[axis]) / after.scale,
      ) < 1e-10,
    );
  const restored = zoomPreview(after, 1 / 1.4, point);
  assert.ok(Math.abs(restored.x - before.x) < 1e-10);
  assert.ok(Math.abs(restored.y - before.y) < 1e-10);
});
test("preview zoom clamps extreme gestures while retaining the cursor anchor", () => {
  for (const [factor, expected] of [
    [1e12, 16],
    [1e-12, 0.1],
  ]) {
    const before = { x: -30, y: 60, scale: 1 },
      point = { x: 100, y: -20 };
    const after = zoomPreview(before, factor, point);
    assert.equal(after.scale, expected);
    assert.equal((point.x - after.x) / after.scale, point.x - before.x);
    assert.equal((point.y - after.y) / after.scale, point.y - before.y);
  }
});
