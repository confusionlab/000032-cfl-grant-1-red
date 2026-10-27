import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile, rename, stat } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const exec = promisify(execFile);
export const SOURCE = "https://dancedb.cs.ucy.ac.cy";
export const PAGE = `${SOURCE}/main/performances`;
export function plain(html) {
  return html
    .replace(/<(?:[^"'>]|"[^"]*"|'[^']*')*>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}
export function catalogURL() {
  const url = new URL(
    "/admin/performances_editable_table/contemporary/user",
    SOURCE,
  );
  const params = {
    draw: "1",
    start: "0",
    length: "1000",
    "search[value]": "",
    "search[regex]": "false",
  };
  const names = [
    "performance_id",
    "origin",
    "dance_name",
    "performer_name",
    "performance_timestamp",
    "location_abbrev",
    "system_abbrev",
    "tags",
    "downloads",
    "edit_tool",
    "delete_tool",
    "amass",
    "",
  ];
  names.forEach((name, i) =>
    Object.assign(params, {
      [`columns[${i}][data]`]: String(i),
      [`columns[${i}][name]`]: name,
      [`columns[${i}][searchable]`]: "true",
      [`columns[${i}][orderable]`]: "false",
      [`columns[${i}][search][value]`]: "",
      [`columns[${i}][search][regex]`]: "false",
    }),
  );
  url.search = new URLSearchParams(params).toString();
  return url.href;
}
export function parseCatalog(data) {
  const unique = new Map();
  for (const row of data.data) {
    const files = {};
    for (const match of row[8].matchAll(
      /href=["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/g,
    )) {
      const url = new URL(match[1].replaceAll("&amp;", "&"), SOURCE);
      if (
        url.origin !== SOURCE ||
        !url.pathname.startsWith("/index.php/file/download/")
      )
        continue;
      const filename = decodeURIComponent(url.pathname.split("/").at(-1));
      const format = path.extname(filename).slice(1).toLowerCase();
      if (!["bvh", "fbx", "c3d", "mp4", "m4v", "avi"].includes(format))
        continue;
      if (
        path.basename(filename) !== filename ||
        /[\\\x00-\x1f]/.test(filename)
      )
        throw new Error("Unsafe source filename");
      files[format] = { filename, url: url.href };
    }
    const key = files.bvh?.filename ?? files.fbx?.filename;
    if (!key)
      throw new Error(`Performance ${row[0]} has no skeletal motion download`);
    if (unique.has(key)) {
      unique.get(key).sourceIds.push(String(row[0]));
      continue;
    }
    const id = path.basename(key, path.extname(key));
    unique.set(key, {
      id,
      sourceIds: [String(row[0])],
      dance: plain(row[2]),
      performer: plain(row[3]),
      date: plain(row[4]),
      location: plain(row[5]),
      system: plain(row[6]),
      tags: plain(row[7]).split(" ").filter(Boolean),
      files,
    });
  }
  return [...unique.values()];
}
export async function curl(url, output, timeout = 300) {
  await exec(
    process.platform === "win32" ? "curl.exe" : "curl",
    [
      "--fail",
      "--silent",
      "--show-error",
      "--location",
      "--retry",
      "3",
      "--retry-delay",
      "2",
      "--connect-timeout",
      "20",
      "--max-time",
      String(timeout),
      "--output",
      output,
      url,
    ],
    { windowsHide: true, maxBuffer: 1024 * 1024 },
  );
}
export async function download(root) {
  root = path.resolve(root);
  await mkdir(path.join(root, "originals"), { recursive: true });
  await mkdir(path.join(root, "provenance"), { recursive: true });
  const rawPath = path.join(root, "provenance", "contemporary-catalog.json");
  await curl(catalogURL(), rawPath, 60);
  const raw = JSON.parse(await readFile(rawPath, "utf8"));
  if (!raw.data?.length || raw.data.length !== Number(raw.recordsTotal))
    throw new Error(
      `Incomplete catalog: ${raw.data?.length}/${raw.recordsTotal}`,
    );
  const clips = parseCatalog(raw);
  const licensePath = path.join(
    root,
    "provenance",
    "performances-and-license.html",
  );
  await curl(PAGE, licensePath, 60);
  const licenseHtml = await readFile(licensePath, "utf8");
  await writeFile(
    path.join(root, "LICENSE-DanceDB.txt"),
    plain(
      licenseHtml.slice(
        licenseHtml.indexOf("<h4>License"),
        licenseHtml.indexOf("<h4>AMASS"),
      ),
    ) +
      "\nSource: " +
      PAGE +
      "\n",
  );
  await writeFile(
    path.join(root, "ATTRIBUTION.txt"),
    "The motion capture data used in this work were obtained from the Dance Motion Capture Database of the University of Cyprus, accessible at http://dancedb.cs.ucy.ac.cy.\n\nAristidou, Shamir, Chrysanthou (2019). Digital Dance Ethnography: Organizing Large Dance Collections. https://doi.org/10.1145/3344383\nStavrakis et al. (2012). Digitization of Cypriot Folk Dances. https://doi.org/10.1007/978-3-642-34234-9_41\n\nOriginal performer names, tags, recording dates, source URLs and file checksums are retained in catalog.json. Noncommercial collection; do not redistribute source files. AMASS is separately licensed and not downloaded by this tool.\n",
  );
  const catalog = {
    schema: "dance-library-1",
    source: PAGE,
    recordedEntries: raw.data.length,
    retrievedAt: new Date().toISOString(),
    clips,
  };
  let saves = Promise.resolve();
  const save = () => {
    const json = JSON.stringify(catalog, null, 2);
    saves = saves.then(async () => {
      const dest = path.join(root, "catalog.json");
      await writeFile(dest + ".tmp", json);
      await rename(dest + ".tmp", dest);
    });
    return saves;
  };
  await save();
  const files = [
    ...new Map(
      clips.flatMap((c) => Object.values(c.files)).map((f) => [f.filename, f]),
    ).values(),
  ];
  // A small concurrency limit respects the university archive. Originals never change.
  let cursor = 0,
    done = 0;
  const errors = [];
  async function worker() {
    while (cursor < files.length) {
      const file = files[cursor++];
      const output = path.join(root, "originals", file.filename);
      try {
        let existing;
        try {
          existing = await stat(output);
        } catch {}
        if (!existing?.size) {
          await curl(file.url, output + ".part");
          await rename(output + ".part", output);
        }
        const content = await readFile(output);
        if (
          content.length < 64 ||
          /^\s*(?:<!doctype html|<html)/i.test(
            content.subarray(0, 512).toString(),
          )
        )
          throw new Error("Archive returned an error document");
        if (
          file.filename.toLowerCase().endsWith(".bvh") &&
          !content.subarray(0, 300).toString().includes("HIERARCHY")
        )
          throw new Error("Invalid BVH header");
        Object.assign(file, {
          bytes: content.length,
          sha256: createHash("sha256").update(content).digest("hex"),
          status: "downloaded",
        });
        // Share receipts between entries referring to the same original file.
        for (const clip of clips)
          for (const f of Object.values(clip.files))
            if (f.filename === file.filename) Object.assign(f, file);
        console.log(
          `${++done}/${files.length} ${file.filename} (${content.length} bytes)`,
        );
      } catch (error) {
        file.status = "failed";
        file.error = String(error);
        errors.push(file.filename);
        console.error(file.filename, String(error));
      }
      await save();
    }
  }
  // Serialize catalog writes even while requests overlap.
  await Promise.all([worker(), worker(), worker()]);
  await save();
  console.log(
    JSON.stringify({
      root,
      entries: raw.data.length,
      uniqueClips: clips.length,
      files: files.length,
      downloaded: done,
      failed: errors,
    }),
  );
  if (errors.length) process.exitCode = 1;
}
if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  if (!process.argv[2])
    throw new Error(
      "Usage: node tools/dancedb-download.mjs PRIVATE_LIBRARY_FOLDER",
    );
  await download(process.argv[2]);
}
