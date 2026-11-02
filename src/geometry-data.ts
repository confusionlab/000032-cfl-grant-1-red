import * as T from "three";
import {
  SourceVisibility,
  sourceCornerSelection,
  meshContourSamples,
  type SourceTopology,
  type ContourSample,
} from "./nativeContours.ts";
import { sourceMeshSeeds, type ScreenSeed } from "./blenderRandom.ts";
import type { SequenceFrame } from "./sequences";

export const geometryVersion = "native-geometry/1";
export interface GeometryInput {
  data: Float32Array;
  triangles: Uint32Array;
  topology: SourceTopology[];
  frame: SequenceFrame;
  resolution: number[];
}
export interface SeedRequest {
  group: number;
  density: number;
  threshold: number;
  seed: number;
}
export interface PreparedGeometry {
  selection: Uint8Array;
  contours: Map<number, ContourSample[]>;
  seeds: Map<string, ScreenSeed[]>;
}
export const seedKey = (r: SeedRequest) =>
  [r.group, r.density, r.threshold, r.seed].join("/");
type Arrays = Record<string, Uint8Array | Float64Array | Float32Array>;
const maxBytes = 96 * 1024 * 1024;

/** Float64 preserves JS contour/seed coordinates and unsigned IDs exactly. */
export function encodeGeometry(arrays: Arrays): ArrayBuffer {
  const entries = Object.entries(arrays),
    header = new TextEncoder().encode(
      JSON.stringify(
        entries.map(([name, a]) => [
          name,
          a instanceof Uint8Array
            ? "u8"
            : a instanceof Float32Array
              ? "f32"
              : "f64",
          a.length,
        ]),
      ),
    );
  const start = Math.ceil((8 + header.length) / 8) * 8;
  let size = start;
  for (const [, a] of entries) size = Math.ceil((size + a.byteLength) / 8) * 8;
  if (size > maxBytes) throw new Error("Geometry cache entry exceeds 96 MiB");
  const buffer = new ArrayBuffer(size),
    view = new DataView(buffer);
  view.setUint32(0, 0x43504731, true);
  view.setUint32(4, header.length, true);
  new Uint8Array(buffer, 8, header.length).set(header);
  let offset = start;
  for (const [, a] of entries) {
    new Uint8Array(buffer, offset, a.byteLength).set(
      new Uint8Array(a.buffer, a.byteOffset, a.byteLength),
    );
    offset = Math.ceil((offset + a.byteLength) / 8) * 8;
  }
  return buffer;
}
export function decodeGeometry(buffer: ArrayBuffer): Arrays {
  if (buffer.byteLength < 8 || buffer.byteLength > maxBytes)
    throw new Error("Invalid geometry cache size");
  const view = new DataView(buffer),
    length = view.getUint32(4, true);
  if (
    view.getUint32(0, true) !== 0x43504731 ||
    length > 16384 ||
    length + 8 > buffer.byteLength
  )
    throw new Error("Invalid geometry cache header");
  const entries: unknown = JSON.parse(
    new TextDecoder().decode(new Uint8Array(buffer, 8, length)),
  );
  if (!Array.isArray(entries) || entries.length > 8)
    throw new Error("Invalid geometry arrays");
  let offset = Math.ceil((8 + length) / 8) * 8;
  const result: Arrays = {};
  for (const item of entries) {
    if (!Array.isArray(item) || item.length !== 3)
      throw new Error("Invalid geometry array");
    const [name, type, count] = item;
    if (
      typeof name !== "string" ||
      !/^selection$|^contour[12]$|^seeds$|^state[0-3]$|^path$|^indices$|^meta$/.test(
        name,
      ) ||
      Object.hasOwn(result, name) ||
      !["u8", "f32", "f64"].includes(type) ||
      !Number.isInteger(count) ||
      count < 0
    )
      throw new Error("Invalid geometry array");
    const size = count * (type === "u8" ? 1 : type === "f32" ? 4 : 8);
    if (offset + size > buffer.byteLength)
      throw new Error("Truncated geometry cache");
    const a =
      type === "u8"
        ? new Uint8Array(buffer, offset, count)
        : type === "f32"
          ? new Float32Array(buffer, offset, count)
          : new Float64Array(buffer, offset, count);
    if (a instanceof Float64Array && a.some((v) => !Number.isFinite(v)))
      throw new Error("Non-finite geometry cache");
    result[name] = a;
    offset = Math.ceil((offset + size) / 8) * 8;
  }
  if (offset !== buffer.byteLength)
    throw new Error("Unexpected geometry cache bytes");
  return result;
}
export function geometryCamera(frame: SequenceFrame) {
  const camera = new T.PerspectiveCamera();
  new T.Matrix4()
    .fromArray(frame.camera.matrixWorld)
    .decompose(camera.position, camera.quaternion, camera.scale);
  camera.updateMatrixWorld();
  camera.projectionMatrix.fromArray(frame.camera.projection);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  return camera;
}
export function calculateGeometry(
  input: GeometryInput,
  request?: SeedRequest,
  selection?: Uint8Array,
): ArrayBuffer {
  const { data, triangles, topology, frame, resolution } = input,
    camera = geometryCamera(frame);
  if (request) {
    if (!selection || selection.length !== data.length / 6)
      throw new Error("Invalid cached corner selection");
    const cloud = sourceMeshSeeds(
      data,
      triangles,
      frame.parts,
      request.group,
      request.density * 2 ** request.density * 2 * request.threshold,
      request.seed,
      camera.matrixWorld.elements,
      camera.matrixWorldInverse.elements,
      camera.projectionMatrix.elements,
      1000000,
      selection,
    );
    const packed = new Float64Array(cloud.length * 5);
    for (let i = 0; i < cloud.length; i++) {
      const p = cloud[i];
      packed.set([p.x, p.y, p.id, p.depth ?? 0, p.role ?? 0], i * 5);
    }
    return encodeGeometry({ seeds: packed });
  }
  const visibility = new SourceVisibility(data, frame.parts, camera, topology);
  try {
    const arrays: Arrays = {
      selection: sourceCornerSelection(data, frame.parts, camera, visibility),
    };
    for (const mesh of topology) {
      const samples = meshContourSamples(
          mesh,
          data,
          camera,
          resolution[0] / resolution[1],
          resolution[1],
          1,
          visibility,
        ),
        packed = new Float64Array(samples.length * 4);
      for (let i = 0; i < samples.length; i++) {
        const p = samples[i];
        packed.set([p.x, p.y, p.tx, p.ty], i * 4);
      }
      arrays["contour" + mesh.layer] = packed;
    }
    return encodeGeometry(arrays);
  } finally {
    visibility.dispose();
  }
}
export function unpackBase(
  buffer: ArrayBuffer,
  vertices: number,
): PreparedGeometry {
  const arrays = decodeGeometry(buffer),
    selection = arrays.selection;
  if (
    !(selection instanceof Uint8Array) ||
    selection.length !== vertices ||
    selection.some((v) => v > 1)
  )
    throw new Error("Invalid cached corner selection");
  const contours = new Map<number, ContourSample[]>();
  for (const layer of [1, 2]) {
    const a = arrays["contour" + layer];
    if (a) {
      if (!(a instanceof Float64Array) || a.length % 4)
        throw new Error("Invalid cached contours");
      const list: ContourSample[] = [];
      for (let i = 0; i < a.length; i += 4)
        list.push({ x: a[i], y: a[i + 1], tx: a[i + 2], ty: a[i + 3] });
      contours.set(layer, list);
    }
  }
  return { selection, contours, seeds: new Map() };
}
export function unpackSeeds(buffer: ArrayBuffer): ScreenSeed[] {
  const a = decodeGeometry(buffer).seeds;
  if (!(a instanceof Float64Array) || a.length % 5 || a.length > 5000000)
    throw new Error("Invalid cached seed cloud");
  const result: ScreenSeed[] = [];
  for (let i = 0; i < a.length; i += 5) {
    if (
      !Number.isInteger(a[i + 2]) ||
      a[i + 2] < 0 ||
      a[i + 2] > 0xffffffff ||
      ![1, 2, 3, 4].includes(a[i + 4])
    )
      throw new Error("Invalid cached seed identity");
    result.push({
      x: a[i],
      y: a[i + 1],
      id: a[i + 2],
      depth: a[i + 3],
      role: a[i + 4],
    });
  }
  return result;
}
