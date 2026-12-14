import profiles from "./originalDemoProfiles.json" with { type: "json" };
import type { Layer, Settings, Shot } from "./model.ts";

export const defaultRenderLook = "original-dance";
export const renderLooks = ["original-dance", "original-kiss", "s013"] as const;
export type RenderLook = (typeof renderLooks)[number];
export function isRenderLook(value: unknown): value is RenderLook {
  return renderLooks.includes(value as RenderLook);
}
export function originalSettings(settings: Settings, role: number): Settings {
  const result: Settings = {
    ...structuredClone(settings),
    "Original Demo": true,
    "Feature Fit": 0,
    "Contour Guide": false,
    "Fill Coverage": false,
    "Oil Edge Firmness": 0,
  };
  if (role === 1 && !result["Fill Background"]) {
    result["Min Stroke Opacity"] = 0;
    result["Max Stroke Opacity"] = 0;
  }
  return result;
}
/** Authored Dance/Kiss settings, independent of the large private frame cache. */
export function originalProfile(
  layers: Pick<Layer, "name" | "id">[],
  look: Exclude<RenderLook, "s013">,
) {
  const profile = profiles[look === "original-kiss" ? "hug" : "dance"];
  return {
    layers: Object.fromEntries(
      layers.map((l) => {
        const source = profile.layers.find((p) => p.roles.includes(l.id))!;
        return [l.name, originalSettings(source.settings, l.id)];
      }),
    ),
    post: structuredClone(profile.post) as Shot["post"],
  };
}
