import test from "node:test";
import assert from "node:assert/strict";
import * as T from "three";
import http from "node:http";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  encodeGeometry,
  decodeGeometry,
  calculateGeometry,
  unpackBase,
  unpackSeeds,
  geometryCamera,
} from "../src/geometry-data.ts";
import {
  GeometryCache,
  geometryIdentity,
  geometrySeedRequests,
} from "../src/geometry-cache.ts";
import {
  sourceCornerSelection,
  meshContourSamples,
  SourceVisibility,
} from "../src/nativeContours.ts";
import { sourceMeshSeeds } from "../src/blenderRandom.ts";
import { geometryCachePlugin } from "../tools/geometry-cache.mjs";
import { decodeStrokePaths, pathSettings } from "../src/stroke-path-cache.ts";

function fixture() {
  const camera = new T.PerspectiveCamera(60, 1, 0.1, 100);
  camera.position.z = 3;
  camera.updateMatrixWorld();
  return {
    data: new Float32Array([
      -1, -1, 0, 0, 0, 1, 1, -1, 0, 0, 0, 1, 0, 1, 0, 0, 0, 1,
    ]),
    triangles: new Uint32Array([1]),
    topology: [],
    resolution: [100, 100],
    frame: {
      frame: 5,
      geometry: "mesh.bin",
      lighting: "light.exr",
      parts: [{ role: 2, offset: 0, vertices: 3 }],
      camera: {
        matrixWorld: camera.matrixWorld.toArray(),
        projection: camera.projectionMatrix.toArray(),
      },
    },
  };
}
async function server(options = {}) {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), "paint-geometry-"));
  let handler;
  geometryCachePlugin({ directory, ...options }).configureServer({
    middlewares: { use: (f) => (handler = f) },
  });
  const app = http.createServer((req, res) =>
    handler(req, res, () => {
      res.statusCode = 404;
      res.end();
    }),
  );
  await new Promise((resolve) => app.listen(0, "127.0.0.1", resolve));
  return {
    directory,
    url: `http://127.0.0.1:${app.address().port}/api/geometry-cache/`,
    close: async () => {
      app.closeAllConnections();
      await new Promise((resolve) => app.close(resolve));
      await fs.rm(directory, { recursive: true, force: true });
    },
  };
}
test("binary geometry artifacts preserve coordinates and full unsigned IDs exactly", () => {
  const values = new Float64Array([1 / 3, Math.PI, 0xffffffff, 1e-8, 2]);
  const bytes = encodeGeometry({
    selection: new Uint8Array([1, 0, 1]),
    seeds: values,
  });
  assert.deepEqual(decodeGeometry(bytes).seeds, values);
  assert.equal(
    unpackSeeds(encodeGeometry({ seeds: values }))[0].id,
    0xffffffff,
  );
  assert.throws(() => decodeGeometry(bytes.slice(0, bytes.byteLength - 1)));
  assert.throws(() => decodeGeometry(new ArrayBuffer(8)));
  assert.throws(() =>
    unpackSeeds(encodeGeometry({ seeds: new Float64Array([0, 0, -1, 1, 2]) })),
  );
});
test("GPU path artifacts retain exact float bits and reject mismatched dimensions", () => {
  const arrays = {
    meta: new Float64Array([1, 1, 2, 640, 267, 1]),
    indices: new Float32Array([0]),
    path: new Float32Array(12),
    state0: new Float32Array([1 / 3, 2, 3, 4]),
    state1: new Float32Array(4),
    state2: new Float32Array(4),
    state3: new Float32Array(4),
  };
  const restored = decodeStrokePaths(encodeGeometry(arrays));
  assert.deepEqual(restored.arrays.state0, arrays.state0);
  assert.throws(() =>
    decodeStrokePaths(encodeGeometry({ ...arrays, path: new Float32Array(8) })),
  );
  assert.throws(() =>
    decodeStrokePaths(
      encodeGeometry({ ...arrays, indices: new Float32Array([2]) }),
    ),
  );
  assert.deepEqual(
    pathSettings({ Seed: 2, "Bump Strength": 1, "Canvas Strength": 0.2 }),
    { Seed: 2 },
  );
  assert.notDeepEqual(pathSettings({ Seed: 2 }), pathSettings({ Seed: 3 }));
});
test("prepared visibility and seed placement match the original calculation exactly", () => {
  const input = fixture(),
    camera = geometryCamera(input.frame),
    base = unpackBase(calculateGeometry(input), 3);
  assert.deepEqual(
    base.selection,
    sourceCornerSelection(input.data, input.frame.parts, camera),
  );
  const request = { group: 2, density: 6, threshold: 0.5, seed: 4 };
  const actual = unpackSeeds(calculateGeometry(input, request, base.selection));
  const expected = sourceMeshSeeds(
    input.data,
    input.triangles,
    input.frame.parts,
    2,
    6 * 2 ** 6,
    4,
    camera.matrixWorld.elements,
    camera.matrixWorldInverse.elements,
    camera.projectionMatrix.elements,
    1000000,
    base.selection,
  );
  assert.deepEqual(actual, expected);
  const mesh = {
    layer: 2,
    vertices: input.data,
    edges: new Uint32Array([0, 1, 1, 2, 2, 0]),
    crease: new Float32Array(3),
    seams: new Uint32Array(3),
    back: new Uint32Array(3),
    offsets: new Uint32Array([0, 3]),
    loops: new Uint32Array([0, 1, 2]),
  };
  input.topology = [mesh];
  const visibility = new SourceVisibility(
    input.data,
    input.frame.parts,
    camera,
    input.topology,
  );
  try {
    const expectedContours = meshContourSamples(
      mesh,
      input.data,
      camera,
      1,
      100,
      1,
      visibility,
    );
    assert.ok(expectedContours.length > 0);
    assert.deepEqual(
      unpackBase(calculateGeometry(input), 3).contours.get(2),
      expectedContours,
    );
  } finally {
    visibility.dispose();
  }
});
test("geometry keys follow source content/camera, ignore retiming and paint-only settings", async () => {
  const input = fixture(),
    key = await geometryIdentity(input),
    retimed = structuredClone(input);
  retimed.frame.frame = 500;
  assert.equal(await geometryIdentity(retimed), key);
  const moved = structuredClone(input);
  moved.frame.camera.matrixWorld[12] += 0.01;
  assert.notEqual(await geometryIdentity(moved), key);
  const edited = structuredClone(input);
  edited.data[0] += 0.1;
  assert.notEqual(await geometryIdentity(edited), key);
  const s = {
    role: 2,
    settings: { "Original Demo": true, Seed: 5, "Render Density": 6 },
  };
  assert.deepEqual(
    geometrySeedRequests([s], true, 5),
    geometrySeedRequests(
      [
        {
          ...s,
          settings: {
            ...s.settings,
            "Bump Strength": 8,
            "Min Stroke Width": 4,
          },
        },
      ],
      true,
      5,
    ),
  );
  assert.notDeepEqual(
    geometrySeedRequests([s], true, 5),
    geometrySeedRequests(
      [{ ...s, settings: { ...s.settings, Seed: 6 } }],
      true,
      5,
    ),
  );
});
test("PC cache is shared by fresh clients; seed edits reuse base geometry and corrupt entries rebuild", async () => {
  const f = await server(),
    original = globalThis.fetch;
  globalThis.fetch = (url, options = {}) =>
    original(url, {
      ...options,
      headers: {
        ...options.headers,
        ...(options.method === "PUT" ? { Origin: new URL(url).origin } : {}),
      },
    });
  const a = new GeometryCache(f.url),
    b = new GeometryCache(f.url),
    c = new GeometryCache(f.url);
  try {
    const input = fixture(),
      request = { group: 2, density: 4, threshold: 0.5, seed: 4 };
    const first = await a.prepare(input, [request]);
    assert.equal(a.stats.baseCalculations, 1);
    assert.equal(a.stats.writes, 2);
    const second = await b.prepare(input, [request]);
    assert.deepEqual(second.seeds, first.seeds);
    assert.equal(b.stats.pcHits, 2);
    assert.equal(b.stats.baseCalculations + b.stats.seedCalculations, 0);
    await b.prepare(input, [{ ...request, seed: 8 }]);
    assert.equal(b.stats.baseCalculations, 0);
    assert.equal(b.stats.seedCalculations, 1);
    const key = await geometryIdentity(input);
    await fs.writeFile(
      path.join(f.directory, "geometry-cache", key + ".bin.gz"),
      "broken",
    );
    await c.prepare(input, []);
    assert.equal(c.stats.baseCalculations, 1);
    const invalid = await original(f.url + "../nope");
    assert.equal(invalid.status, 404);
    const blocked = await original(f.url + key, {
      method: "PUT",
      headers: { "Content-Type": "application/octet-stream" },
      body: encodeGeometry({ selection: new Uint8Array([1]) }),
    });
    assert.equal(blocked.status, 403);
  } finally {
    globalThis.fetch = original;
    a.dispose();
    b.dispose();
    c.dispose();
    await f.close();
  }
});
test("PC cache enforces upload limits and evicts derived data without touching other files", async () => {
  const f = await server({ maxEntry: 1024, budget: 100 });
  try {
    const folder = path.join(f.directory, "geometry-cache");
    await fs.mkdir(folder);
    await fs.writeFile(path.join(folder, "artist-note.txt"), "keep");
    const put = (key, body) =>
      fetch(f.url + key, {
        method: "PUT",
        headers: {
          Origin: new URL(f.url).origin,
          "Content-Type": "application/octet-stream",
          "X-Custom-Paint-Request": "1",
        },
        body,
      });
    assert.equal(
      (
        await put(
          "a".repeat(64),
          encodeGeometry({ selection: new Uint8Array([1]) }),
        )
      ).status,
      204,
    );
    assert.equal(
      (
        await put(
          "b".repeat(64),
          encodeGeometry({ selection: new Uint8Array([0]) }),
        )
      ).status,
      204,
    );
    assert.equal(
      (await fs.readdir(folder)).filter((n) => n.endsWith(".bin.gz")).length,
      1,
    );
    assert.equal(
      await fs.readFile(path.join(folder, "artist-note.txt"), "utf8"),
      "keep",
    );
    assert.equal((await put("c".repeat(64), new Uint8Array(1025))).status, 413);
    assert.equal((await fetch(f.url + "not-a-hash")).status, 400);
  } finally {
    await f.close();
  }
});
