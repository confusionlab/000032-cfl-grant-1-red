import path from "node:path";
import { readFile } from "node:fs/promises";
import { resolvePrivate } from "./mocap-catalog.mjs";

export async function readDuets(root) {
  let data;
  try {
    data = JSON.parse(
      await readFile(path.join(root, "imports/dd100/catalog.json"), "utf8"),
    );
  } catch (error) {
    if (error.code === "ENOENT") return { samples: [] };
    throw error;
  }
  if (data.schema !== "motion-library-duets-1" || !Array.isArray(data.samples))
    throw new Error("Invalid duet catalog");
  if (
    data.samples.length &&
    (data.preview?.joints !== 55 ||
      data.preview?.upAxis !== "Y" ||
      !Array.isArray(data.preview.parents) ||
      data.preview.parents.length !== 55 ||
      data.preview.parents.some(
        (parent, index) =>
          !Number.isInteger(parent) ||
          (index === 0 ? parent !== -1 : parent < 0 || parent >= index),
      ))
  )
    throw new Error("Invalid duet skeleton");
  const ids = new Set();
  for (const sample of data.samples) {
    if (
      !/^[A-Za-z0-9_-]+$/.test(sample.id) ||
      ids.has(sample.id) ||
      !Number.isSafeInteger(sample.frames) ||
      sample.frames < 2 ||
      sample.fps !== 30 ||
      sample.actors?.length !== 2 ||
      sample.actors[0].id !== "00" ||
      sample.actors[1].id !== "01"
    )
      throw new Error("Invalid paired capture");
    ids.add(sample.id);
    for (const kind of ["preview", "bundle", "fbx"]) {
      if (sample[kind]) duetFile(root, sample, kind);
    }
    if (
      !sample.preview ||
      sample.preview.bytes !== sample.frames * 2 * 55 * 3 * 4
    )
      throw new Error("Invalid paired preview layout");
  }
  return data;
}

export function duetFile(root, sample, kind) {
  if (!["preview", "bundle", "fbx"].includes(kind) || !sample[kind])
    return null;
  const file = sample[kind];
  if (typeof file.path !== "string") throw new Error("Missing duet file path");
  return resolvePrivate(path.join(root, "imports/dd100"), file.path);
}

export function publicDuets(data) {
  return {
    source: "DD100 / Duolando",
    sourceUrl: data.sourceUrl,
    licenseUrl: data.licenseUrl,
    credit: data.credit,
    parents: data.preview?.parents,
    samples: data.samples.map((sample) => ({
      id: sample.id,
      title: sample.title,
      style: sample.style,
      reviewReason: sample.reviewReason,
      frames: sample.frames,
      fps: sample.fps,
      actors: sample.actors.map(({ id, role }) => ({ id, role })),
      files: Object.fromEntries(
        ["preview", "bundle", "fbx"]
          .filter((kind) => sample[kind])
          .map((kind) => [kind, `/api/mocap/duets/${sample.id}/${kind}`]),
      ),
    })),
  };
}
