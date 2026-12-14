import test from "node:test";
import assert from "node:assert/strict";
import * as T from "three";
import {
  capturePaintScene,
  restorePaintColors,
} from "../src/bridge/paintSnapshot.ts";

test("worker snapshots retain exact authored colors and local transforms without changing live objects", async () => {
  const scene = new T.Scene(),
    material = new T.MeshStandardMaterial({
      color: new T.Color(0.26, 0.004, 0.007),
    });
  material.emissive.setRGB(0.0034567, 0.0045678, 0.0056789);
  scene.background = new T.Color(0.1234567, 0.2345678, 0.3456789);
  const mesh = new T.Mesh(new T.BoxGeometry(), material),
    light = new T.AmbientLight(new T.Color(0.75, 0.75, 0.75), 0.35);
  mesh.rotation.set(0.123456789, 0.789123456, 0.345678912);
  mesh.position.set(11.123456789, 4.987654321, -3.123456789);
  scene.add(mesh, light);
  scene.updateMatrixWorld(true);
  const snapshot = capturePaintScene(scene),
    copy = await new T.ObjectLoader().parseAsync(snapshot.scene);
  restorePaintColors(copy, snapshot.colors);
  copy.updateMatrixWorld(true);
  const restored = copy.getObjectByProperty("uuid", mesh.uuid),
    restoredLight = copy.getObjectByProperty("uuid", light.uuid);
  assert.equal(mesh.matrixAutoUpdate, true);
  assert.equal(restored.matrixAutoUpdate, false);
  assert.deepEqual(restored.matrixWorld.toArray(), mesh.matrixWorld.toArray());
  assert.deepEqual(restored.material.color.toArray(), material.color.toArray());
  assert.deepEqual(
    restored.material.emissive.toArray(),
    material.emissive.toArray(),
  );
  assert.deepEqual(restoredLight.color.toArray(), light.color.toArray());
  assert.deepEqual(copy.background.toArray(), scene.background.toArray());
  mesh.geometry.dispose();
  material.dispose();
  restored.geometry.dispose();
  restored.material.dispose();
});
test("geometry buffers transfer independently, reuse immutable data, and refresh after geometry edits", () => {
  const scene = new T.Scene(),
    geometry = new T.BufferGeometry();
  geometry.setAttribute(
    "position",
    new T.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0], 3),
  );
  const mesh = new T.Mesh(geometry);
  scene.add(mesh);
  const first = capturePaintScene(scene);
  assert.ok(first.transfer.length > 0);
  const moved = structuredClone(first.scene, { transfer: first.transfer });
  assert.equal(
    geometry.attributes.position.array.byteLength,
    36,
    "Live renderer data must not detach",
  );
  assert.equal(
    moved.geometries[0].data.attributes.position.array.byteLength,
    36,
  );
  const second = capturePaintScene(scene);
  assert.equal(
    second.scene.geometries[0].data.attributes.position.array.byteLength,
    36,
    "Cached geometry must not detach",
  );
  geometry.attributes.position.setX(0, 0.125);
  geometry.attributes.position.needsUpdate = true;
  const edited = capturePaintScene(scene);
  assert.equal(
    edited.scene.geometries[0].data.attributes.position.array[0],
    0.125,
  );
  geometry.dispose();
  mesh.material.dispose();
});
