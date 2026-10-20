// Schema 2: independent bits. Schema 1 used cumulative method IDs 0..3.
// Never reinterpret an old ID as a combination; migrate it explicitly.
export type Method = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;
export const methodOrder: Method[] = [0, 1, 2, 4, 3, 5, 6, 7];
export function features(method: Method) {
  checkedOil("method", method);
  return {
    mixing: !!(method & 1),
    pickup: !!(method & 2),
    flow: !!(method & 4),
  };
}
export function withFeature(
  method: Method,
  bit: 1 | 2 | 4,
  enabled: boolean,
): Method {
  features(method);
  return (enabled ? method | bit : method & ~bit) as Method;
}
export function migrateLegacyMethod(method: number): Method {
  if (!Number.isInteger(method) || method < 0 || method > 3)
    throw new Error("Invalid legacy method");
  // Old B and C combined pickup/flow with a different local mixing rule.
  // These are feature equivalents, not claims of pixel-identical migration.
  return [0, 1, 3, 7][method] as Method;
}
export interface PaintStroke {
  id: number;
  path: number[][];
  width: number;
  color: number[];
  pass?: number;
  role?: string;
  dryBefore?: boolean;
  load?: number;
}
export interface Recipe {
  name: string;
  aspect: number;
  strokes: PaintStroke[];
  source?: string;
}
export interface OilSettings {
  method: Method;
  pressure: number;
  load: number;
  pickup: number;
  mixing: number;
  viscosity: number;
  wetness: number;
  relief: number;
  roughness: number;
  light: number;
  grain: number;
}
export const defaultOil: OilSettings = {
  method: 7,
  pressure: 0.68,
  load: 0.72,
  pickup: 0.48,
  mixing: 0.34,
  viscosity: 0.38,
  wetness: 1,
  relief: 1.55,
  roughness: 0.27,
  light: 128,
  grain: 0.35,
};
// All presets leave the feature mask unchanged.
export const impastoOil: Partial<OilSettings> = {
  load: 1.1,
  pressure: 0.78,
  viscosity: 0.62,
  relief: 2.1,
  roughness: 0.28,
  mixing: 0.3,
};
export const methodNames = [
  "None · common paint surface",
  "A · Interface mixing only",
  "B · Brush pickup only",
  "A+B · Mixing and pickup",
  "C · Paint movement only",
  "A+C · Mixing and movement",
  "B+C · Pickup and movement",
  "A+B+C · All mechanisms",
];
export function checkedOil(key: keyof OilSettings, value: number) {
  const bounds: Record<keyof OilSettings, number[]> = {
    method: [0, 7],
    pressure: [0, 1],
    load: [0.02, 1.2],
    pickup: [0, 1],
    mixing: [0, 1],
    viscosity: [0, 1],
    wetness: [0, 1],
    relief: [0, 3],
    roughness: [0.12, 0.8],
    light: [0, 360],
    grain: [0, 1],
  };
  if (
    !Number.isFinite(value) ||
    value < bounds[key][0] ||
    value > bounds[key][1] ||
    (key === "method" && !Number.isInteger(value))
  )
    throw new Error(`Invalid ${key}`);
  return value;
}
