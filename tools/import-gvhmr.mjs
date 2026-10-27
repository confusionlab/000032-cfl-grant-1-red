import { parseArgs } from "node:util";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { createReadStream, constants } from "node:fs";
import {
  copyFile,
  readFile,
  writeFile,
  mkdir,
  rename,
  stat,
} from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { resolvePrivate } from "./mocap-catalog.mjs";
import { verifyBvhSamples } from "./mocap-bvh.mjs";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const json = async (file) =>
  JSON.parse((await readFile(file, "utf8")).replace(/^\uFEFF/, ""));
const optionalJson = async (file, fallback) => {
  try {
    return await json(file);
  } catch (error) {
    if (error.code === "ENOENT") return fallback;
    throw error;
  }
};
export async function sha256(file) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest("hex");
}
async function preserve(source, target) {
  const digest = await sha256(source);
  try {
    await copyFile(source, target, constants.COPYFILE_EXCL);
  } catch (error) {
    if (error.code !== "EEXIST") throw error;
  }
  if ((await sha256(target)) !== digest)
    throw new Error(`Preserving different existing file: ${target}`);
  return digest;
}
export function validateRecovery(completed, recovered, fbx) {
  const motion = recovered.conversion;
  if (
    completed.status !== "completed" ||
    recovered.status !== "motion-recovered" ||
    !Number.isSafeInteger(motion?.frames) ||
    motion.frames < 2 ||
    motion.fps !== 30 ||
    motion.joints?.length !== 22 ||
    fbx.frames !== motion.frames ||
    fbx.fps !== 30 ||
    fbx.jointsChecked !== 22 ||
    !Number.isFinite(motion.maxSourceJointErrorMeters) ||
    motion.maxSourceJointErrorMeters > 0.001 ||
    !Number.isFinite(fbx.maxFbxRoundtripErrorMeters) ||
    fbx.maxFbxRoundtripErrorMeters > 0.001
  )
    throw new Error("Use a completed, verified 22-joint GVHMR run");
  if (
    !/^[a-f0-9]{64}$/.test(recovered.sourceSha256) ||
    !/^[a-f0-9]{64}$/.test(fbx.fbxSha256) ||
    path.basename(recovered.sourceVideo) !== recovered.sourceVideo ||
    /[\\\x00-\x1f]/.test(recovered.sourceVideo)
  )
    throw new Error("Invalid source video or verification hashes");
  if (
    ![".mp4", ".mov", ".m4v"].includes(
      path.extname(recovered.sourceVideo).toLowerCase(),
    )
  )
    throw new Error("Use an original MOV/MP4 source video");
  return motion;
}

export async function importGvhmr(config, directory, title) {
  const run = path.resolve(directory),
    runId = path.basename(run);
  if (!/^\d{8}-\d{6}-[a-f0-9]{8}$/.test(runId))
    throw new Error("Use a GVHMR run directory with its original ID");
  const root = path.resolve(config.library),
    base = resolvePrivate(root, "imports/gvhmr");
  const completed = await json(path.join(run, "completed.json"));
  const recovered = await json(path.join(run, "recovery/recovery.json"));
  const fbx = await json(
    path.join(run, "recovery/exports/fbx-verification.json"),
  );
  const motion = validateRecovery(completed, recovered, fbx);
  const source = path.join(run, "recovery/source", recovered.sourceVideo);
  const sourceFbx = path.join(run, "recovery/exports/motion.fbx");
  if (
    (await sha256(source)) !== recovered.sourceSha256 ||
    (await sha256(sourceFbx)) !== fbx.fbxSha256
  )
    throw new Error(
      "Recovered source video or FBX differs from its verification receipt",
    );
  for (const folder of ["source", "derived", "provenance"])
    await mkdir(path.join(base, folder), { recursive: true });
  const id = `GVHMR_${runId.replaceAll("-", "_")}`;
  const manifestPath = path.join(base, "catalog.json");
  const manifest = await optionalJson(manifestPath, {
    schema: "motion-library-import-1",
    source: "GVHMR",
    clips: [],
  });
  if (
    manifest.schema !== "motion-library-import-1" ||
    manifest.source !== "GVHMR" ||
    !Array.isArray(manifest.clips)
  )
    throw new Error("Invalid existing GVHMR catalog");
  const prior = manifest.clips.find((clip) => clip.id === id);
  const sourceBvh = path.join(run, "recovery/exports/motion.bvh");
  if (
    prior &&
    (prior.files.fbx.sha256 !== fbx.fbxSha256 ||
      prior.files.bvh.sha256 !== (await sha256(sourceBvh)))
  )
    throw new Error(
      "Refusing to replace an imported recovery with different motion",
    );
  const jointHash = await sha256(
    path.join(run, "recovery/exports/motion-joints.npz"),
  );
  const samplesPath = path.join(base, "provenance", id + ".samples.json");
  if (!(await optionalJson(samplesPath, null))) {
    await new Promise((resolve, reject) => {
      const child = spawn(
        config.blender,
        [
          "--background",
          "--factory-startup",
          "--python-exit-code",
          "1",
          "--python",
          path.join(REPO, "tools/gvhmr/library_samples.py"),
          "--",
          run,
          samplesPath,
        ],
        { windowsHide: true, stdio: ["ignore", "pipe", "pipe"] },
      );
      let log = "";
      child.stdout.on("data", (chunk) => {
        log += chunk;
      });
      child.stderr.on("data", (chunk) => {
        log += chunk;
      });
      child.on("error", reject);
      child.on("exit", async (code) => {
        try {
          await writeFile(samplesPath + ".log", log);
        } catch (error) {
          reject(error);
          return;
        }
        code === 0
          ? resolve()
          : reject(
              new Error(
                `Source joint extraction failed; see ${samplesPath}.log`,
              ),
            );
      });
    });
  }
  const samples = await json(samplesPath);
  if (
    samples.sourceJointSha256 !== jointHash ||
    samples.fps !== motion.fps ||
    samples.samples.length !== motion.frames
  )
    throw new Error("Source joint samples differ from the recovered run");
  const verification = verifyBvhSamples(
    await readFile(sourceBvh, "utf8"),
    samples.samples,
    samples.fps,
  );
  const files = {};
  for (const [format, filename, role] of [
    ["bvh", sourceBvh, "derived"],
    ["fbx", sourceFbx, "derived"],
    [path.extname(source).slice(1).toLowerCase(), source, "original"],
  ]) {
    const target = path.join(
      base,
      role === "original" ? "source" : "derived",
      id + (role === "original" ? "-source" : "") + "." + format,
    );
    const digest = await preserve(filename, target);
    const { size } = await stat(target);
    files[format] = {
      filename: path.basename(target),
      originalFilename: path.basename(filename),
      path: path.relative(root, target).split(path.sep).join("/"),
      bytes: size,
      sha256: digest,
      role,
      status: role === "original" ? "preserved" : "generated",
    };
  }
  const entry = prior ?? {
    id,
    title:
      title ||
      path.parse(recovered.sourceVideo).name.replaceAll("_", " ") +
        (recovered.focalMm35Equivalent
          ? ` (${recovered.focalMm35Equivalent} mm)`
          : ""),
    description: `Video motion recovered with GVHMR · ${recovered.sourceVideo}`,
    source: "GVHMR",
    sourceIds: [completed.sourceRun ?? runId],
    performer: "Video subject",
    dance: "Video motion",
    date: "",
    tags: ["gvhmr", "video", "recovered"],
    sourceUrl: "https://github.com/ryanrudes/gvhmr",
    licenseUrl: "https://smpl-x.is.tue.mpg.de/modellicense.html",
    credit: "GVHMR · locally recovered video motion",
    importedAt: new Date().toISOString(),
    files,
    timing: { sourceFrames: motion.frames, sourceFps: motion.fps },
    verification,
    recovery: {
      runId,
      sourceRun: completed.sourceRun,
      sourceVideo: recovered.sourceVideo,
      sourceSha256: recovered.sourceSha256,
      gvhmrCommit: recovered.gvhmrCommit,
      camera: recovered.camera,
      focalMm35Equivalent: recovered.focalMm35Equivalent,
      note: "22-joint body recovery; fingers remain in Red's rest pose. Native rig conversion may adjust poses.",
    },
  };
  if (prior) {
    for (const [format, file] of Object.entries(prior.files))
      if (files[format]?.sha256 !== file.sha256)
        throw new Error("Existing catalog provenance differs; preserving it");
  } else {
    await writeFile(
      path.join(base, "provenance", id + ".json"),
      JSON.stringify({ entry, completed, recovered, fbx }, null, 2),
    );
    manifest.clips.push(entry);
    manifest.updatedAt = new Date().toISOString();
    await writeFile(manifestPath + ".tmp", JSON.stringify(manifest, null, 2));
    await rename(manifestPath + ".tmp", manifestPath);
  }
  return {
    id,
    frames: motion.frames,
    url: `http://127.0.0.1:5180/mocap.html?motion=${id}`,
  };
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  const { values } = parseArgs({
    options: {
      run: { type: "string" },
      title: { type: "string" },
      config: {
        type: "string",
        default: path.join(REPO, "local/mocap-config.json"),
      },
    },
  });
  if (!values.run)
    throw new Error(
      "Usage: node tools/import-gvhmr.mjs --run COMPLETED_RUN_FOLDER [--title NAME]",
    );
  console.log(
    JSON.stringify(
      await importGvhmr(await json(values.config), values.run, values.title),
      null,
      2,
    ),
  );
}
