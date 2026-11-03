import fs from "node:fs/promises";
import { createReadStream } from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { randomUUID, createHash } from "node:crypto";
import { defaultProjectDirectory } from "./project-store.mjs";
import { buildEditPreview } from "../src/simple-edit.ts";
import { parsePreset } from "../src/model.ts";
import {
  STUDIO_RENDER_WIDTH,
  STUDIO_RENDER_SAMPLES,
} from "../src/render-policy.ts";

const uuid = /^[a-f0-9-]{36}$/;
const active = (s) =>
  s && !["complete", "error", "cancelled"].includes(s.phase);
export async function atomicJSON(file, value) {
  const temp = file + "." + randomUUID() + ".tmp";
  await fs.writeFile(temp, JSON.stringify(value, null, 2));
  await fs.rename(temp, file);
}
const readJSON = async (file) => JSON.parse(await fs.readFile(file, "utf8"));
export async function releaseClipLock(file, id) {
  try {
    if ((await readJSON(file)).id === id) await fs.unlink(file);
  } catch {}
}
const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};
export function cameraClipRenderSchedule(plan) {
  const staticHold = /^SH010(?:_|$)/.test(plan.point.scene);
  return {
    staticHold,
    renderFrameCount: staticHold ? 1 : plan.frameCount,
    renderSourceStart: staticHold ? plan.point.frame : plan.sourceStart,
    renderEditStart: staticHold
      ? plan.point.frame - plan.sourceStart + plan.editRange[0]
      : plan.editRange[0],
  };
}
export function cameraClipPlan(review, profile, request, controls, layers) {
  if (
    !request ||
    Object.keys(request).some(
      (k) => !["markId", "editRange", "preset", "includeAudio"].includes(k),
    ) ||
    !Array.isArray(request.editRange) ||
    request.editRange.length !== 2 ||
    (request.includeAudio !== undefined &&
      typeof request.includeAudio !== "boolean")
  )
    throw Error("Invalid camera clip request.");
  const marks = buildEditPreview(review, profile).marks.get("simple-edit");
  const matches = marks.filter(
    (m) =>
      m.source.parameterMark.markId === request.markId &&
      m.range.every((n, i) => n === request.editRange[i]),
  );
  if (matches.length !== 1)
    throw Error(
      "The camera point changed. Refresh Studio and select it again.",
    );
  const mark = matches[0],
    frameCount = mark.range[1] - mark.range[0] + 1,
    fps = review.editInfo.fps;
  if (
    !mark.clip ||
    !Number.isInteger(frameCount) ||
    frameCount < 1 ||
    frameCount > 10000 ||
    !Number.isFinite(fps) ||
    fps <= 0 ||
    fps > 240
  )
    throw Error("Unsupported camera range.");
  const sourceStart =
    mark.range[0] - mark.clip.frameStart + mark.clip.sourceStart;
  const preset = parsePreset(request.preset, controls, layers),
    height = Math.round(
      STUDIO_RENDER_WIDTH /
        (mark.source.resolution[0] / mark.source.resolution[1]),
    );
  return {
    schema: "custom-paint-camera-clip-job/1",
    point: mark.source,
    editRange: mark.range,
    sourceStart,
    frameCount,
    // Hold the same representative frame shown in Studio, including its seed.
    ...cameraClipRenderSchedule({
      point: mark.source,
      frameCount,
      sourceStart,
      editRange: mark.range,
    }),
    fps,
    width: STUDIO_RENDER_WIDTH,
    height,
    samples: STUDIO_RENDER_SAMPLES,
    preset,
    profile,
    includeAudio: request.includeAudio !== false,
  };
}
export function cameraClipVideoFilter(plan) {
  const base =
    "vflip,pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=out_color_matrix=bt709:out_range=tv";
  return plan.staticHold && plan.frameCount > 1
    ? `${base},tpad=stop_mode=clone:stop=${plan.frameCount - 1}`
    : base;
}
async function executable(candidates) {
  for (const file of candidates.filter(Boolean)) {
    try {
      await fs.access(file);
      return file;
    } catch {}
  }
  throw Error("Required export software is unavailable.");
}
async function toolsFor(source) {
  const appdata = process.env.APPDATA ?? "",
    programs = process.env.ProgramFiles ?? "C:/Program Files";
  let receipt = {};
  try {
    receipt = await readJSON(path.join(path.dirname(source), "snapshot.json"));
  } catch {}
  const blender = await executable([
    process.env.CUSTOM_PAINT_BLENDER,
    receipt.binary,
    path.join(programs, "Blender Foundation/Blender 5.2/blender.exe"),
  ]);
  const ffmpeg = await executable([
    process.env.CUSTOM_PAINT_FFMPEG,
    ...["5.2", "5.0", "4.5"].map((v) =>
      path.join(
        appdata,
        "Blender Foundation/Blender",
        v,
        "config/animation-roundtrip-tools/ffmpeg.exe",
      ),
    ),
    ...(process.env.PATH ?? "")
      .split(path.delimiter)
      .map((p) => path.join(p, "ffmpeg.exe")),
  ]);
  const chrome = await executable([
    process.env.CUSTOM_PAINT_CHROME,
    path.join(programs, "Google/Chrome/Application/chrome.exe"),
    path.join(
      process.env["ProgramFiles(x86)"] ?? programs,
      "Google/Chrome/Application/chrome.exe",
    ),
  ]);
  return { blender, ffmpeg, chrome };
}
export class CameraClipService {
  constructor({
    projectRoot = process.cwd(),
    directory = process.env.CUSTOM_PAINT_DATA_DIR ?? defaultProjectDirectory,
    disabled = process.env.CUSTOM_PAINT_TEST_STORE === "1" &&
      process.env.CUSTOM_PAINT_CLIP_TEST !== "1",
    launch,
    discover = toolsFor,
  } = {}) {
    this.projectRoot = projectRoot;
    this.directory = path.join(directory, "Camera Clips");
    this.disabled = disabled;
    this.launch = launch;
    this.discover = discover;
  }
  folder(id) {
    if (!uuid.test(id)) throw Error("Invalid export ID.");
    return path.join(this.directory, id);
  }
  async status(id) {
    if (this.disabled)
      return {
        phase: "unavailable",
        message: "Camera clip exports are disabled in this test store.",
      };
    if (!id) {
      try {
        id = (await readJSON(path.join(this.directory, "latest.json"))).id;
      } catch {
        return { phase: "idle" };
      }
    }
    const file = path.join(this.folder(id), "status.json"),
      status = await readJSON(file);
    if (active(status) && !status.pid) {
      try {
        const lock = await readJSON(
          path.join(this.directory, ".active-export"),
        );
        if (lock.id === id) status.pid = lock.pid;
      } catch {}
    }
    if (active(status) && status.pid && !alive(status.pid)) {
      Object.assign(status, {
        phase: "error",
        message: "The PC export process stopped. Start the clip again.",
      });
      await atomicJSON(file, status);
      await releaseClipLock(path.join(this.directory, ".active-export"), id);
    }
    return status;
  }
  async start(request, origin) {
    if (this.disabled)
      throw Error("Camera clip exports are disabled in this test store.");
    await fs.mkdir(this.directory, { recursive: true });
    const lock = path.join(this.directory, ".active-export");
    try {
      const previous = await readJSON(lock);
      if (!alive(previous.pid)) {
        await this.status(previous.id).catch(() => {});
        await releaseClipLock(lock, previous.id);
      }
    } catch (error) {
      if (error instanceof SyntaxError) {
        const stat = await fs.stat(lock);
        if (Date.now() - stat.mtimeMs > 120000) await fs.unlink(lock);
      }
    }
    const handle = await fs.open(lock, "wx").catch((error) => {
      if (error.code === "EEXIST")
        throw Error("Another camera clip export is running.");
      throw error;
    });
    await handle.close();
    let id = randomUUID();
    await atomicJSON(lock, { id, pid: process.pid });
    try {
      const [review, originals, shot, controls] = await Promise.all(
        [
          "public/camera-review/review.json",
          "public/animation/original.json",
          "public/shot/shot.json",
          "public/shot/controls.json",
        ].map((p) => readJSON(path.join(this.projectRoot, p))),
      );
      const plan = cameraClipPlan(
        review,
        originals.shots[0],
        request,
        controls,
        shot.layers.map((l) => l.name),
      );
      if (
        !path.isAbsolute(review.source) ||
        !review.source.toLowerCase().endsWith(".blend")
      )
        throw Error("Refresh from Blender before exporting a camera clip.");
      const bytes = await fs.readFile(review.source);
      if (
        review.sourceSha256 &&
        createHash("sha256").update(bytes).digest("hex") !== review.sourceSha256
      )
        throw Error(
          "The imported Blender snapshot changed. Refresh from Blender first.",
        );
      const binaries = await this.discover(review.source);
      const directory = this.folder(id);
      await fs.mkdir(directory);
      await fs.writeFile(path.join(directory, "source.blend"), bytes);
      const config = {
        ...plan,
        ...binaries,
        id,
        directory,
        projectRoot: this.projectRoot,
        origin,
        source: path.join(directory, "source.blend"),
        lock,
        verifyPixels: process.env.CUSTOM_PAINT_CLIP_TEST === "1",
        outputName: `CustomPaint_${plan.point.scene.replace(/[^A-Za-z0-9_-]/g, "-")}_${plan.editRange.join("-")}_4K.mp4`,
      };
      await atomicJSON(path.join(directory, "plan.json"), config);
      await atomicJSON(path.join(directory, "status.json"), {
        id,
        phase: "starting",
        done: 0,
        total: plan.frameCount,
        range: plan.editRange,
        fps: plan.fps,
        samples: plan.samples,
        message: "Starting PC camera clip export...",
      });
      await atomicJSON(path.join(this.directory, "latest.json"), { id });
      if (this.launch) await this.launch(config);
      else {
        const log = await fs.open(path.join(directory, "worker.log"), "a");
        try {
          const child = spawn(
            process.execPath,
            [
              path.join(this.projectRoot, "tools/camera-clip-worker.mjs"),
              path.join(directory, "plan.json"),
            ],
            {
              cwd: this.projectRoot,
              detached: true,
              windowsHide: true,
              stdio: ["ignore", log.fd, log.fd],
            },
          );
          await new Promise((resolve, reject) => {
            child.once("spawn", resolve);
            child.once("error", reject);
          });
          child.unref();
          await atomicJSON(lock, { id, pid: child.pid });
        } finally {
          await log.close();
        }
      }
      return this.status(id);
    } catch (error) {
      await releaseClipLock(lock, id);
      try {
        await atomicJSON(path.join(this.folder(id), "status.json"), {
          id,
          phase: "error",
          message: String(error.message),
        });
      } catch {}
      throw error;
    }
  }
  async cancel(id) {
    const status = await this.status(id);
    if (active(status))
      await fs.writeFile(
        path.join(this.folder(id), "cancel.request"),
        "cancel",
      );
    return status;
  }
}
export function cameraClipPlugin(options = {}) {
  const service = new CameraClipService(options);
  const install = (server) => {
    server.middlewares.use(async (req, res, next) => {
      const match = req.url
        ?.split("?")[0]
        .match(
          /^\/api\/camera-clips(?:\/([a-f0-9-]{36})(?:\/(download|cancel))?)?$/,
        );
      if (!match) return next();
      const json = (value, status = 200) => {
        res.statusCode = status;
        res.setHeader("Content-Type", "application/json");
        res.setHeader("Cache-Control", "no-store");
        res.end(JSON.stringify(value));
      };
      try {
        if (req.method === "GET") {
          if (match[2] === "download") {
            const status = await service.status(match[1]);
            if (status.phase !== "complete")
              return json({ error: "This clip is not complete." }, 409);
            const file = path.join(service.folder(match[1]), "final.mp4"),
              stat = await fs.stat(file);
            res.setHeader("Content-Type", "video/mp4");
            res.setHeader(
              "Content-Disposition",
              `attachment; filename="${status.outputName}"`,
            );
            res.setHeader("Content-Length", stat.size);
            createReadStream(file).pipe(res);
            return;
          }
          return json(await service.status(match[1]));
        }
        if (req.method !== "POST")
          return json({ error: "Unsupported operation." }, 405);
        const origin = req.headers.origin;
        if (
          !origin ||
          new URL(origin).host !== req.headers.host ||
          req.headers["x-custom-paint-request"] !== "1"
        )
          return json({ error: "Same-origin export requests required." }, 403);
        if (match[1] && match[2] === "cancel")
          return json(await service.cancel(match[1]));
        if (match[1]) return json({ error: "Unsupported operation." }, 405);
        let body = "";
        for await (const chunk of req) {
          body += chunk;
          if (body.length > 1024 * 1024)
            return json({ error: "Export request too large." }, 413);
        }
        const address = server.httpServer.address();
        if (!address || typeof address === "string")
          throw Error("The PC app server is unavailable.");
        return json(
          await service.start(
            JSON.parse(body),
            `http://127.0.0.1:${address.port}`,
          ),
          202,
        );
      } catch (error) {
        return json(
          { error: String(error.message) },
          error.code === "ENOENT" ? 404 : 400,
        );
      }
    });
  };
  return {
    name: "camera-range-clip-export",
    configureServer: install,
    configurePreviewServer: install,
  };
}
