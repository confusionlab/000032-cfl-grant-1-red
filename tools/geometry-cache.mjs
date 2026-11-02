import * as fs from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { gzip } from "node:zlib";
import { promisify } from "node:util";
import { defaultProjectDirectory } from "./project-store.mjs";
const compress = promisify(gzip);

export function geometryCachePlugin({
  directory = process.env.CUSTOM_PAINT_DATA_DIR ??
    (process.platform === "win32" ? defaultProjectDirectory : null),
  budget = 2 * 1024 ** 3,
  maxEntry = 96 * 1024 ** 2,
} = {}) {
  const folder = directory && path.join(directory, "geometry-cache");
  let queue = Promise.resolve();
  const install = (server) => {
    server.middlewares.use(async (req, res, next) => {
      const url = req.url?.split("?")[0];
      if (!url?.startsWith("/api/geometry-cache/")) return next();
      const key = url.slice("/api/geometry-cache/".length),
        send = (status, message) => {
          res.statusCode = status;
          res.setHeader("Cache-Control", "no-store");
          res.end(message);
        };
      if (!/^[a-f0-9]{64}$/.test(key))
        return send(400, "Invalid geometry cache key");
      if (!folder) return send(503, "Configure the PC cache directory");
      const file = path.join(folder, key + ".bin.gz");
      try {
        if (req.method === "GET") {
          let data;
          try {
            data = await fs.readFile(file);
          } catch (error) {
            if (error.code === "ENOENT")
              return send(404, "Geometry not calculated");
            throw error;
          }
          res.setHeader("Content-Type", "application/octet-stream");
          res.setHeader("Content-Encoding", "gzip");
          res.setHeader(
            "Cache-Control",
            "private, max-age=31536000, immutable",
          );
          res.setHeader("X-Content-Type-Options", "nosniff");
          void fs.utimes(file, new Date(), new Date()).catch(() => {});
          res.end(data);
          return;
        }
        if (req.method !== "PUT") return send(405, "Use GET or PUT");
        let origin;
        try {
          origin = new URL(req.headers.origin);
        } catch {
          return send(403, "Same-origin request required");
        }
        if (
          origin.host !== req.headers.host ||
          req.headers["x-custom-paint-request"] !== "1" ||
          req.headers["content-type"] !== "application/octet-stream"
        )
          return send(403, "Same-origin binary request required");
        const data = await new Promise((resolve, reject) => {
          const chunks = [];
          let size = 0;
          req.on("data", (chunk) => {
            size += chunk.length;
            if (size <= maxEntry) chunks.push(chunk);
            else
              reject(
                Object.assign(new Error("Cache entry too large"), {
                  status: 413,
                }),
              );
          });
          req.on("end", () => resolve(Buffer.concat(chunks)));
          req.on("error", reject);
        });
        if (data.length < 8 || data.readUInt32LE(0) !== 0x43504731)
          return send(400, "Invalid geometry artifact");
        const work = async () => {
          await fs.mkdir(folder, { recursive: true });
          const compressed = await compress(data),
            temporary = path.join(folder, key + "." + randomUUID() + ".tmp");
          try {
            await fs.writeFile(temporary, compressed);
            await fs.rename(temporary, file);
          } finally {
            await fs.unlink(temporary).catch(() => {});
          }
          const entries = await Promise.all(
            (await fs.readdir(folder))
              .filter((n) => /^[a-f0-9]{64}\.bin\.gz$/.test(n))
              .map(async (name) => {
                const stat = await fs.stat(path.join(folder, name));
                return { name, size: stat.size, time: stat.mtimeMs };
              }),
          );
          let total = entries.reduce((n, e) => n + e.size, 0);
          for (const entry of entries.sort((a, b) => a.time - b.time)) {
            if (total <= budget) break;
            if (entry.name === key + ".bin.gz") continue;
            await fs.unlink(path.join(folder, entry.name));
            total -= entry.size;
          }
        };
        const current = queue.then(work, work);
        queue = current.catch(() => {});
        await current;
        send(204);
      } catch (error) {
        send(
          error.status ?? 503,
          error.status ? error.message : "PC geometry cache unavailable",
        );
      }
    });
  };
  return {
    name: "pc-geometry-cache",
    configureServer: install,
    configurePreviewServer: install,
  };
}
