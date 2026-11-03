import test from "node:test";
import assert from "node:assert/strict";
import * as fs from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import http from "node:http";
import { gunzipSync } from "node:zlib";
import { ProjectStore, projectStoragePlugin } from "../tools/project-store.mjs";
import { ProjectSync } from "../src/project-sync.ts";
import { parsePreset } from "../src/model.ts";
import { validateProjectValue } from "../src/project-state.ts";
const controls = [
  { label: "Seed", type: "NodeSocketInt", min_value: 0, max_value: 100 },
];
const preset = (seed) => ({
  schema: "custom-paint-preset/1",
  global: {},
  scene: {},
  layers: { Red: { Seed: seed } },
  hiddenLayers: [],
});
const key = "profile/white-world";
test('legacy reduced previews normalize to fixed 4K render settings without losing UI selection', () => {
  for (const quality of [1280, 1920, 2560, 4096]) {
    const preferences = validateProjectValue('ui/studio', {
      activeLayer: 'Red', scope: 'LAYER', quality, density: 'viewport',
      view: 'paint', input: 'sequence', resolutionDefault: '4k/1',
    }, controls, ['Red']);
    assert.equal(preferences.quality, 4096);
    assert.equal(preferences.density, 'render');
    assert.equal(preferences.activeLayer, 'Red');
    assert.equal(preferences.scope, 'LAYER');
  }
});
const operation = (seed, expectedVersion = 0) => ({
  key,
  expectedVersion,
  value: preset(seed),
});
test("durable native presets preserve camera-unit sizes above the normalized slider bound", () => {
  const native = {
    ...preset(1),
    layers: { Red: { "Original Demo": true, "Max Stroke Length": 4.2 } },
  };
  const sizes = [
    {
      label: "Max Stroke Length",
      type: "NodeSocketFloat",
      min_value: 0,
      max_value: 4,
    },
  ];
  assert.equal(
    parsePreset(native, sizes, ["Red"]).layers.Red["Max Stroke Length"],
    4.2,
  );
  assert.throws(() =>
    parsePreset(
      { ...native, layers: { Red: { "Max Stroke Length": 4.2 } } },
      sizes,
      ["Red"],
    ),
  );
  assert.throws(() =>
    parsePreset(
      {
        ...native,
        layers: {
          Red: { "Original Demo": true, "Max Stroke Length": Infinity },
        },
      },
      sizes,
      ["Red"],
    ),
  );
});
async function fixture() {
  const root = await fs.mkdtemp(
    path.join(os.tmpdir(), "custom-paint-store-test-"),
  );
  return {
    root,
    directory: path.join(root, "data"),
    async close() {
      assert.ok(
        path
          .resolve(root)
          .startsWith(
            path.resolve(os.tmpdir()) + path.sep + "custom-paint-store-test-",
          ),
      );
      await fs.rm(root, { recursive: true, force: true });
    },
  };
}
async function apiFixture() {
  const f = await fixture();
  await fs.mkdir(path.join(f.root, "public/shot"), { recursive: true });
  await fs.writeFile(
    path.join(f.root, "public/shot/controls.json"),
    JSON.stringify(controls),
  );
  await fs.writeFile(
    path.join(f.root, "public/shot/shot.json"),
    JSON.stringify({ layers: [{ name: "Red" }] }),
  );
  let middleware;
  projectStoragePlugin({
    directory: f.directory,
    projectRoot: f.root,
  }).configureServer({
    middlewares: {
      use(fn) {
        middleware = fn;
      },
    },
  });
  const server = http.createServer(
    (req, res) =>
      void middleware(req, res, () => {
        res.statusCode = 404;
        res.end();
      }),
  );
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const url = "http://127.0.0.1:" + server.address().port;
  const request = (input, init = {}) =>
    fetch(new URL(input, url), {
      ...init,
      headers: {
        ...init.headers,
        ...(init.method === "PATCH" ? { Origin: url } : {}),
      },
    });
  return {
    ...f,
    url,
    request,
    async close() {
      server.closeAllConnections();
      await new Promise((resolve) => server.close(resolve));
      await f.close();
    },
  };
}

test("PC state survives re-open, keeps exact revision backups and refuses stale overwrites", async () => {
  const f = await fixture();
  try {
    const store = new ProjectStore(f.directory, controls, ["Red"]);
    const first = await store.patch([operation(1)]);
    const second = await store.patch([
      {
        key: "ui/layout",
        expectedVersion: 0,
        value: { view: "grid", columns: 4 },
      },
    ]);
    assert.equal(second.records[key].value.layers.Red.Seed, 1);
    assert.deepEqual(
      await new ProjectStore(f.directory, controls, ["Red"]).read(),
      second,
    );
    const backups = await fs.readdir(path.join(f.directory, "revisions"));
    assert.equal(backups.length, 1);
    const old = JSON.parse(
      gunzipSync(
        await fs.readFile(path.join(f.directory, "revisions", backups[0])),
      ),
    );
    assert.deepEqual(old, first);
    await assert.rejects(store.patch([operation(2)]), (e) => e.status === 409);
    assert.deepEqual(await store.read(), second);
    assert.deepEqual(
      await store.patch([operation(1)]),
      second,
      "Lost-response retries are idempotent",
    );
    await store.patch([{ key, expectedVersion: 1, value: null }]);
    await assert.rejects(
      store.patch([operation(3, 1)]),
      (e) => e.status === 409,
      "A stale client cannot resurrect a deleted record",
    );
  } finally {
    await f.close();
  }
});
test("separate store instances serialize concurrent writes and preserve malformed files", async () => {
  const f = await fixture();
  try {
    const a = new ProjectStore(f.directory, controls, ["Red"]),
      b = new ProjectStore(f.directory, controls, ["Red"]);
    const results = await Promise.allSettled([
      a.patch([operation(10)]),
      b.patch([operation(20)]),
    ]);
    assert.equal(results.filter((r) => r.status === "fulfilled").length, 1);
    assert.equal(
      results.filter((r) => r.status === "rejected" && r.reason.status === 409)
        .length,
      1,
    );
    await Promise.all([
      a.patch([
        {
          key: "ui/layout",
          expectedVersion: 0,
          value: { view: "grid", columns: 2 },
        },
      ]),
      b.patch([{ key: "profile/other", expectedVersion: 0, value: preset(3) }]),
    ]);
    assert.ok((await a.read()).records["profile/other"]);
    assert.equal((await a.read()).records["ui/layout"].value.columns, 2);
    await fs.writeFile(a.file, "artist-file-must-not-be-overwritten");
    await assert.rejects(a.patch([operation(30, 1)]), (e) => e.status === 503);
    assert.equal(
      await fs.readFile(a.file, "utf8"),
      "artist-file-must-not-be-overwritten",
    );
  } finally {
    await f.close();
  }
});
test("same-origin storage API validates payloads, limits filesystem scope and supports conditional reads", async () => {
  const f = await apiFixture();
  try {
    const get = await f.request("/api/project-state"),
      initial = await get.json();
    assert.equal(
      initial.storage.path,
      path.join(f.directory, "project-state.json"),
    );
    assert.equal(
      (
        await f.request("/api/project-state", {
          headers: { "If-None-Match": get.headers.get("ETag") },
        })
      ).status,
      304,
    );
    const headers = {
      "Content-Type": "application/json",
      "X-Custom-Paint-Request": "1",
    };
    const send = (ops) =>
      f.request("/api/project-state", {
        method: "PATCH",
        headers,
        body: JSON.stringify({ operations: ops }),
      });
    assert.equal((await send([operation(99)])).status, 200);
    for (const op of [
      { ...operation(2), key: "../../outside" },
      operation(101),
      { ...operation(2), expectedVersion: -1 },
    ])
      assert.equal((await send([op])).status, 400);
    const wrong = await fetch(f.url + "/api/project-state", {
      method: "PATCH",
      headers: { ...headers, Origin: "https://unrelated.invalid" },
      body: JSON.stringify({ operations: [operation(1, 1)] }),
    });
    assert.equal(wrong.status, 403);
    const stored = JSON.parse(await fs.readFile(initial.storage.path, "utf8"));
    assert.equal(stored.records[key].value.layers.Red.Seed, 99);
    assert.equal(stored.revision, 1);
  } finally {
    await f.close();
  }
});

class MemoryStorage {
  data = new Map();
  getItem(k) {
    return this.data.get(k) ?? null;
  }
  setItem(k, v) {
    this.data.set(k, v);
  }
}
test("clients share PC data, recover offline edits and expose conflicts without losing drafts", async () => {
  const f = await apiFixture();
  const savedWindow = globalThis.window,
    savedDocument = globalThis.document;
  globalThis.window = {
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    addEventListener() {},
    removeEventListener() {},
  };
  globalThis.document = { hidden: false };
  const clients = [];
  const client = (storage = new MemoryStorage(), request = f.request) => {
    const statuses = [];
    const c = new ProjectSync({
      controls,
      layers: ["Red"],
      fetch: request,
      storage,
      status: (s) => statuses.push(s),
      changed() {},
    });
    clients.push(c);
    return { c, statuses };
  };
  try {
    const a = client(),
      b = client();
    await a.c.open();
    await b.c.open();
    a.c.set(key, preset(1));
    await a.c.flush();
    await b.c.refresh();
    assert.equal(b.c.get(key).layers.Red.Seed, 1);
    a.c.set(key, preset(2));
    await a.c.flush();
    b.c.set(key, preset(3));
    await b.c.flush();
    assert.equal(b.statuses.at(-1).phase, "conflict");
    assert.equal(b.c.get(key).layers.Red.Seed, 3);
    assert.equal(
      JSON.parse(
        await fs.readFile(path.join(f.directory, "project-state.json"), "utf8"),
      ).records[key].value.layers.Red.Seed,
      2,
    );
    await b.c.resolveConflict(true);
    assert.equal(b.statuses.at(-1).phase, "saved");
    await a.c.refresh();
    assert.equal(a.c.get(key).layers.Red.Seed, 3);
    let offline = true;
    const journal = new MemoryStorage();
    const failed = client(journal, (...args) => {
      if (offline) throw new Error("Offline");
      return f.request(...args);
    });
    await failed.c.open();
    failed.c.set("ui/layout", { view: "grid", columns: 5 });
    await failed.c.flush();
    assert.equal(failed.statuses.at(-1).phase, "offline");
    failed.c.close();
    offline = false;
    const recovered = client(journal);
    await recovered.c.open();
    await recovered.c.flush();
    assert.equal(recovered.statuses.at(-1).phase, "saved");
    assert.equal(recovered.c.get("ui/layout").columns, 5);
    const fresh = client();
    await fresh.c.open();
    assert.equal(fresh.c.get("ui/layout").columns, 5);
    a.c.set("ui/layout", { view: "grid", columns: 4 });
    await a.c.flush();
    fresh.c.set("ui/layout", { view: "grid", columns: 6 });
    fresh.c.set("profile/separate", preset(4));
    await fresh.c.flush();
    assert.equal(
      fresh.statuses.at(-1).phase,
      "saved",
      "Navigation preferences must not block independent paint saves",
    );
    let dropResponse = true;
    const lost = client(new MemoryStorage(), async (input, init) => {
      const response = await f.request(input, init);
      if (init?.method === "PATCH" && dropResponse) {
        dropResponse = false;
        throw new Error("Response lost");
      }
      return response;
    });
    await lost.c.open();
    lost.c.set("profile/lost", preset(5));
    await lost.c.flush();
    assert.equal(lost.statuses.at(-1).phase, "offline");
    const committed = JSON.parse(
      await fs.readFile(path.join(f.directory, "project-state.json"), "utf8"),
    ).revision;
    await lost.c.retry();
    assert.equal(lost.statuses.at(-1).phase, "saved");
    assert.equal(
      lost.c.snapshot.revision,
      committed,
      "A lost acknowledgement must not duplicate the write",
    );
    let release, started;
    const gate = new Promise((r) => (release = r)),
      sent = new Promise((r) => (started = r));
    let held = false;
    const changing = client(new MemoryStorage(), async (input, init) => {
      const response = await f.request(input, init);
      if (init?.method === "PATCH" && !held) {
        held = true;
        started();
        await gate;
      }
      return response;
    });
    await changing.c.open();
    changing.c.set("profile/in-flight", preset(6));
    const saving = changing.c.flush();
    await sent;
    changing.c.set("profile/in-flight", preset(7));
    release();
    await saving;
    assert.equal(changing.c.get("profile/in-flight").layers.Red.Seed, 7);
    assert.equal(changing.statuses.at(-1).phase, "saved");
    const brokenJournal = new MemoryStorage();
    brokenJournal.setItem("custom-paint-pc-recovery/1", "unreadable draft");
    const repaired = client(brokenJournal);
    await repaired.c.open();
    repaired.c.set("profile/recovered", preset(8));
    await repaired.c.flush();
    assert.ok([...brokenJournal.data.values()].includes("unreadable draft"));
  } finally {
    for (const c of clients) c.close();
    globalThis.window = savedWindow;
    globalThis.document = savedDocument;
    await f.close();
  }
});
