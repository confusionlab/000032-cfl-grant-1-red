import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import { readDuets, publicDuets } from "../tools/mocap-duets.mjs";
import { createLibraryServer } from "../tools/mocap-server.mjs";

const fixture = () => ({
  schema: "motion-library-duets-1",
  sourceUrl: "https://example.com/source",
  preview: { joints: 55, upAxis: "Y", parents: [-1, ...Array(54).fill(0)] },
  samples: [
    {
      id: "Ballet_001_001",
      title: "A duet",
      fps: 30,
      frames: 2,
      actors: [
        { id: "00", role: "follower" },
        { id: "01", role: "leader" },
      ],
      preview: { path: "derived/preview.bin", bytes: 2 * 2 * 55 * 3 * 4 },
      bundle: { path: "derived/pair.zip" },
    },
  ],
});

test("duet downloads serve only known paired files and honor byte ranges", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "motion-duets-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  await mkdir(path.join(root, "imports/dd100/derived"), { recursive: true });
  const manifest = fixture();
  await writeFile(
    path.join(root, "imports/dd100/catalog.json"),
    JSON.stringify(manifest),
  );
  await writeFile(
    path.join(root, "imports/dd100/derived/preview.bin"),
    Buffer.alloc(2640, 4),
  );
  await writeFile(path.join(root, "imports/dd100/derived/pair.zip"), "paired");
  const { server } = await createLibraryServer({ library: root }, { port: 0 });
  t.after(() => {
    server.closeAllConnections();
    return new Promise((resolve) => server.close(resolve));
  });
  const base = `http://127.0.0.1:${server.address().port}`;
  const catalog = await (await fetch(`${base}/api/mocap/duets`)).json();
  assert.equal(catalog.samples[0].actors.length, 2);
  assert.equal(
    catalog.samples[0].files.bundle,
    "/api/mocap/duets/Ballet_001_001/bundle",
  );
  assert(!JSON.stringify(catalog).includes("derived/"));
  const response = await fetch(base + catalog.samples[0].files.preview, {
    headers: { Range: "bytes=12-23" },
  });
  assert.equal(response.status, 206);
  assert.equal(response.headers.get("content-range"), "bytes 12-23/2640");
  assert.equal((await response.arrayBuffer()).byteLength, 12);
  assert.equal(
    await (await fetch(base + catalog.samples[0].files.bundle)).text(),
    "paired",
  );
  for (const route of [
    "Ballet_001_001/fbx",
    "other/preview",
    "Ballet_001_001/originals",
    "..%2F..%2Fartist.blend/preview",
  ])
    assert.equal((await fetch(`${base}/api/mocap/duets/${route}`)).status, 404);
});

test("uninstalled duets are optional; malformed pairs and paths are rejected", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "motion-duets-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  assert.deepEqual(publicDuets(await readDuets(root)).samples, []);
  await mkdir(path.join(root, "imports/dd100"), { recursive: true });
  for (const mutate of [
    (data) => data.samples[0].actors.pop(),
    (data) => data.samples[0].preview.bytes--,
    (data) => (data.samples[0].preview.path = "../../artist.blend"),
    (data) => data.samples.push(data.samples[0]),
    (data) => (data.preview.parents[3] = 3),
  ]) {
    const data = fixture();
    mutate(data);
    await writeFile(
      path.join(root, "imports/dd100/catalog.json"),
      JSON.stringify(data),
    );
    await assert.rejects(() => readDuets(root));
  }
});
