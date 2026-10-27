import { readFile, writeFile } from "node:fs/promises";
import { createReadStream } from "node:fs";
import { createHash } from "node:crypto";
import path from "node:path";

const root = path.resolve(process.argv[2]);
const catalog = JSON.parse(
  await readFile(path.join(root, "catalog.json"), "utf8"),
);
const files = [
  ...new Map(
    catalog.clips
      .flatMap((c) => Object.values(c.files))
      .map((f) => [f.filename, f]),
  ).values(),
];
let bytes = 0;
for (const file of files) {
  const hash = createHash("sha256");
  let size = 0;
  for await (const chunk of createReadStream(
    path.join(root, "originals", file.filename),
  )) {
    hash.update(chunk);
    size += chunk.length;
  }
  if (size !== file.bytes || hash.digest("hex") !== file.sha256)
    throw new Error(`Checksum failed: ${file.filename}`);
  bytes += size;
}
console.log(`Verified ${files.length} original checksums, ${bytes} bytes`);
const results = [];
for (const entry of catalog.clips) {
  const response = await fetch(
    "http://127.0.0.1:5180/api/mocap/motion/" + encodeURIComponent(entry.id),
  );
  const data = await response.json();
  if (!response.ok) throw new Error(`${entry.id}: ${data.error}`);
  for (const track of data.clip.tracks) {
    if (
      !track.values.every(Number.isFinite) ||
      !track.times.every(Number.isFinite)
    )
      throw new Error(`Nonfinite motion: ${entry.id}`);
    if (track.times.length !== data.info.frames)
      throw new Error(`Wrong sample count: ${entry.id}`);
  }
  const pos = data.clip.tracks.find((t) => t.name.endsWith(".position")).values;
  const moving = data.clip.tracks.some((t) =>
    t.values.some(
      (v, i) =>
        Math.abs(v - t.values[i % (t.type === "quaternion" ? 4 : 3)]) > 1e-4,
    ),
  );
  if (!moving) throw new Error(`Static preview: ${entry.id}`);
  results.push({
    id: entry.id,
    ...data.info,
    moving: true,
    minHipHeight: Math.min(...pos.filter((_, i) => i % 3 === 1)),
  });
  console.log(
    `${results.length}/${catalog.clips.length} ${entry.id}: ${data.info.frames} frames, ${data.info.mappedBones} mapped bones`,
  );
}
const report = {
  verifiedAt: new Date().toISOString(),
  originalFiles: files.length,
  bytes,
  entries: catalog.recordedEntries,
  uniqueClips: catalog.clips.length,
  results,
};
await writeFile(
  path.join(root, "validation/library-verification.json"),
  JSON.stringify(report, null, 2),
);
console.log(
  JSON.stringify({
    verified: true,
    files: files.length,
    clips: results.length,
    bytes,
  }),
);
