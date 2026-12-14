import test from "node:test";
import assert from "node:assert/strict";
import { contourSegmentTree } from "../src/contourSegments.ts";

test("segment tree retains actual edges and point-to-edge tangent conversion without bridging curves", () => {
  const tree = contourSegmentTree([
    { x: 0, y: 0, tx: 1, ty: 0, next: { x: 2, y: 0, tx: 0, ty: 1 } },
    { x: 2, y: 0, tx: 0, ty: 1 },
    { x: 5, y: 1, tx: 0, ty: 1, next: { x: 5, y: 4, tx: 0, ty: 1 } },
  ]);
  assert.deepEqual([...tree.edges], [0, 0, 2, 0, 5, 1, 5, 4]);
  assert.deepEqual([...tree.tangents], [0.5, 0.5, 0, 0, 0, 1, 0, 0]);
  assert.deepEqual([...tree.bounds], [0, 0, 5, 4]);
  assert.equal(tree.count, 1);
  assert.equal(tree.nodes[3], 2);
});
test("all contour segments occur exactly once inside enclosing tree bounds", () => {
  const samples = Array.from({ length: 257 }, (_, i) => ({
    x: i - 128,
    y: (i % 7) - 3,
    tx: 1,
    ty: 0,
    next: { x: i - 127.25, y: (i % 7) - 2.5, tx: 1, ty: 0 },
  }));
  const tree = contourSegmentTree(samples),
    seen = new Set();
  const visit = (index, parent) => {
    const b = tree.bounds.slice(index * 4, index * 4 + 4),
      n = tree.nodes.slice(index * 4, index * 4 + 4);
    if (parent) {
      assert.ok(
        b[0] >= parent[0] &&
          b[1] >= parent[1] &&
          b[2] <= parent[2] &&
          b[3] <= parent[3],
      );
    }
    if (n[3])
      for (let j = n[2]; j < n[2] + n[3]; j++) {
        assert.ok(!seen.has(j));
        seen.add(j);
        const e = tree.edges.slice(j * 4, j * 4 + 4);
        for (const k of [0, 2])
          assert.ok(
            e[k] >= b[0] &&
              e[k] <= b[2] &&
              e[k + 1] >= b[1] &&
              e[k + 1] <= b[3],
          );
      }
    else {
      visit(n[0], b);
      visit(n[1], b);
    }
  };
  visit(0);
  assert.equal(seen.size, samples.length);
  assert.equal(contourSegmentTree([]).count, 0);
});
