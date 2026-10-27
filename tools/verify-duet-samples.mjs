import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { verifyBvhSamples } from "./mocap-bvh.mjs";

const root = path.resolve(process.argv[2] ?? "");
if (!process.argv[2])
  throw new Error(
    "Usage: node tools/verify-duet-samples.mjs <private dd100 folder>",
  );
const catalog = JSON.parse(
  await readFile(path.join(root, "catalog.json"), "utf8"),
);
const names = catalog.preview.names;
const keep = names.map((_, i) => i).filter((i) => ![22, 23, 24].includes(i));
const report = [];
for (const sample of catalog.samples) {
  for (const file of [
    sample.preview,
    sample.bundle,
    sample.fbx,
    ...sample.actors.flatMap((actor) => [
      actor.bvh,
      ...Object.values(actor.files),
    ]),
  ].filter(Boolean)) {
    const bytes = await readFile(path.join(root, file.path));
    if (
      bytes.length !== file.bytes ||
      createHash("sha256").update(bytes).digest("hex") !== file.sha256
    )
      throw new Error(`File receipt mismatch: ${file.path}`);
  }
  const preview = await readFile(path.join(root, sample.preview.path));
  const values = new DataView(
    preview.buffer,
    preview.byteOffset,
    preview.byteLength,
  );
  for (let actor = 0; actor < 2; actor++) {
    const expected = Array.from({ length: sample.frames }, (_, frame) =>
      Object.fromEntries(
        keep.map((joint) => [
          names[joint],
          [0, 1, 2].map((axis) =>
            values.getFloat32(
              (((frame * 2 + actor) * 55 + joint) * 3 + axis) * 4,
              true,
            ),
          ),
        ]),
      ),
    );
    const result = verifyBvhSamples(
      await readFile(path.join(root, sample.actors[actor].bvh.path), "utf8"),
      expected,
      sample.fps,
    );
    report.push({ id: sample.id, actor: sample.actors[actor].id, ...result });
    console.log(sample.id, sample.actors[actor].id, result);
  }
}
await writeFile(
  path.join(root, "verification.json"),
  JSON.stringify(
    {
      method:
        "Independent Three.js BVH decoding against publisher joint positions, every frame and body/finger joint",
      samples: report,
    },
    null,
    2,
  ),
);
