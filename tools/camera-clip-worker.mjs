/** PC-owned, isolated Blender + hardware Chromium job. Never loads the live scene. */
import fs from "node:fs/promises";
import { createReadStream } from "node:fs";
import path from "node:path";
import http from "node:http";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { randomUUID, createHash } from "node:crypto";
import {
  atomicJSON,
  releaseClipLock,
  cameraClipVideoFilter,
  cameraClipRenderSchedule,
} from "./camera-clips.mjs";

const originalConfig = JSON.parse(await fs.readFile(process.argv[2], "utf8"));
// Upgrade requests from an already-running app server as well as new plans.
// Persist before Blender reads the same plan; both stages must render once.
const config = {
  ...originalConfig,
  ...cameraClipRenderSchedule(originalConfig),
};
await atomicJSON(process.argv[2], config);
const renderFrameCount = config.renderFrameCount ?? config.frameCount;
const renderSourceStart = config.renderSourceStart ?? config.sourceStart;
const renderEditStart = config.renderEditStart ?? config.editRange[0];
const rolling = path.join(config.directory, "rolling");
await fs.mkdir(rolling, { recursive: true });
const statusFile = path.join(config.directory, "status.json");
let state = {
  id: config.id,
  pid: process.pid,
  phase: "starting",
  done: 0,
  total: config.frameCount,
  renderTotal: renderFrameCount,
  renderedFrames: 0,
  staticHold: Boolean(config.staticHold),
  range: config.editRange,
  fps: config.fps,
  samples: config.samples,
  width: config.width,
  height: Math.ceil(config.height / 2) * 2,
  outputName: config.outputName,
};
let updates = Promise.resolve();
const save = (patch) => {
  state = { ...state, ...patch };
  const value = { ...state };
  updates = updates.then(() => atomicJSON(statusFile, value));
  return updates;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let producer,
  encoder,
  browser,
  server,
  ws,
  index = 0,
  receiving = false,
  cancelTimer,
  failure;
const commands = new Set();
let resolveDone,
  rejectDone,
  settled = false;
const done = new Promise((a, b) => {
  resolveDone = a;
  rejectDone = b;
});
done.catch(() => {});
const fail = (error) => {
  failure ??= error;
  if (!settled) {
    settled = true;
    rejectDone(failure);
  }
  for (const child of [producer, encoder, browser, ...commands])
    if (child && child.exitCode === null) child.kill();
};
const check = () => {
  if (failure) throw failure;
};
const childExit = (child) =>
  new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("close", (code) =>
      code === 0
        ? resolve()
        : reject(Error("Export process exited with code " + code)),
    );
  });
async function launch(exe, args, logName) {
  const log = await fs.open(path.join(config.directory, logName), "a");
  const child = spawn(exe, args, {
    cwd: config.projectRoot,
    windowsHide: true,
    stdio: ["pipe", log.fd, log.fd],
  });
  await log.close();
  return child;
}
async function command(args) {
  return new Promise((resolve, reject) => {
    const c = spawn(config.ffmpeg, args, {
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "",
      stderr = "";
    commands.add(c);
    c.stdout.on("data", (b) => (stdout += b));
    c.stderr.on("data", (b) => (stderr = (stderr + b).slice(-12000)));
    c.once("error", reject);
    c.once("close", (code) => {
      commands.delete(c);
      if (failure) return reject(failure);
      code === 0
        ? resolve({ stdout, stderr })
        : reject(
            Error("Video encoding/verification failed: " + stderr.slice(-1500)),
          );
    });
  });
}
try {
  await save({ message: "Preparing the imported Blender snapshot..." });
  cancelTimer = setInterval(() => {
    fs.access(path.join(config.directory, "cancel.request"))
      .then(() =>
        fail(
          Object.assign(Error("Camera clip export cancelled."), {
            cancelled: true,
          }),
        ),
      )
      .catch(() => {});
  }, 300);
  const partial = path.join(config.directory, "painted.mp4");
  encoder = await launch(
    config.ffmpeg,
    [
      "-hide_banner",
      "-loglevel",
      "error",
      "-y",
      "-f",
      "rawvideo",
      "-pixel_format",
      "rgba",
      "-video_size",
      `${config.width}x${config.height}`,
      "-framerate",
      String(config.fps),
      "-i",
      "pipe:0",
      "-vf",
      cameraClipVideoFilter(config),
      ...(config.staticHold ? ["-frames:v", String(config.frameCount)] : []),
      "-c:v",
      "libx264",
      "-preset",
      "medium",
      "-crf",
      "14",
      "-pix_fmt",
      "yuv420p",
      "-color_primaries",
      "bt709",
      "-color_trc",
      "bt709",
      "-colorspace",
      "bt709",
      "-color_range",
      "tv",
      "-movflags",
      "+faststart",
      partial,
    ],
    "encoder.log",
  );
  const encoded = childExit(encoder);
  encoded.catch(fail);
  encoder.stdin.on("error", fail);
  const token = randomUUID(),
    frameBytes = config.width * config.height * 4;
  let lastRequest = Date.now(),
    finishStarted = false;
  server = http.createServer(async (req, res) => {
    res.setHeader("Access-Control-Allow-Origin", config.origin);
    res.setHeader("Access-Control-Allow-Headers", "Content-Type");
    res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
    res.setHeader("Cache-Control", "no-store");
    const json = (value, code = 200) => {
      res.statusCode = code;
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify(value));
    };
    if (req.method === "OPTIONS") {
      res.end();
      return;
    }
    if (!req.url?.startsWith("/" + token + "/"))
      return json({ error: "Unknown export." }, 404);
    if (req.method === "POST" && req.headers.origin !== config.origin)
      return json({ error: "Wrong origin." }, 403);
    lastRequest = Date.now();
    const route = req.url.slice(token.length + 1).split("?")[0];
    try {
      if (req.method === "GET" && route === "/plan")
        return json({
          api: `http://127.0.0.1:${server.address().port}/${token}`,
          width: config.width,
          height: config.height,
          fps: config.fps,
          samples: config.samples,
          total: renderFrameCount,
          preset: config.preset,
          profile: {
            ...config.profile,
            frames: [],
            colorOccluderMesh: undefined,
          },
        });
      if (req.method === "GET" && route.startsWith("/assets/")) {
        const asset = route.slice(8);
        if (!/^inputs\/[A-Za-z0-9-]+\/frame-\d{6}\.(bin|exr)$/.test(asset))
          return json({ error: "Invalid source asset." }, 400);
        const file = path.join(rolling, asset),
          stat = await fs.stat(file);
        res.setHeader("Content-Length", stat.size);
        res.setHeader("Content-Type", "application/octet-stream");
        createReadStream(file).pipe(res);
        return;
      }
      if (req.method === "GET" && route === "/next") {
        if (index === renderFrameCount) return json({ complete: true });
        const file = path.join(
          rolling,
          `frame-${String(index).padStart(6, "0")}.json`,
        );
        try {
          return json({
            index,
            frame: JSON.parse(await fs.readFile(file, "utf8")),
          });
        } catch (error) {
          if (error.code === "ENOENT") return json({ ready: false });
          throw error;
        }
      }
      if (req.method === "POST" && route === "/graphics") {
        let body = "";
        for await (const b of req) {
          body += b;
          if (body.length > 4096) throw Error("Invalid GPU report.");
        }
        const { graphics } = JSON.parse(body);
        if (
          typeof graphics !== "string" ||
          /SwiftShader|llvmpipe|softpipe|software|Basic Render/i.test(graphics)
        )
          throw Error("Hardware GPU rendering is unavailable.");
        await save({
          phase: "rendering",
          graphics,
          message: "Evaluating Blender frames and painting on the PC GPU...",
        });
        return json({ ok: true });
      }
      if (req.method === "POST" && route === "/error") {
        let text = "";
        for await (const b of req) text += b;
        if (text.length > 16000) text = text.slice(-16000);
        throw Error(text);
      }
      const frame = route.match(/^\/frame\/(\d+)$/);
      if (req.method === "POST" && frame) {
        if (
          receiving ||
          Number(frame[1]) !== index ||
          Number(req.headers["content-length"]) !== frameBytes
        )
          throw Error("Unexpected or incomplete painted frame.");
        receiving = true;
        const capture =
          config.verifyPixels &&
          renderSourceStart + index === config.point.frame
            ? await fs.open(path.join(config.directory, "approval.rgba"), "w")
            : null;
        let bytes = 0;
        const hash = createHash("sha256");
        try {
          for await (const b of req) {
            bytes += b.length;
            if (bytes > frameBytes) throw Error("Painted frame too large.");
            hash.update(b);
            if (capture) await capture.write(b);
            if (!encoder.stdin.write(b)) await once(encoder.stdin, "drain");
          }
        } finally {
          await capture?.close();
        }
        if (bytes !== frameBytes) throw Error("Truncated painted frame.");
        await fs.appendFile(
          path.join(config.directory, "frame-checksums.jsonl"),
          JSON.stringify({
            index,
            editFrame: renderEditStart + index,
            sourceFrame: renderSourceStart + index,
            repeat: config.staticHold ? config.frameCount : 1,
            sha256: hash.digest("hex"),
          }) + "\n",
        );
        await fs.writeFile(
          path.join(rolling, `frame-${String(index).padStart(6, "0")}.ack`),
          "painted",
        );
        index++;
        receiving = false;
        await save({
          phase: "rendering",
          done: config.staticHold ? config.frameCount : index,
          renderedFrames: index,
          message: config.staticHold
            ? `Painted one SH010 frame · held for ${config.frameCount} output frames`
            : `Painted ${index}/${config.frameCount} frames`,
        });
        return json({ ok: true });
      }
      if (req.method === "POST" && route === "/finish") {
        if (index !== renderFrameCount)
          throw Error("The camera range is incomplete.");
        json({ ok: true });
        if (!finishStarted) {
          finishStarted = true;
          encoder.stdin.end();
          encoded
            .then(() => {
              if (!settled) {
                settled = true;
                resolveDone();
              }
            })
            .catch(fail);
        }
        return;
      }
      return json({ error: "Unknown export operation." }, 404);
    } catch (error) {
      receiving = false;
      if (!res.headersSent) json({ error: String(error.message) }, 500);
      else res.destroy();
      fail(error);
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const api = `http://127.0.0.1:${server.address().port}/${token}`;
  producer = await launch(
    config.blender,
    [
      "-b",
      "--python-exit-code",
      "1",
      "--python",
      path.join(config.projectRoot, "tools/export_camera_review.py"),
      "--",
      "--source",
      config.source,
      "--output",
      rolling,
      "--clip-plan",
      process.argv[2],
    ],
    "source.log",
  );
  const sourced = childExit(producer);
  sourced.catch(fail);
  const profile = path.join(config.directory, "chrome");
  await fs.mkdir(profile);
  browser = await launch(
    config.chrome,
    [
      "--headless=new",
      "--use-angle=d3d11",
      "--force-high-performance-gpu",
      "--disable-software-rasterizer",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-timer-throttling",
      "--remote-debugging-port=0",
      "--remote-debugging-address=127.0.0.1",
      `--user-data-dir=${profile}`,
      "about:blank",
    ],
    "chrome.log",
  );
  let port;
  for (let n = 0; n < 600 && !port; n++) {
    check();
    try {
      port = Number(
        (
          await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")
        ).split("\n")[0],
      );
    } catch {
      await sleep(100);
    }
  }
  if (!port) throw Error("The PC renderer did not start.");
  const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.once
      ? ws.once("open", resolve)
      : ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  ws.send(
    JSON.stringify({
      id: 1,
      method: "Page.navigate",
      params: {
        url:
          config.origin +
          "/camera-clip-render.html?plan=" +
          encodeURIComponent(api + "/plan"),
      },
    }),
  );
  const timeout = setInterval(() => {
    if (Date.now() - lastRequest > 180000)
      fail(Error("The PC renderer stopped responding."));
  }, 5000);
  try {
    await done;
  } finally {
    clearInterval(timeout);
  }
  await sourced;
  check();
  await save({
    phase: "encoding",
    message: "Adding music and checking the completed clip...",
  });
  const music = path.join(rolling, "music.wav"),
    final = path.join(config.directory, "final.mp4");
  let audio = false;
  try {
    audio = (await fs.stat(music)).size > 44;
  } catch {}
  if (audio)
    await command([
      "-v",
      "error",
      "-y",
      "-i",
      partial,
      "-i",
      music,
      "-map",
      "0:v:0",
      "-map",
      "1:a:0",
      "-c:v",
      "copy",
      "-c:a",
      "aac",
      "-b:a",
      "320k",
      "-t",
      String(config.frameCount / config.fps),
      "-movflags",
      "+faststart",
      final,
    ]);
  else await fs.copyFile(partial, final);
  const decoded = await command([
    "-v",
    "error",
    "-i",
    final,
    "-map",
    "0:v:0",
    "-f",
    "null",
    "-",
    "-progress",
    "pipe:1",
    "-nostats",
  ]);
  const count = Number(
    [...decoded.stdout.matchAll(/^frame=(\d+)/gm)].at(-1)?.[1],
  );
  if (count !== config.frameCount)
    throw Error(
      `Video verification found ${count}, expected ${config.frameCount} frames.`,
    );
  check();
  await atomicJSON(path.join(config.directory, "verification.json"), {
    decodedFrames: count,
    renderedFrames: index,
    staticHold: Boolean(config.staticHold),
    renderSourceStart,
    renderEditStart,
    editRange: config.editRange,
    sourceStart: config.sourceStart,
    fps: config.fps,
    samples: config.samples,
    width: config.width,
    height: Math.ceil(config.height / 2) * 2,
    paintedHeight: config.height,
    audio,
    graphics: state.graphics,
  });
  await save({
    phase: "complete",
    message: "Camera clip ready to download.",
    completedAt: new Date().toISOString(),
    audio,
    verifiedFrames: count,
  });
} catch (error) {
  error = failure ?? error;
  await save({
    phase: error.cancelled ? "cancelled" : "error",
    message: String(error.message).slice(-1600),
  });
} finally {
  clearInterval(cancelTimer);
  try {
    ws?.send(JSON.stringify({ id: 999, method: "Browser.close" }));
    await sleep(150);
    ws?.close();
  } catch {}
  for (const child of [producer, encoder, browser, ...commands])
    if (child && child.exitCode === null) child.kill();
  server?.closeAllConnections();
  server?.close();
  await updates;
  await releaseClipLock(config.lock, config.id);
}
