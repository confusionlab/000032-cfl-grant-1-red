import test from "node:test";
import assert from "node:assert/strict";
import * as T from "three";
import { livePaintSource } from "../src/livePaintSource.ts";
import { sourceCornerSelection } from "../src/nativeContours.ts";
const triangle = () =>
  new T.BufferGeometry().setAttribute(
    "position",
    new T.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0], 3),
  );
test("live native source evaluates morphs, world transforms and skinning, with hidden parents excluded", () => {
  const g = triangle();
  g.morphAttributes.position = [
    new T.Float32BufferAttribute([0, 0, 1, 1, 0, 1, 0, 1, 1], 3),
  ];
  const mesh = new T.Mesh(g);
  mesh.morphTargetInfluences[0] = 0.5;
  mesh.position.set(2, 3, 4);
  mesh.updateMatrixWorld(true);
  const hidden = new T.Group(),
    excluded = new T.Mesh(triangle());
  hidden.add(excluded);
  hidden.visible = false;
  const skin = triangle();
  skin.setAttribute(
    "skinIndex",
    new T.Uint16BufferAttribute(new Uint16Array(12), 4),
  );
  skin.setAttribute(
    "skinWeight",
    new T.Float32BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 4),
  );
  const rig = new T.SkinnedMesh(skin);
  const bone = new T.Bone();
  rig.add(bone);
  rig.bind(new T.Skeleton([bone]));
  bone.position.x = 7;
  rig.updateMatrixWorld(true);
  const source = livePaintSource(
    new Map([
      [mesh, 2],
      [excluded, 3],
      [rig, 3],
    ]),
  );
  assert.deepEqual(
    source.parts.map((p) => [p.role, p.sourceLayer, p.vertices]),
    [
      [2, 2, 3],
      [3, 1, 3],
    ],
  );
  assert.deepEqual([...source.data.slice(0, 6)], [2, 3, 4.5, 0, 0, 1]);
  assert.deepEqual([...source.data.slice(18, 21)], [7, 0, 0]);
  assert.deepEqual([...source.triangles], [0, 1]);
  assert.equal(source.topology.length, 2);
  for (const t of source.topology) {
    assert.equal(t.edges.length, 6);
    assert.deepEqual([...t.offsets], [0, 3]);
    assert.ok(t.vertices.every(Number.isFinite));
  }
});

test("indexed live meshes evaluate each vertex once and memoized visibility retains the same corner selection", () => {
  const mesh = new T.Mesh(new T.PlaneGeometry(2, 2, 2, 2));
  let calls = 0;
  const original = mesh.getVertexPosition;
  mesh.getVertexPosition = function (...args) {
    calls++;
    return original.apply(this, args);
  };
  mesh.updateMatrixWorld(true);
  const source = livePaintSource(new Map([[mesh, 2]]));
  assert.equal(calls, mesh.geometry.getAttribute("position").count);
  assert.equal(source.cornerIds.length, source.data.length / 6);
  const camera = new T.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.z = 5;
  camera.updateMatrixWorld(true);
  const expected = sourceCornerSelection(source.data, source.parts, camera);
  const fast = sourceCornerSelection(
    source.data,
    source.parts,
    camera,
    undefined,
    source.cornerIds,
  );
  assert.deepEqual(fast, expected);
  assert.ok(fast.some((v) => v === 1));
});
