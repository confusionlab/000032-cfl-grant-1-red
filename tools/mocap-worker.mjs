import { parentPort, workerData } from "node:worker_threads";
import { readFile, writeFile, rename, mkdir } from "node:fs/promises";
import path from "node:path";
import { AnimationClip } from "three";
import { parseGlb, retargetBvh } from "../src/mocap/retarget.ts";

try {
  const { root, filename, id } = workerData;
  const model = await readFile(path.join(root, "model/red.glb"));
  const text = await readFile(path.join(root, "originals", filename), "utf8");
  const { clip, info } = retargetBvh(text, parseGlb(model).document, id);
  const output = path.join(root, "preview-v1");
  await mkdir(output, { recursive: true });
  const data = {
    schema: "red-motion-1",
    info,
    clip: AnimationClip.toJSON(clip),
  };
  const dest = path.join(output, id + ".json");
  await writeFile(dest + ".tmp", JSON.stringify(data));
  await rename(dest + ".tmp", dest);
  parentPort.postMessage({ ok: true, info });
} catch (error) {
  parentPort.postMessage({ ok: false, error: error.stack ?? String(error) });
}
