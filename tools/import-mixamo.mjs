import { parseArgs } from "node:util";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { constants } from "node:fs";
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
const hash = (data) => createHash("sha256").update(data).digest("hex");
const optionalJson = async (file, fallback) => {
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") return fallback;
    throw error;
  }
};

export function validateMixamoSelection(item) {
  if (
    !/^\d{6,12}$/.test(item.motionId) ||
    !/^Mixamo_[A-Za-z0-9_-]+$/.test(item.id)
  )
    throw new Error(
      "Use the observed Mixamo motion ID and a safe prefixed library ID",
    );
  if (!item.title || !item.description || !item.curation?.reason || !item.file)
    throw new Error(
      "Every selection needs a title, description, downloaded file and review reason",
    );
  const url = new URL(item.sourceUrl);
  if (url.origin !== "https://www.mixamo.com")
    throw new Error("Use the official Mixamo source URL");
  if (item.settings?.fps !== 30 || item.settings?.keyframeReduction !== "none")
    throw new Error("Download at 30 fps with no keyframe reduction");
  return item;
}

export async function importMixamo(config, selections) {
  const root = path.resolve(config.library);
  const base = resolvePrivate(root, "imports/mixamo");
  for (const folder of ["originals", "derived", "provenance"])
    await mkdir(path.join(base, folder), { recursive: true });
  const manifestPath = path.join(base, "catalog.json");
  const manifest = await optionalJson(manifestPath, {
    schema: "motion-library-import-1",
    source: "Mixamo",
    clips: [],
  });
  if (manifest.schema !== "motion-library-import-1")
    throw new Error("Unrecognized existing import manifest");
  for (const raw of selections) {
    const item = validateMixamoSelection(raw);
    const source = await readFile(path.resolve(item.file));
    if (
      source.length < 1000 ||
      !source.subarray(0, 40).toString().includes("FBX")
    )
      throw new Error("Expected an original Mixamo FBX download");
    const digest = hash(source);
    const prior = manifest.clips.find((clip) => clip.id === item.id);
    if (prior) {
      if (prior.files.fbx.sha256 !== digest)
        throw new Error(
          `Refusing to replace ${item.id} with a different original`,
        );
      console.log(`Already imported: ${item.id}`);
      continue;
    }
    const original = path.join(base, "originals", item.id + ".fbx");
    try {
      if (hash(await readFile(original)) !== digest)
        throw new Error(`Existing original differs: ${original}`);
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
      await copyFile(
        path.resolve(item.file),
        original,
        constants.COPYFILE_EXCL,
      );
    }
    const bvh = path.join(base, "derived", item.id + ".bvh");
    const receipt = path.join(base, "provenance", item.id + ".json");
    let hasBvh = false;
    try {
      await stat(bvh);
      hasBvh = true;
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
    if (!hasBvh) {
      const request = receipt + ".conversion.json";
      await writeFile(
        request,
        JSON.stringify({ source: original, output: bvh }, null, 2),
      );
      await new Promise((resolve, reject) => {
        const child = spawn(
          config.blender,
          [
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            path.join(REPO, "tools/mixamo_fbx_to_bvh.py"),
            "--",
            request,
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
            await writeFile(receipt + ".conversion.log", log);
          } catch (error) {
            reject(error);
            return;
          }
          code === 0
            ? resolve()
            : reject(
                new Error(
                  `Mixamo conversion failed (${code}); see ${receipt}.conversion.log`,
                ),
              );
        });
      });
    }
    const derived = await readFile(bvh);
    const timing = JSON.parse(
      await readFile(bvh.replace(/\.bvh$/, ".json"), "utf8"),
    );
    const verification = verifyBvhSamples(
      derived.toString("utf8"),
      JSON.parse(
        await readFile(bvh.replace(/\.bvh$/, ".samples.json"), "utf8"),
      ),
    );
    if (
      !derived.subarray(0, 100).toString().includes("HIERARCHY") ||
      timing.sourceFrames < 2
    )
      throw new Error("Invalid animated BVH derivative");
    const importedAt = new Date().toISOString();
    const entry = {
      id: item.id,
      title: item.title,
      description: item.description,
      source: "Mixamo",
      sourceIds: [item.motionId],
      sourceUrl: item.sourceUrl,
      credit: "Adobe Mixamo · performer not identified by source",
      performer: "Adobe Mixamo",
      dance: "Ballet",
      date: "",
      importedAt,
      licenseUrl: "https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html",
      tags: ["ballet", "curated", "mixamo"],
      curation: item.curation,
      settings: item.settings,
      files: {
        fbx: {
          filename: path.basename(original),
          originalFilename: path.basename(item.file),
          path: path.relative(root, original).split(path.sep).join("/"),
          url: item.sourceUrl,
          bytes: source.length,
          sha256: digest,
          status: "downloaded",
        },
        bvh: {
          filename: path.basename(bvh),
          path: path.relative(root, bvh).split(path.sep).join("/"),
          role: "derived",
          derivedFromSha256: digest,
          bytes: derived.length,
          sha256: hash(derived),
          status: "generated",
        },
      },
      timing,
      verification,
    };
    await writeFile(receipt, JSON.stringify(entry, null, 2));
    manifest.clips.push(entry);
    manifest.updatedAt = importedAt;
    await writeFile(manifestPath + ".tmp", JSON.stringify(manifest, null, 2));
    await rename(manifestPath + ".tmp", manifestPath);
    console.log(
      `Imported ${entry.title}: ${timing.sourceFrames} frames, ${source.length} original bytes`,
    );
  }
  await writeFile(
    path.join(base, "ATTRIBUTION.txt"),
    "Selected ballet animations downloaded from Adobe Mixamo through the signed-in official download workflow. Original titles, motion IDs, settings, review reasons and file checksums are recorded in catalog.json and provenance/. BVH files are locally generated preview derivatives, not original Mixamo downloads. Original FBX files are preserved unchanged.\n\nOfficial usage information: https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html\nKeep these source assets private with the project; publish source code without them.\n",
  );
  return manifest;
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  const { values } = parseArgs({
    options: {
      manifest: { type: "string" },
      config: {
        type: "string",
        default: path.join(REPO, "local/mocap-config.json"),
      },
    },
  });
  if (!values.manifest)
    throw new Error(
      "Usage: node tools/import-mixamo.mjs --manifest PRIVATE_REVIEWED_DOWNLOADS.json",
    );
  await importMixamo(
    JSON.parse(await readFile(values.config, "utf8")),
    JSON.parse(await readFile(values.manifest, "utf8")),
  );
}
