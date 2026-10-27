import { parseArgs } from "node:util";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { mkdir, stat, writeFile, copyFile } from "node:fs/promises";
const { values } = parseArgs({
  options: {
    library: { type: "string" },
    blender: { type: "string" },
    cascadeur: { type: "string" },
  },
});
if (!values.library || !values.blender || !values.cascadeur)
  throw new Error(
    "Usage: node tools/setup-mocap.mjs --library PRIVATE_FOLDER --blender BLENDER_EXE --cascadeur CASCADEUR_EXE",
  );
for (const file of [
  values.blender,
  values.cascadeur,
  path.join(values.library, "catalog.json"),
  path.join(values.library, "model/red.glb"),
])
  await stat(file);
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
await mkdir(path.join(root, "local"), { recursive: true });
const output = path.join(root, "local/mocap-config.json");
try {
  await stat(output);
  await copyFile(output, output + "." + Date.now() + ".backup");
} catch {}
await writeFile(
  output,
  JSON.stringify(
    Object.fromEntries(
      Object.entries(values).map(([k, v]) => [k, path.resolve(v)]),
    ),
    null,
    2,
  ),
);
console.log(
  "Configured private Motion Library. Run pnpm mocap:open or Start-MotionLibrary.cmd.",
);
