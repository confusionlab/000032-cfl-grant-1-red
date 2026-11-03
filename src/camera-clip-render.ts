/** Isolated PC render page. The artist's Studio and settings are never mutated. */
import { PaintEngine } from "./engine";
import { AnimationAssets } from "./sequences";
import { resolveSettings, type Shot, type Preset } from "./model";
import { mainCharacterFrame } from "./paint-roles";
const status = document.querySelector("#status")!;
const planURL = new URLSearchParams(location.search).get("plan");
if (!planURL) throw Error("A PC export plan is required.");
const plan = await (await fetch(planURL)).json();
const post = async (
  route: string,
  body: BodyInit,
  type = "application/json",
) => {
  const r = await fetch(plan.api + route, {
    method: "POST",
    headers: { "Content-Type": type },
    body,
  });
  if (!r.ok) throw Error(await r.text());
  return r;
};
try {
  const shot: Shot = await (await fetch("/shot/shot.json")).json(),
    preset: Preset = plan.preset;
  const engine = new PaintEngine(
    document.querySelector<HTMLCanvasElement>("#paint")!,
    shot,
  );
  engine.suspendPreview = true;
  await engine.load((text) => (status.textContent = text));
  await engine.loadOriginalCanvas();
  await post("/graphics", JSON.stringify({ graphics: engine.graphicsInfo() }));
  const assets = new AnimationAssets(
    async (name) => {
      const r = await fetch(plan.api + "/assets/" + name);
      if (!r.ok) throw Error("Missing source input: " + name);
      return r.arrayBuffer();
    },
    64 * 1024 * 1024,
  );
  for (;;) {
    const next = await (
      await fetch(plan.api + "/next", { cache: "no-store" })
    ).json();
    if (next.complete) break;
    if (!next.frame) {
      await new Promise((r) => setTimeout(r, 100));
      continue;
    }
    const frame = mainCharacterFrame(next.frame),
      input = await assets.frame(
        { ...plan.profile, resolution: frame.resolution },
        frame,
      );
    engine.setSequenceFrame(
      frame,
      input.data,
      input.lighting,
      plan.fps,
      frame.resolution,
      input.occluder,
      input.pigmentLighting,
      input.seedTriangles,
      input.topology,
      input.transmissionLighting,
    );
    engine.renderQuality = true;
    engine.resize(plan.width);
    engine.updatePost(
      preset.post ?? {
        embossStrength: 0,
        embossDirection: 0,
        aberration: 0,
        noise: 0,
        chromaNoise: 0,
      },
    );
    for (const layer of shot.layers) {
      engine.updateLayer(
        layer.name,
        resolveSettings(
          preset.global,
          shot.profiles[layer.profile],
          preset.scene,
          preset.layers[layer.name],
        ),
      );
      engine.setLayerVisible(
        layer.name,
        !preset.hiddenLayers?.includes(layer.name),
      );
    }
    status.textContent = `Painting ${next.index + 1}/${plan.total}`;
    const blob = await engine.exportRgba(plan.width, plan.samples, false);
    if (engine.canvas.height !== plan.height)
      throw Error("The camera aspect ratio changed during this range.");
    await post("/frame/" + next.index, blob, "application/octet-stream");
    assets.clear();
  }
  await post("/finish", "{}");
  status.textContent = "All camera-range frames painted.";
} catch (error) {
  status.textContent = String(error);
  await post("/error", JSON.stringify({ error: String(error) }));
}
