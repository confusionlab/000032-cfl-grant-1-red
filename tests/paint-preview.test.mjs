import test from "node:test";
import assert from "node:assert/strict";
import { PaintPreview } from "../src/bridge/paintPreview.ts";

class WorkerStub {
  messages = [];
  terminated = false;
  postMessage(value) {
    this.messages.push(value);
  }
  terminate() {
    this.terminated = true;
  }
  send(value) {
    this.onmessage({ data: value });
  }
}
const setup = () => {
  const workers = [];
  return {
    workers,
    preview: new PaintPreview(() => {
      const worker = new WorkerStub();
      workers.push(worker);
      return worker;
    }),
  };
};
test("input terminates active painting immediately and stale results cannot commit", async () => {
  const { workers, preview } = setup();
  const first = preview.render({}, () => {}),
    old = workers[0],
    id = old.messages[0].id;
  preview.cancel();
  assert.equal(await first, null);
  assert.equal(old.terminated, true);
  assert.equal(preview.busy, false);
  const changes = [],
    second = preview.render({}, (p) => changes.push(p)),
    current = workers[1];
  old.send({ id, type: "progress", fraction: 0.9 });
  assert.deepEqual(changes, []);
  let closed = false;
  old.send({
    id,
    type: "ready",
    bitmap: {
      close() {
        closed = true;
      },
    },
  });
  assert.equal(closed, true);
  current.send({ id: current.messages[0].id, type: "progress", fraction: 0.4 });
  assert.deepEqual(changes, [0.4]);
  const bitmap = {};
  current.send({ id: current.messages[0].id, type: "ready", bitmap });
  assert.equal(await second, bitmap);
  preview.dispose();
});
test("completed workers stay warm and cancellation does not destroy an idle context", async () => {
  const { workers, preview } = setup();
  let result = preview.render({}, () => {}),
    worker = workers[0];
  worker.send({ id: worker.messages[0].id, type: "ready", bitmap: {} });
  await result;
  preview.cancel();
  assert.equal(worker.terminated, false);
  result = preview.render({}, () => {});
  assert.equal(workers.length, 1);
  worker.send({ id: worker.messages[1].id, type: "ready", bitmap: {} });
  await result;
  preview.dispose();
  assert.equal(worker.terminated, true);
});
test("worker errors release the job so Source remains usable and a fresh worker can retry", async () => {
  const { workers, preview } = setup();
  const result = preview.render({}, () => {});
  workers[0].send({
    id: workers[0].messages[0].id,
    type: "error",
    error: "GPU unavailable",
  });
  await assert.rejects(result, /GPU unavailable/);
  assert.equal(preview.busy, false);
  assert.equal(workers[0].terminated, true);
  const retry = preview.render({}, () => {});
  assert.equal(workers.length, 2);
  preview.cancel();
  assert.equal(await retry, null);
});
test("slider supersession preserves scene caches and closes an obsolete bitmap without terminating its worker", async () => {
  const { workers, preview } = setup();
  let result = preview.render(
    { sourceKey: "shot/frame111", width: 4096 },
    () => {},
  );
  const worker = workers[0],
    id = worker.messages[0].id;
  worker.send({ id, type: "source", sourceKey: "shot/frame111" });
  assert.equal(preview.hasSource("shot/frame111"), true);
  preview.supersede();
  assert.deepEqual(worker.messages[1], { type: "cancel", id });
  assert.equal(worker.terminated, false);
  let closed = false;
  const idle = preview.waitForIdle();
  worker.send({
    id,
    type: "ready",
    bitmap: {
      close() {
        closed = true;
      },
    },
  });
  assert.equal(await result, null);
  await idle;
  assert.equal(closed, true);
  assert.equal(preview.hasSource("shot/frame111"), true);
  result = preview.render({ sourceKey: "shot/frame111", width: 960 }, () => {});
  assert.equal(workers.length, 1);
  worker.send({ id: worker.messages[2].id, type: "cancelled" });
  assert.equal(await result, null);
  preview.dispose();
  assert.equal(preview.hasSource("shot/frame111"), false);
});
