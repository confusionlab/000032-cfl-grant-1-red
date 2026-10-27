import path from "node:path";
import { readFile } from "node:fs/promises";
import { parseCatalog } from "./dancedb-download.mjs";

export function resolvePrivate(root, filename) {
  const result = path.resolve(root, filename);
  if (!result.startsWith(path.resolve(root) + path.sep))
    throw new Error("Path is outside the library");
  return result;
}

export const sourceFilePath = (root, file) =>
  resolvePrivate(root, file.path ?? path.join("originals", file.filename));

export function originalFiles(clips) {
  return [
    ...new Map(
      clips
        .flatMap((clip) => Object.values(clip.files))
        .filter((file) => file.role !== "derived")
        .map((file) => [file.path ?? file.filename, file]),
    ).values(),
  ];
}

export function mergeLibraryCatalog(stored, raw, imported, recovered) {
  const clips = parseCatalog(raw).map((clip) => {
    const old = stored.clips.find((entry) => entry.id === clip.id);
    for (const format of Object.keys(clip.files))
      if (old?.files[format])
        Object.assign(clip.files[format], old.files[format]);
    return {
      ...clip,
      source: "DanceDB",
      sourceUrl: "https://dancedb.cs.ucy.ac.cy/main/performances",
      licenseUrl: "https://dancedb.cs.ucy.ac.cy/main/performances",
      credit: `University of Cyprus · ${clip.performer}`,
    };
  });
  const ids = new Set(clips.map((clip) => clip.id));
  for (const [source, manifest] of [
    ["Mixamo", imported],
    ["GVHMR", recovered],
  ]) {
    if (!manifest) continue;
    if (
      manifest.schema !== "motion-library-import-1" ||
      !Array.isArray(manifest.clips)
    )
      throw new Error("Invalid imported motion catalog");
    for (const entry of manifest.clips) {
      if (
        !new RegExp(`^${source}_[A-Za-z0-9_-]+$`).test(entry.id) ||
        ids.has(entry.id)
      )
        throw new Error(`Duplicate or unsafe imported motion ID: ${entry.id}`);
      if (entry.source !== source || !entry.files?.bvh || !entry.files?.fbx)
        throw new Error(`Incomplete imported motion: ${entry.id}`);
      ids.add(entry.id);
      clips.push(entry);
    }
  }
  return { ...stored, clips };
}

export async function readLibraryCatalog(root) {
  const read = async (file) =>
    JSON.parse(await readFile(path.join(root, file), "utf8"));
  let imported;
  try {
    imported = await read("imports/mixamo/catalog.json");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  let recovered;
  try {
    recovered = await read("imports/gvhmr/catalog.json");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  const catalog = mergeLibraryCatalog(
    await read("catalog.json"),
    await read("provenance/contemporary-catalog.json"),
    imported,
    recovered,
  );
  const filenames = new Map();
  for (const clip of catalog.clips)
    for (const file of Object.values(clip.files)) {
      if (
        path.basename(file.filename) !== file.filename ||
        /[\\\x00-\x1f]/.test(file.filename)
      )
        throw new Error("Unsafe source filename");
      const resolved = sourceFilePath(root, file);
      if (
        filenames.has(file.filename) &&
        filenames.get(file.filename) !== resolved
      )
        throw new Error(`Ambiguous source filename: ${file.filename}`);
      filenames.set(file.filename, resolved);
    }
  return catalog;
}
