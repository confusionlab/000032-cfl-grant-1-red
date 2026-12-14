import test from "node:test";
import assert from "node:assert/strict";
import { ResourceCache } from "../src/resourceCache.ts";
import { frameKeys } from "../src/bridge/frameKeys.ts";

test("preview resources evict the least recently used image within both memory and entry budgets", () => {
  const disposed = [],
    cache = new ResourceCache(100, (v) => disposed.push(v), 2);
  cache.set("a", "first", 40);
  cache.set("b", "second", 40);
  assert.equal(cache.get("a"), "first");
  cache.set("c", "third", 40);
  assert.deepEqual(disposed, ["second"]);
  assert.equal(cache.bytes, 80);
  assert.equal(cache.get("b"), undefined);
  cache.set("a", "replacement", 10);
  assert.ok(disposed.includes("first"));
  cache.set("oversize", "too big", 101);
  assert.ok(disposed.includes("too big"));
  assert.equal(cache.bytes, 50);
  cache.clear();
  assert.equal(cache.bytes, 0);
  assert.equal(cache.size, 0);
});
const fixture = () => ({
  tracks: [1, 2].map((frame) => ({
    frame,
    camera: { matrixWorld: [1], projection: [2], near: 0.1, far: 100 },
    lights: [{ energy: 1 }],
    materials: [{ color: [1, 0, 0] }],
    hidden: [],
  })),
  crowds: [
    {
      frames: [1, 2].map((frame) => ({
        frame,
        agents: [
          {
            id: 0,
            position: [0, 0, 0],
            rotation: [0, 0, 0, 1],
            scale: [1, 1, 1],
          },
        ],
      })),
    },
  ],
});
test("static holds reuse inputs while skin, camera, material, light, visibility and crowd animation invalidate them", () => {
  let m = fixture(),
    keys = frameKeys(m, false);
  assert.deepEqual(keys[0], keys[1]);
  keys = frameKeys(m, true);
  assert.notEqual(keys[0].geometry, keys[1].geometry);
  for (const edit of [
    (m) => (m.tracks[1].camera.matrixWorld[0] = 2),
    (m) => (m.tracks[1].lights[0].energy = 2),
    (m) => (m.tracks[1].materials[0].color[0] = 0.5),
  ]) {
    m = fixture();
    edit(m);
    keys = frameKeys(m, false);
    assert.notEqual(keys[0].source, keys[1].source);
    assert.equal(keys[0].geometry, keys[1].geometry);
  }
  for (const edit of [
    (m) => m.tracks[1].hidden.push("lead"),
    (m) => (m.crowds[0].frames[1].agents[0].position[0] = 4),
  ]) {
    m = fixture();
    edit(m);
    keys = frameKeys(m, false);
    assert.notEqual(keys[0].source, keys[1].source);
    assert.notEqual(keys[0].geometry, keys[1].geometry);
  }
});
