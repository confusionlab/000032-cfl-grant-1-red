/** Local, same-origin frame sink and MP4 encoder for the Blender bridge. */
import { mkdir, readFile, writeFile, stat, readdir } from "node:fs/promises";
import { createReadStream } from "node:fs";
import { resolve, join, sep } from "node:path";
import { randomUUID } from "node:crypto";
import { spawn } from "node:child_process";
import type { IncomingMessage, ServerResponse } from "node:http";
type Job = {
  id: string;
  dir: string;
  fps: number;
  width: number;
  height: number;
  frames: number;
  status: string;
  error?: string;
  audio: {
    asset: string;
    start: number;
    end: number;
    sourceStart: number;
    volume: number;
  }[];
  start: number;
};
const jobs = new Map<string, Job>();
async function body(req: IncomingMessage, max: number) {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > max) throw new Error("Request too large");
    chunks.push(Buffer.from(chunk));
  }
  return Buffer.concat(chunks);
}
function send(res: ServerResponse, value: unknown, code = 200) {
  res.statusCode = code;
  res.setHeader("Content-Type", "application/json");
  res.setHeader("Cache-Control", "no-store");
  res.end(JSON.stringify(value));
}
export function bridgeApi(root: string) {
  return async (
    req: IncomingMessage,
    res: ServerResponse,
    next: () => void,
  ) => {
    const url = new URL(req.url ?? "/", "http://localhost");
    if (!url.pathname.startsWith("/__bridge/")) return next();
    try {
      const origin = req.headers.origin;
      if (origin && new URL(origin).host !== req.headers.host) {
        send(res, { error: "Same-origin requests only" }, 403);
        return;
      }
      if (url.pathname === "/__bridge/status") {
        send(res, { ready: true });
        return;
      }
      if (url.pathname === "/__bridge/renders" && req.method === "POST") {
        const input = JSON.parse((await body(req, 64 * 1024)).toString());
        if (
          !Number.isInteger(input.width) ||
          input.width < 16 ||
          input.width > 8192 ||
          !Number.isInteger(input.height) ||
          input.height < 16 ||
          input.height > 8192 ||
          !Number.isFinite(input.fps) ||
          input.fps <= 0 ||
          input.fps > 240 ||
          !Number.isInteger(input.start)
        )
          throw new Error("Invalid render settings");
        const id = randomUUID(),
          dir = resolve(root, "local/bridge-renders", id);
        await mkdir(join(dir, "frames"), { recursive: true });
        const audio = Array.isArray(input.audio) ? input.audio : [];
        for (const a of audio)
          if (
            typeof a.asset !== "string" ||
            !/^(?:qa\/)?audio\/[a-zA-Z0-9_.-]+$/.test(a.asset) ||
            ![a.start, a.end, a.sourceStart, a.volume].every(Number.isFinite) ||
            a.end <= a.start ||
            a.sourceStart < 0 ||
            a.volume < 0 ||
            a.volume > 10
          )
            throw new Error("Invalid soundtrack data");
        const job: Job = {
          id,
          dir,
          width: input.width,
          height: input.height,
          fps: input.fps,
          start: input.start,
          frames: 0,
          status: "rendering",
          audio,
        };
        jobs.set(id, job);
        await writeFile(
          join(dir, "manifest.json"),
          JSON.stringify(job, null, 2),
        );
        send(res, { id });
        return;
      }
      const match = url.pathname.match(
        /^\/__bridge\/renders\/([a-f0-9-]+)(?:\/(frames\/\d+|finish|video))?$/,
      );
      if (!match) {
        send(res, { error: "Not found" }, 404);
        return;
      }
      let job = jobs.get(match[1]);
      if (!job) {
        try {
          const dir = resolve(root, "local/bridge-renders", match[1]);
          job = JSON.parse(
            await readFile(join(dir, "manifest.json"), "utf8"),
          ) as Job;
          job.dir = dir;
          job.frames = (await readdir(join(dir, "frames"))).filter((name) =>
            /^\d{6}\.png$/.test(name),
          ).length;
          try {
            await stat(join(dir, "Simple-Blender.mp4"));
            job.status = "complete";
          } catch {}
          jobs.set(match[1], job);
        } catch {}
      }
      if (!job) {
        send(
          res,
          {
            error:
              "Render session not found. Completed files remain in local/bridge-renders.",
          },
          404,
        );
        return;
      }
      const action = match[2];
      if (!action) {
        if (job.status === "encoding") {
          try {
            const saved = JSON.parse(
              await readFile(join(job.dir, "manifest.json"), "utf8"),
            );
            if (saved.status === "complete" || saved.status === "failed") {
              job.status = saved.status;
              job.error = saved.error;
            }
          } catch {}
        }
        send(res, {
          id: job.id,
          status: job.status,
          frames: job.frames,
          error: job.error,
          video:
            job.status === "complete"
              ? `/__bridge/renders/${job.id}/video`
              : undefined,
        });
        return;
      }
      if (action.startsWith("frames/") && req.method === "POST") {
        if (job.status !== "rendering")
          throw new Error("Render is no longer accepting frames");
        const index = Number(action.slice(7));
        if (index !== job.frames)
          throw new Error("Frames must arrive in order");
        const png = await body(req, 64 * 1024 * 1024);
        if (
          png.length < 24 ||
          png.readUInt32BE(0) !== 0x89504e47 ||
          png.readUInt32BE(16) !== job.width ||
          png.readUInt32BE(20) !== job.height
        )
          throw new Error("Frame dimensions or PNG header do not match");
        await writeFile(
          join(job.dir, "frames", String(index).padStart(6, "0") + ".png"),
          png,
        );
        job.frames++;
        send(res, { frames: job.frames });
        return;
      }
      if (action === "finish" && req.method === "POST") {
        if (job.status !== "rendering" || job.frames < 1)
          throw new Error("No unfinished frames to encode");
        job.status = "encoding";
        const args = [
          "-y",
          "-framerate",
          String(job.fps),
          "-i",
          join(job.dir, "frames/%06d.png"),
        ];
        const duration = job.frames / job.fps;
        const tracks = job.audio.filter(
          (a) => a.end > job.start && a.start < job.start + job.frames,
        );
        for (const a of tracks)
          args.push("-i", resolve(root, "public/bridge", a.asset));
        if (tracks.length) {
          const filters = tracks.map((a, i) => {
            const offset = Math.max(0, job.start - a.start) / job.fps;
            const delay = Math.max(0, a.start - job.start) / job.fps;
            const end = Math.min(
              duration - delay,
              (a.end - Math.max(job.start, a.start)) / job.fps,
            );
            return `[${i + 1}:a]atrim=start=${a.sourceStart + offset}:duration=${end},asetpts=PTS-STARTPTS,volume=${a.volume},adelay=${Math.round(delay * 1000)}:all=1[a${i}]`;
          });
          filters.push(
            tracks.map((_, i) => `[a${i}]`).join("") +
              `amix=inputs=${tracks.length}:normalize=0,apad,atrim=duration=${duration}[audio]`,
          );
          args.push(
            "-filter_complex",
            filters.join(";"),
            "-map",
            "0:v",
            "-map",
            "[audio]",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
          );
        }
        args.push(
          "-vf",
          "pad=ceil(iw/2)*2:ceil(ih/2)*2",
          "-c:v",
          "libx264",
          "-preset",
          "fast",
          "-crf",
          "16",
          "-pix_fmt",
          "yuv420p",
          "-movflags",
          "+faststart",
          "-t",
          String(duration),
          join(job.dir, "Simple-Blender.mp4"),
        );
        const process = spawn("ffmpeg", args, {
          stdio: ["ignore", "ignore", "pipe"],
        });
        let log = "";
        process.stderr.on("data", (data) => {
          log = (log + data.toString()).slice(-16000);
        });
        process.on("error", (e) => {
          job.status = "failed";
          job.error = "ffmpeg could not start: " + e.message;
        });
        process.on("close", async (code) => {
          if (code === 0) job.status = "complete";
          else {
            job.status = "failed";
            job.error = log.slice(-2000);
          }
          await writeFile(join(job.dir, "encoding.log"), log);
          await writeFile(
            join(job.dir, "manifest.json"),
            JSON.stringify(job, null, 2),
          );
        });
        send(res, { id: job.id, status: job.status });
        return;
      }
      if (action === "video" && job.status === "complete") {
        const file = join(job.dir, "Simple-Blender.mp4");
        const info = await stat(file);
        res.setHeader("Content-Type", "video/mp4");
        res.setHeader(
          "Content-Disposition",
          'attachment; filename="Simple-Blender.mp4"',
        );
        res.setHeader("Content-Length", info.size);
        createReadStream(file).pipe(res);
        return;
      }
      send(res, { error: "Invalid render action" }, 400);
    } catch (e) {
      send(res, { error: e instanceof Error ? e.message : String(e) }, 400);
    }
  };
}
