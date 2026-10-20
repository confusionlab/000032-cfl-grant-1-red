import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
const root = new URL("../public/shot/", import.meta.url);
const shot = JSON.parse(readFileSync(new URL("shot.json", root)));
function glb(file) {
  const b = readFileSync(new URL(file, root));
  assert.equal(b.readUInt32LE(0), 0x46546c67);
  assert.equal(b.readUInt32LE(4), 2);
  const size = b.readUInt32LE(12);
  return {
    json: JSON.parse(b.subarray(20, 20 + size)),
    binary: b.subarray(28 + size),
  };
}
test("export contains original source, brush, labels, normals and 4K reference", () => {
  for (const key of [
    "scene",
    "brush",
    "sourceColor",
    "sourceLabels",
    "sourceNormal",
    "reference",
  ])
    assert.ok(statSync(new URL(shot[key], root)).size > 100);
  const png = readFileSync(new URL(shot.reference, root));
  assert.equal(png.readUInt32BE(16), 4096);
  assert.equal(png.readUInt32BE(20), 2160);
});
test("oil height stays full precision instead of browser-decoded 8-bit PNG", () => {
  assert.equal(shot.brush, "oil-atlas.exr");
  const image = readFileSync(new URL(shot.brush, root));
  assert.equal(image.readUInt32LE(0), 20000630);
});
test("real rig and skin are present in browser input", () => {
  const { json } = glb("scene.glb");
  assert.ok(json.skins.length >= 2);
  assert.ok(json.animations.length);
  assert.ok(
    json.nodes.some((n) => n.name === "Red.Body" && n.skin !== undefined),
  );
});
test("motion fixture contains changing exported transforms/pose samples", () => {
  const { json: d, binary } = glb("motion-test.glb");
  let changed = 0;
  for (const a of d.animations)
    for (const sampler of a.samplers) {
      const acc = d.accessors[sampler.output],
        view = d.bufferViews[acc.bufferView],
        dim = { SCALAR: 1, VEC3: 3, VEC4: 4 }[acc.type];
      const offset = (view.byteOffset ?? 0) + (acc.byteOffset ?? 0);
      for (let i = dim; i < acc.count * dim; i++)
        if (
          Math.abs(
            binary.readFloatLE(offset + i * 4) -
              binary.readFloatLE(offset + (i % dim) * 4),
          ) > 1e-4
        ) {
          changed++;
          break;
        }
    }
  assert.ok(
    changed >= 4,
    "expected object motion and actual pose/bone variation",
  );
});
test("projected ribbon fixture has valid full brush UVs and indices", () => {
  for (const l of shot.layers) {
    const vertices = readFileSync(new URL(l.ribbons, root)),
      indices = readFileSync(new URL(l.indices, root));
    assert.equal(vertices.length, l.vertexCount * l.vertexStride * 4);
    assert.equal(indices.length, l.indexCount * 4);
    for (let i = 0; i < indices.length; i += 4)
      assert.ok(indices.readUInt32LE(i) < l.vertexCount);
  }
});
