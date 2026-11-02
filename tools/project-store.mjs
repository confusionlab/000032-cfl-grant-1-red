import * as fs from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import { randomUUID, createHash } from "node:crypto";
import { gzipSync } from "node:zlib";
import {
  emptyProject,
  validateProjectSnapshot,
  validateProjectValue,
} from "../src/project-state.ts";
import { stableStringify } from "../src/camera-marks.ts";

export const defaultProjectDirectory = String.raw`G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Paint Studio`;
export class StoreError extends Error {
  constructor(status, message, details = {}) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

/** One fixed server-configured directory. Clients never supply filesystem paths. */
export class ProjectStore {
  constructor(directory, controls, layers) {
    if (!directory || !path.isAbsolute(directory))
      throw new Error("An absolute PC project storage directory is required.");
    this.directory = path.resolve(directory);
    this.file = path.join(this.directory, "project-state.json");
    this.lock = path.join(this.directory, ".write-lock");
    this.controls = controls;
    this.layers = layers;
    this.queue = Promise.resolve();
  }
  async read() {
    try {
      await fs.access(path.dirname(this.directory));
    } catch {
      throw new StoreError(503, "The PC Drive directory is unavailable.");
    }
    try {
      if ((await fs.stat(this.file)).size > 16 * 1024 * 1024)
        throw new Error("State file is too large");
      return validateProjectSnapshot(
        JSON.parse(await fs.readFile(this.file, "utf8")),
        this.controls,
        this.layers,
      );
    } catch (error) {
      if (error.code === "ENOENT") return emptyProject();
      throw new StoreError(
        503,
        "The project state file cannot be read. It was kept unchanged.",
      );
    }
  }
  async initialize() {
    await this.withLock(async () => {
      try {
        await fs.access(this.file);
        await this.read();
      } catch (error) {
        if (error.code !== "ENOENT") throw error;
        await this.atomicWrite(
          this.file,
          JSON.stringify(emptyProject(), null, 2) + "\n",
        );
      }
    });
    return this;
  }
  async atomicWrite(file, data) {
    const temporary = path.join(
      this.directory,
      ".state-" + randomUUID() + ".tmp",
    );
    const handle = await fs.open(temporary, "wx");
    try {
      await handle.writeFile(data);
      await handle.sync();
    } finally {
      await handle.close();
    }
    try {
      await fs.rename(temporary, file);
    } catch (error) {
      await fs.unlink(temporary).catch(() => {});
      throw error;
    }
  }
  async withLock(operation) {
    await fs.mkdir(this.directory, { recursive: true });
    let handle;
    for (let attempt = 0; attempt < 40; attempt++) {
      try {
        handle = await fs.open(this.lock, "wx");
        await handle.writeFile(
          JSON.stringify({ pid: process.pid, host: os.hostname() }),
        );
        break;
      } catch (error) {
        if (error.code !== "EEXIST") throw error;
        try {
          const owner = JSON.parse(await fs.readFile(this.lock, "utf8"));
          if (owner.host === os.hostname()) {
            try {
              process.kill(owner.pid, 0);
            } catch (alive) {
              if (alive.code === "ESRCH") {
                await fs.unlink(this.lock);
                continue;
              }
            }
          }
        } catch {
          /* an active writer may still be filling its lock */
        }
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
    }
    if (!handle)
      throw new StoreError(503, "The PC project file is busy. Retry saving.");
    try {
      return await operation();
    } finally {
      await handle.close();
      await fs.unlink(this.lock).catch(() => {});
    }
  }
  patch(operations) {
    const work = () =>
      this.withLock(async () => {
        if (
          !Array.isArray(operations) ||
          !operations.length ||
          operations.length > 256
        )
          throw new StoreError(400, "Invalid save batch.");
        const seen = new Set();
        const updates = operations.map((op) => {
          if (
            !op ||
            !Number.isSafeInteger(op.expectedVersion) ||
            op.expectedVersion < 0 ||
            seen.has(op.key)
          )
            throw new StoreError(400, "Invalid project operation.");
          seen.add(op.key);
          try {
            return {
              ...op,
              value: validateProjectValue(
                op.key,
                op.value,
                this.controls,
                this.layers,
              ),
            };
          } catch (error) {
            throw new StoreError(400, error.message);
          }
        });
        const state = await this.read();
        const different = updates.filter(
          (op) =>
            stableStringify(state.records[op.key]?.value ?? null) !==
            stableStringify(op.value),
        );
        const conflicts = different
          .filter(
            (op) =>
              (state.records[op.key]?.version ?? 0) !== op.expectedVersion,
          )
          .map((op) => op.key);
        if (conflicts.length)
          throw new StoreError(
            409,
            "Another device changed these settings. Your draft has not overwritten them.",
            { conflicts, state },
          );
        if (!different.length) return state;
        if (
          Object.keys(state.records).length +
            different.filter((op) => !state.records[op.key]).length >
          4096
        )
          throw new StoreError(400, "Project record limit exceeded.");
        const now = new Date().toISOString(),
          next = structuredClone(state);
        next.revision++;
        next.updatedAt = now;
        for (const op of different)
          next.records[op.key] = {
            version: next.revision,
            updatedAt: now,
            value: op.value,
          };
        const encoded = JSON.stringify(next, null, 2) + "\n";
        if (Buffer.byteLength(encoded) > 16 * 1024 * 1024)
          throw new StoreError(
            413,
            "Project settings exceed the 16 MiB limit.",
          );
        if (state.revision) {
          const history = path.join(this.directory, "revisions");
          await fs.mkdir(history, { recursive: true });
          const backup = await fs.open(
            path.join(
              history,
              `${String(state.revision).padStart(8, "0")}-${randomUUID()}.json.gz`,
            ),
            "wx",
          );
          try {
            await backup.writeFile(gzipSync(JSON.stringify(state)));
            await backup.sync();
          } finally {
            await backup.close();
          }
        }
        await this.atomicWrite(this.file, encoded);
        return next;
      });
    const pending = this.queue.then(work, work);
    this.queue = pending.catch(() => {});
    return pending;
  }
}

export function projectStoragePlugin({
  directory = process.env.CUSTOM_PAINT_DATA_DIR ??
    (process.platform === "win32" ? defaultProjectDirectory : null),
  projectRoot = process.cwd(),
} = {}) {
  const testStore =
    process.env.CUSTOM_PAINT_TEST_STORE === "1" &&
    directory &&
    path.resolve(directory) !== path.resolve(defaultProjectDirectory);
  let storePromise;
  const store = () =>
    (storePromise ??= (async () => {
      const [controls, shot] = await Promise.all(
        ["controls.json", "shot.json"].map((name) =>
          fs
            .readFile(path.join(projectRoot, "public/shot", name), "utf8")
            .then(JSON.parse),
        ),
      );
      return new ProjectStore(
        directory,
        controls,
        shot.layers.map((l) => l.name),
      ).initialize();
    })().catch((error) => {
      storePromise = undefined;
      throw error;
    }));
  const install = (server) => {
    server.middlewares.use(async (req, res, next) => {
      if (req.url?.split("?")[0] !== "/api/project-state") return next();
      const send = (status, value) => {
        res.statusCode = status;
        res.setHeader("Content-Type", "application/json");
        res.setHeader("Cache-Control", "no-store");
        res.setHeader("X-Content-Type-Options", "nosniff");
        res.end(JSON.stringify(value));
      };
      try {
        if (req.method === "GET") {
          const current = await store(),
            state = await current.read();
          const etag =
            '"' +
            createHash("sha256")
              .update(current.file)
              .update(JSON.stringify(state))
              .digest("hex") +
            '"';
          res.setHeader("ETag", etag);
          if (req.headers["if-none-match"] === etag) {
            res.statusCode = 304;
            res.setHeader("Cache-Control", "no-store");
            res.end();
            return;
          }
          send(200, {
            state,
            storage: { path: current.file, testStore: !!testStore },
          });
          return;
        }
        if (req.method !== "PATCH")
          throw new StoreError(405, "Use GET or PATCH.");
        let origin;
        try {
          origin = new URL(req.headers.origin);
        } catch {
          throw new StoreError(403, "A same-origin save request is required.");
        }
        if (
          origin.host !== req.headers.host ||
          req.headers["x-custom-paint-request"] !== "1" ||
          !req.headers["content-type"]?.startsWith("application/json")
        )
          throw new StoreError(
            403,
            "A same-origin JSON save request is required.",
          );
        const body = await new Promise((resolve, reject) => {
          let size = 0,
            oversized = false;
          const chunks = [];
          req.on("data", (chunk) => {
            size += chunk.length;
            if (size > 8 * 1024 * 1024) {
              if (!oversized) {
                oversized = true;
                reject(new StoreError(413, "Save request is too large."));
              }
              return;
            }
            chunks.push(chunk);
          });
          req.on("end", () => {
            if (!oversized) {
              try {
                resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
              } catch {
                reject(new StoreError(400, "Invalid JSON save request."));
              }
            }
          });
          req.on("error", reject);
        });
        const current = await store();
        send(200, {
          state: await current.patch(body.operations),
          storage: { path: current.file, testStore: !!testStore },
        });
      } catch (error) {
        send(error.status ?? 503, {
          error: error.status
            ? error.message
            : "PC storage is unavailable. Your changes have not been saved to Drive.",
          ...error.details,
        });
      }
    });
  };
  return {
    name: "pc-drive-project-storage",
    configureServer: install,
    configurePreviewServer: install,
  };
}
