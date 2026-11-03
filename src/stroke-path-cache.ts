import { decodeGeometry } from "./geometry-data.ts";
import type { Settings } from "./model";
export const appearanceOnly = new Set([
  "Bump Strength",
  "Canvas Strength",
  "Canvas Scale",
  "Hue Vairation",
  "Saturation Variation",
  "Value Variation",
]);
export function pathSettings(settings: Settings) {
  return Object.fromEntries(
    Object.entries(settings).filter(([key, value]) => !appearanceOnly.has(key) && !(key === 'Distance Stroke Scale' && value === 0)),
  );
}
export function decodeStrokePaths(buffer: ArrayBuffer) {
  const a = decodeGeometry(buffer),
    m = a.meta;
  if (
    !(m instanceof Float64Array) ||
    m.length !== 6 ||
    !Array.from(m).every(Number.isInteger)
  )
    throw new Error("Invalid stroke path metadata");
  const [size, count, detail, width, height, quality] = m;
  if (
    size < 1 ||
    size > 8192 ||
    count < 0 ||
    count > size * size ||
    detail < 2 ||
    detail > 64 ||
    width < 1 ||
    height < 1 ||
    ![0, 1].includes(quality)
  )
    throw new Error("Invalid stroke path dimensions");
  for (const name of ["state0", "state1", "state2", "state3"])
    if (
      !(a[name] instanceof Float32Array) ||
      a[name].length !== size * size * 4
    )
      throw new Error("Invalid stroke states");
  if (
    !(a.path instanceof Float32Array) ||
    a.path.length !== size * size * (detail + 1) * 4 ||
    !(a.indices instanceof Float32Array) ||
    a.indices.length > count ||
    a.indices.some((i) => !Number.isInteger(i) || i < 0 || i >= count)
  )
    throw new Error("Invalid stroke paths");
  return { arrays: a, size, count, detail, width, height, quality };
}
