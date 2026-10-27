import http from "node:http";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { readFile, writeFile, mkdir, stat, realpath } from "node:fs/promises";
import { createReadStream, createWriteStream } from "node:fs";
import { randomUUID } from "node:crypto";
import { spawn } from "node:child_process";
import { Worker } from "node:worker_threads";
import { AnimationClip } from "three";
import { animatedGlb, trimMotion } from "../src/mocap/retarget.ts";
import { readDuets, duetFile, publicDuets } from "./mocap-duets.mjs";
import {
  readLibraryCatalog,
  resolvePrivate,
  sourceFilePath,
  originalFiles,
} from "./mocap-catalog.mjs";
export { resolvePrivate } from "./mocap-catalog.mjs";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const CACHE = "preview-v1";
const TYPES = {
  ".json": "application/json",
  ".glb": "model/gltf-binary",
  ".bvh": "text/plain",
  ".mp4": "video/mp4",
  ".m4v": "video/mp4",
  ".mov": "video/quicktime",
  ".fbx": "application/octet-stream",
  ".c3d": "application/octet-stream",
  ".txt": "text/plain",
};
async function json(file) {
  return JSON.parse(await readFile(file, "utf8"));
}
async function fileResponse(req, res, file) {
  const s = await stat(file),
    range = req.headers.range;
  const headers = {
    "Content-Type":
      TYPES[path.extname(file).toLowerCase()] ?? "application/octet-stream",
    "Accept-Ranges": "bytes",
    "Cache-Control": "no-cache",
  };
  if (range) {
    const match = range.match(/^bytes=(\d+)-(\d*)$/);
    if (!match) {
      res.writeHead(416, { "Content-Range": `bytes */${s.size}` });
      res.end();
      return;
    }
    const start = Number(match[1]),
      end = Math.min(match[2] ? Number(match[2]) : s.size - 1, s.size - 1);
    if (start > end || start >= s.size) {
      res.writeHead(416, { "Content-Range": `bytes */${s.size}` });
      res.end();
      return;
    }
    res.writeHead(206, {
      ...headers,
      "Content-Length": end - start + 1,
      "Content-Range": `bytes ${start}-${end}/${s.size}`,
    });
    createReadStream(file, { start, end }).pipe(res);
  } else {
    res.writeHead(200, { ...headers, "Content-Length": s.size });
    createReadStream(file).pipe(res);
  }
}
export async function createLibraryServer(
  config,
  { viteMiddleware, port = 5180 } = {},
) {
  const root = await realpath(config.library);
  const jobs = new Map(),
    pending = new Map();
  const token = randomUUID();
  let exporting = false;
  async function catalog() {
    return readLibraryCatalog(root);
  }
  async function motion(entry) {
    const dest = resolvePrivate(root, `${CACHE}/${entry.id}.json`);
    try {
      await stat(dest);
      return dest;
    } catch {}
    if (!pending.has(entry.id)) {
      const task = new Promise((resolve, reject) => {
        const worker = new Worker(
          new URL("./mocap-worker.mjs", import.meta.url),
          {
            workerData: {
              root,
              sourcePath: sourceFilePath(root, entry.files.bvh),
              id: entry.id,
            },
          },
        );
        worker.on("message", (data) =>
          data.ok ? resolve(dest) : reject(new Error(data.error)),
        );
        worker.on("error", reject);
        worker.on("exit", (code) => {
          if (code) reject(new Error(`Motion conversion stopped (${code})`));
        });
      }).finally(() => pending.delete(entry.id));
      pending.set(entry.id, task);
    }
    return pending.get(entry.id);
  }
  async function exportSelection(job, entry, body) {
    exporting = true;
    const folder = resolvePrivate(root, `Selections/${job.id}`);
    try {
      job.message = "Preparing Red motion…";
      const cached = await json(await motion(entry));
      const start = body.start,
        end = body.end;
      const clip = trimMotion(
        AnimationClip.parse(cached.clip),
        start,
        end,
        cached.info.fps,
        body.inPlace === true,
      );
      await mkdir(folder, { recursive: true });
      await writeFile(
        path.join(folder, "selection.glb"),
        animatedGlb(await readFile(path.join(root, "model/red.glb")), clip),
      );
      const receipt = {
        schema: "dance-library-selection-1",
        id: entry.id,
        performer: entry.performer,
        tags: entry.tags,
        source:
          entry.files.bvh.role === "derived"
            ? entry.files.fbx
            : entry.files.bvh,
        previewSource: entry.files.bvh,
        recovery: entry.recovery,
        sourceName: entry.source,
        sourceUrl: entry.sourceUrl,
        licenseUrl: entry.licenseUrl,
        credit: entry.credit,
        start,
        end,
        frames: end - start + 1,
        fps: cached.info.fps,
        sourceFps: cached.info.sourceFps,
        inPlace: body.inPlace === true,
        cascadeur: config.cascadeur,
        output: folder,
        copyToCascadeur: body.cascadeur === true,
      };
      const request = path.join(folder, "selection.json");
      await writeFile(request, JSON.stringify(receipt, null, 2));
      job.message = body.cascadeur
        ? "Exporting and opening in Cascadeur…"
        : "Exporting selected FBX…";
      const log = createWriteStream(path.join(folder, "export.log"));
      const child = spawn(
        config.blender,
        [
          "--background",
          "--factory-startup",
          "--python-exit-code",
          "1",
          "--python",
          path.join(REPO, "tools/mocap_export.py"),
          "--",
          request,
        ],
        { cwd: REPO, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] },
      );
      child.stdout.pipe(log);
      child.stderr.pipe(log);
      await new Promise((resolve, reject) => {
        child.on("error", reject);
        child.on("exit", (code) =>
          code === 0
            ? resolve()
            : reject(
                new Error(
                  `Blender export failed (${code}); see ${folder}/export.log`,
                ),
              ),
        );
      });
      log.end();
      const result = await json(path.join(folder, "result.json"));
      if (result.status !== "completed") throw new Error(result.message);
      Object.assign(job, {
        status: "completed",
        message: body.cascadeur
          ? "Copied in Cascadeur. Select a Red controller and the destination interval, then Edit → Retargeting paste."
          : "Selected FBX is ready.",
        folder,
        file: `/api/mocap/selections/${job.id}/selection.fbx`,
        ...result,
      });
    } catch (error) {
      Object.assign(job, { status: "error", message: String(error) });
      // Native transfer can fail after the exact FBX has already been saved.
      // Keep that useful result available in the browser as well as on disk.
      try {
        await stat(path.join(folder, "selection.fbx"));
        job.file = `/api/mocap/selections/${job.id}/selection.fbx`;
        const result = await json(path.join(folder, "result.json"));
        const detail = String(result.message ?? error)
          .trim()
          .split(/\r?\n/)
          .at(-1)
          .replace(/^\w*Error:\s*/, "");
        job.message = `FBX saved. Cascadeur transfer failed: ${detail}`;
      } catch {}
    } finally {
      exporting = false;
    }
  }
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    const reply = (status, data) => {
      res.writeHead(status, {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      });
      res.end(JSON.stringify(data));
    };
    try {
      // Loopback-only, same-origin writes. A website cannot launch local native
      // work through a forged form or a cross-origin JSON request.
      if (
        req.headers.origin &&
        req.headers.origin !== `http://127.0.0.1:${port}` &&
        req.headers.origin !== `http://localhost:${port}`
      ) {
        reply(403, { error: "Use the local Motion Library page." });
        return;
      }
      if (url.pathname === "/api/mocap/catalog") {
        const data = await catalog();
        const files = originalFiles(data.clips);
        reply(200, {
          ...data,
          library: root,
          token,
          download: {
            total: files.length,
            complete: files.filter((f) =>
              ["downloaded", "preserved"].includes(f.status),
            ).length,
            bytes: files.reduce((n, f) => n + (f.bytes ?? 0), 0),
          },
        });
        return;
      }
      if (url.pathname === "/api/mocap/model") {
        await fileResponse(req, res, path.join(root, "model/red.glb"));
        return;
      }
      if (url.pathname === "/api/mocap/duets") {
        reply(200, publicDuets(await readDuets(root)));
        return;
      }
      const duet = url.pathname.match(/^\/api\/mocap\/duets\/([A-Za-z0-9_-]+)\/(preview|bundle|fbx)$/);
      if (duet) {
        const entry = (await readDuets(root)).samples.find((s) => s.id === duet[1]);
        const file = entry && duetFile(root, entry, duet[2]);
        if (!file) {
          reply(404, { error: "Unknown duet file" });
          return;
        }
        await fileResponse(req, res, file);
        return;
      }
      if (url.pathname.startsWith("/api/mocap/motion/")) {
        const id = decodeURIComponent(
          url.pathname.slice("/api/mocap/motion/".length),
        );
        const entry = (await catalog()).clips.find((c) => c.id === id);
        if (!entry?.files.bvh) {
          reply(404, { error: "Unknown motion" });
          return;
        }
        await fileResponse(req, res, await motion(entry));
        return;
      }
      if (url.pathname.startsWith("/api/mocap/original/")) {
        const filename = decodeURIComponent(
          url.pathname.slice("/api/mocap/original/".length),
        );
        const file = (await catalog()).clips
          .flatMap((c) => Object.values(c.files))
          .find((f) => f.filename === filename);
        if (!file) {
          reply(404, { error: "Unknown original" });
          return;
        }
        await fileResponse(req, res, sourceFilePath(root, file));
        return;
      }
      if (url.pathname === "/api/mocap/export" && req.method === "POST") {
        if (req.headers["x-motion-token"] !== token) {
          reply(403, { error: "Refresh the Motion Library page." });
          return;
        }
        if (exporting) {
          reply(409, { error: "A selection is already being prepared." });
          return;
        }
        let text = "";
        for await (const chunk of req) {
          text += chunk;
          if (text.length > 4096) {
            reply(413, { error: "Request too large" });
            return;
          }
        }
        const body = JSON.parse(text),
          entry = (await catalog()).clips.find((c) => c.id === body.id);
        if (
          !entry?.files.bvh ||
          !Number.isInteger(body.start) ||
          !Number.isInteger(body.end)
        ) {
          reply(400, { error: "Choose a valid motion and frame range." });
          return;
        }
        const job = {
          id: randomUUID(),
          status: "running",
          message: "Starting…",
        };
        jobs.set(job.id, job);
        exporting = true;
        void exportSelection(job, entry, body);
        reply(202, job);
        return;
      }
      if (url.pathname.startsWith("/api/mocap/jobs/")) {
        const job = jobs.get(url.pathname.split("/").at(-1));
        reply(job ? 200 : 404, job ?? { error: "Unknown job" });
        return;
      }
      const selection = url.pathname.match(
        /^\/api\/mocap\/selections\/([0-9a-f-]+)\/selection\.fbx$/,
      );
      if (selection) {
        const job = jobs.get(selection[1]);
        if (!job?.file) {
          reply(404, { error: "Selection is not ready" });
          return;
        }
        await fileResponse(
          req,
          res,
          resolvePrivate(root, `Selections/${job.id}/selection.fbx`),
        );
        return;
      }
      if (url.pathname.startsWith("/api/")) {
        reply(404, { error: "Unknown endpoint" });
        return;
      }
      if (url.pathname === "/") {
        res.writeHead(302, { Location: "/mocap.html" });
        res.end();
        return;
      }
      if (viteMiddleware)
        viteMiddleware(req, res, () => {
          res.writeHead(404);
          res.end();
        });
      else {
        res.writeHead(404);
        res.end();
      }
    } catch (error) {
      reply(error.code === "ENOENT" ? 404 : 500, { error: String(error) });
    }
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", resolve);
  });
  return { server, root, motion, catalog, jobs };
}
if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  const config = await json(path.join(REPO, "local/mocap-config.json")).catch(
    () => {
      throw new Error(
        "Run the Motion Library setup first; see docs/motion-library.md.",
      );
    },
  );
  const { createServer } = await import("vite");
  const vite = await createServer({
    root: REPO,
    server: { middlewareMode: true, hmr: false },
    appType: "mpa",
  });
  const { server } = await createLibraryServer(config, {
    viteMiddleware: vite.middlewares,
  });
  console.log("Motion Library: http://127.0.0.1:5180/mocap.html");
  for (const signal of ["SIGINT", "SIGTERM"])
    process.on(signal, () => {
      server.close();
      void vite.close();
    });
}
