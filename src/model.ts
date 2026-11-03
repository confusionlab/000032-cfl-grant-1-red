export type Settings = Record<string, number | boolean | number[] | string>;
export interface Layer {
  name: string;
  id: number;
  profile: string;
  settings: Settings;
  overrides?: Settings;
  sourceObjects: string[];
  sourceMask?: string;
  sourceSurface?: string;
  strokeCount: number;
  baselineRecords: string;
  recordStride: number;
  ribbons: string;
  indices: string;
  vertexStride: number;
  vertexCount: number;
  indexCount: number;
}
export interface Shot {
  schema: string;
  name: string;
  frame: number;
  fps: number;
  frameRange: number[];
  resolution: number[];
  layers: Layer[];
  global: Settings;
  profiles: Record<string, Settings>;
  sceneOverrides?: Settings;
  camera: {
    matrixWorld: number[];
    projection: number[];
    near: number;
    far: number;
  };
  post: {
    embossStrength: number;
    embossDirection: number;
    aberration: number;
    noise: number;
    chromaNoise: number;
  };
  scene: string;
  brush: string;
  reference: string;
  sourceColor: string;
  sourceLabels: string;
  sourceNormal: string;
  sourcePalette: Record<string, number[]>;
  lights: unknown[];
}
export interface Control {
  identifier: string;
  label: string;
  type: string;
  value: number | boolean;
  min_value?: number;
  max_value?: number;
  description?: string;
}
export const studioControls: Control[] = [{
  identifier: 'studio_distance_stroke_scale',
  label: 'Distance Stroke Scale',
  type: 'NodeSocketFloat', value: 0, min_value: 0, max_value: 1,
  description: '0 keeps current sizes. Increase for thicker, longer nearby strokes and smaller distant strokes. At 1, doubling camera depth halves both sizes (bounded to 1/8–4×). Sizes are unchanged at 10 scene units; background canvas is unchanged.',
}];
export const groups: Record<string, string[]> = {
  "Density and quality": [
    "Viewport Density",
    "Render Density",
    "Density Threshold",
    "Fill Coverage",
    "Coverage Detail",
    "Seed",
    "Random Seed Per Frame",
    "Curve Detail Level",
  ],
  "Stroke shape": [
    "Min Stroke Length",
    "Max Stroke Length",
    "Length Threshold",
    "Min Stroke Width",
    "Max Stroke Width",
    "Width Threshold",
    "Min/Max Threshold",
    "Distance Stroke Scale",
    "Min Stroke Opacity",
    "Max Stroke Opacity",
    "Opacity Threshold",
    "Align Curve Direction",
    "Straighten",
    "Direction Factor",
    "Directional Flow",
    "Feature Fit",
    "Spill Balance",
  ],
  "Texture and color": [
    "Oil Edge Firmness",
    "Brush Contrast",
    "Hue Vairation",
    "Saturation Variation",
    "Value Variation",
    "Bump Strength",
    "Canvas Strength",
  ],
  "Shared contour flow": [
    "Contour Guide",
    "Contour Strength",
    "Contour Radius",
    "Surface Flow",
    "Contour Clearance",
    "Contour Avoidance",
    "Contour Resolution",
  ],
};
/** Controls consumed by the original-demo graph translation. The established
 * appearance retains its existing guide/repair controls and settings bank. */
export const originalGroups:Record<string,string[]>={
 "Density and quality":["Viewport Density","Render Density","Seed","Random Seed Per Frame","Curve Detail Level"],
 "Stroke shape":["Min Stroke Length","Max Stroke Length","Min Stroke Width","Max Stroke Width","Min/Max Threshold","Distance Stroke Scale","Min Stroke Opacity","Max Stroke Opacity","Align Curve Direction","Wrapping","Smooth Iterations","Straighten","Direction Factor","Directional Flow"],
 "Texture and color":["Oil Edge Firmness","Brush Contrast","Hue Vairation","Saturation Variation","Value Variation","Bump Strength","Canvas Strength","Canvas Scale"],
};
export const number = (s: Settings, key: string, fallback = 0) =>
  typeof s[key] === "number" ? (s[key] as number) : fallback;
export const flag = (s: Settings, key: string) => Boolean(s[key]);
export function resolveSettings(
  global: Settings,
  profile: Settings = {},
  scene: Settings = {},
  layer: Settings = {},
): Settings {
  return { 'Distance Stroke Scale': 0, ...global, ...profile, ...scene, ...layer };
}
export interface Preset {
  schema: "custom-paint-preset/1";
  global: Settings;
  scene: Settings;
  layers: Record<string, Settings>;
  post?: Shot["post"];
  hiddenLayers?:string[];
}
export function parsePreset(
  value: unknown,
  controls: Control[],
  layerNames: string[],
): Preset {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new TypeError("Preset must be an object");
  const p = value as Preset;
  if (p.schema !== "custom-paint-preset/1")
    throw new TypeError("Not a Custom Paint preset");
  if(p.hiddenLayers!==undefined&&(!Array.isArray(p.hiddenLayers)||p.hiddenLayers.length>layerNames.length||p.hiddenLayers.some(n=>!layerNames.includes(n))))throw new TypeError('Invalid hidden paint layers');
  const settings = (s: unknown) => {
    if (!s || typeof s !== "object" || Array.isArray(s))
      throw new TypeError("Preset settings must be objects");
    for (const [key, v] of Object.entries(s)) {
      const c = controls.find((c) => c.label === key);
      if (
        c &&
        ["NodeSocketBool", "NodeSocketFloat", "NodeSocketInt"].includes(c.type)
      )
        // Native camera-unit exports can legitimately exceed the normalized
        // Studio slider sizes (e.g. 4.2). Preserve those authored/native values
        // in durable banks; workload controls retain their strict bounds.
        if((s as Settings)['Original Demo']===true&&['Min Stroke Length','Max Stroke Length','Min Stroke Width','Max Stroke Width'].includes(key)){
          if(typeof v!=='number'||!Number.isFinite(v)||v<0||v>100)throw new RangeError('Invalid native stroke size');
        }else validateSetting(v, c);
    }
  };
  settings(p.global);
  settings(p.scene);
  settings(p.layers);
  for (const name of layerNames) settings(p.layers[name] ?? {});
  if (p.post)
    for (const [key, max] of Object.entries({
      embossStrength: 1,
      embossDirection: 360,
      aberration: 0.02,
      noise: 0.1,
      chromaNoise: 0.05,
    })) {
      const v = p.post[key as keyof Shot["post"]];
      if (typeof v !== "number" || !Number.isFinite(v) || v < 0 || v > max)
        throw new RangeError("Invalid post value: " + key);
    }
  return structuredClone({
    ...p,
    layers: Object.fromEntries(
      layerNames.map((name) => [name, p.layers[name] ?? {}]),
    ),
  });
}
export function validateSetting(value: unknown, c: Control): number | boolean {
  if (c.type === "NodeSocketBool") {
    if (typeof value !== "boolean")
      throw new TypeError(`${c.label} must be boolean`);
    return value;
  }
  if (typeof value !== "number" || !Number.isFinite(value))
    throw new TypeError(`${c.label} must be a finite number`);
  if (
    (c.min_value !== undefined && value < c.min_value) ||
    (c.max_value !== undefined && value > c.max_value)
  )
    throw new RangeError(`${c.label} is outside its allowed range`);
  if (c.type === "NodeSocketInt" && !Number.isInteger(value))
    throw new TypeError(`${c.label} must be an integer`);
  return value;
}
