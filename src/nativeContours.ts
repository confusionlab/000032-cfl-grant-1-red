import * as T from "three";
import { MeshBVH } from "three-mesh-bvh";

export interface SourceTopology {
  layer: number;
  vertices: Float32Array;
  edges: Uint32Array;
  crease: Float32Array;
  seams: Uint32Array;
  back: Uint32Array;
  offsets: Uint32Array;
  loops: Uint32Array;
}
/** The file contains ordinary mesh topology, not an exported paint/guide result. */
export function parseSourceTopology(buffer: ArrayBuffer): SourceTopology[] {
  let cursor = 0;
  const uint = (count: number) => {
      if (count < 0 || cursor + count * 4 > buffer.byteLength)
        throw new Error("Truncated source topology.");
      const a = new Uint32Array(buffer, cursor, count);
      cursor += count * 4;
      return a;
    },
    float = (count: number) => {
      const a = uint(count);
      return new Float32Array(a.buffer, a.byteOffset, a.length);
    };
  if (uint(1)[0] !== 0x43504d31) throw new Error("Invalid source topology.");
  const count = uint(1)[0];
  if (count > 2) throw new Error("Invalid topology layer count.");
  const result: SourceTopology[] = [];
  for (let i = 0; i < count; i++) {
    const [layer, v, e, f, l] = uint(5);
    if (![1, 2].includes(layer) || v > 2e6 || e > 6e6 || f > 4e6 || l > 12e6)
      throw new Error("Source topology exceeds mesh limits.");
    const vertices = float(v * 6),
      edges = uint(e * 2),
      crease = float(e),
      seams = uint(e),
      back = uint(v),
      offsets = uint(f + 1),
      loops = uint(l);
    if (
      edges.some((x) => x >= v) ||
      loops.some((x) => x >= v) ||
      offsets[0] !== 0 ||
      offsets[f] !== l ||
      offsets.some((x, j) => j > 0 && x < offsets[j - 1]) ||
      vertices.some((x) => !Number.isFinite(x))
    )
      throw new Error("Invalid source mesh topology.");
    result.push({
      layer,
      vertices,
      edges,
      crease,
      seams,
      back,
      offsets,
      loops,
    });
  }
  if (cursor !== buffer.byteLength)
    throw new Error("Unexpected topology data.");
  return result;
}
export type ContourSample = {
  x: number; y: number; tx: number; ty: number;
  /** The following vertex of this same visible curve. Never bridge occlusions. */
  next?: { x: number; y: number; tx: number; ty: number };
};
type SourcePart = {
  role: number;
  sourceLayer?: number;
  offset: number;
  vertices: number;
};
/** Shared acceleration for the native layer-specific ray targets. Geometry
 * normals are point normals here; corner shading normals would split the mesh. */
export class SourceVisibility {
  private targets = new Map<
    number,
    { geometry: T.BufferGeometry; bvh: MeshBVH }
  >();
  private ray: T.Ray;
  constructor(
    source: Float32Array,
    parts: SourcePart[],
    camera: T.PerspectiveCamera,
    topology: SourceTopology[] = [],
  ) {
    this.ray = new T.Ray(camera.position.clone(), new T.Vector3());
    const normals = new Map<string, number[]>();
    for (const mesh of topology)
      for (let i = 0; i < mesh.vertices.length; i += 6) {
        const p = mesh.vertices;
        normals.set(p[i] + "/" + p[i + 1] + "/" + p[i + 2], [
          p[i + 3],
          p[i + 4],
          p[i + 5],
        ]);
      }
    for (const layer of [1, 2]) {
      const ranges = parts.filter(
          (p) => layer === 1 || (p.sourceLayer ?? (p.role === 2 ? 2 : 1)) === 2,
        ),
        positions = new Float32Array(
          ranges.reduce((sum, p) => sum + p.vertices * 3, 0),
        );
      let j = 0;
      for (const part of ranges)
        for (
          let vertex = part.offset;
          vertex < part.offset + part.vertices;
          vertex++
        ) {
          const i = vertex * 6,
            n = normals.get(
              source[i] + "/" + source[i + 1] + "/" + source[i + 2],
            );
          for (let k = 0; k < 3; k++)
            positions[j++] =
              source[i + k] - (n?.[k] ?? source[i + k + 3]) * 0.0001;
        }
      if (!positions.length) continue;
      const geometry = new T.BufferGeometry();
      geometry.setAttribute("position", new T.BufferAttribute(positions, 3));
      this.targets.set(layer, {
        geometry,
        bvh: new MeshBVH(geometry, { targetLeafSize: 8 }),
      });
    }
  }
  visible(point: T.Vector3, layer: number) {
    const target = this.targets.get(layer) ?? this.targets.get(1);
    if (!target) return true;
    this.ray.direction.copy(point).sub(this.ray.origin);
    const distance = this.ray.direction.length();
    this.ray.direction.divideScalar(distance);
    const hit = target.bvh.raycastFirst(this.ray, T.DoubleSide, 0, distance);
    return !hit || hit.distance >= distance - 1e-6;
  }
  dispose() {
    for (const target of this.targets.values()) target.geometry.dispose();
    this.targets.clear();
  }
}
/** Native point-distribution selection is evaluated at mesh corners before
 * density interpolation. Testing the resulting random point changes its ID set. */
export function sourceCornerSelection(
  source: Float32Array,
  parts: SourcePart[],
  camera: T.PerspectiveCamera,
  visibility?: SourceVisibility,
  cornerIds?: Uint32Array,
): Uint8Array {
  const own = !visibility;
  visibility ??= new SourceVisibility(source, parts, camera);
  const selection = new Uint8Array(source.length / 6),
    point = new T.Vector3(),
    projected = new T.Vector3(),
    cache = new Map<string, number>(),
    selected = new Map<number, number>();
  for (const part of parts)
    for (
      let vertex = part.offset;
      vertex < part.offset + part.vertices;
      vertex++
    ) {
      const corner = cornerIds?.[vertex];
      if (corner !== undefined && selected.has(corner)) { selection[vertex] = selected.get(corner)!; continue; }
      const i = vertex * 6;
      // Live sources provide a unique ID for each welded point with the same
      // normal. Cache rejected points as well as visible points.
      if(corner !== undefined) selected.set(corner, 0);
      const layer = part.sourceLayer ?? (part.role === 2 ? 2 : 1),
        padding = layer === 1 ? 0.2 : 0;
      point.set(source[i], source[i + 1], source[i + 2]);
      projected.copy(point).project(camera);
      if (
        projected.x < -1 - padding ||
        projected.x > 1 + padding ||
        projected.y < -1 - padding ||
        projected.y > 1 + padding ||
        projected.z < -1 ||
        projected.z > 1
      )
        continue;
      if (
        (camera.position.x - point.x) * source[i + 3] +
          (camera.position.y - point.y) * source[i + 4] +
          (camera.position.z - point.z) * source[i + 5] <=
        0
      )
        continue;
      const key = layer + "/" + point.x + "/" + point.y + "/" + point.z;
      let visible = cache.get(key);
      if (visible === undefined) {
        visible = visibility.visible(point, layer) ? 1 : 0;
        cache.set(key, visible);
      }
      selection[vertex] = visible;
      if(corner !== undefined)selected.set(corner, visible);
    }
  if (own) visibility.dispose();
  return selection;
}
/** Extract original mesh silhouettes, split at occlusion, then align each
 * complete curve rather than independently flipping individual edge tangents. */
export function meshContourSamples(
  topology: SourceTopology,
  source: Float32Array,
  camera: T.PerspectiveCamera,
  aspect: number,
  height: number,
  smooth = 1,
  visibility?: SourceVisibility,
): ContourSample[] {
  const { vertices, edges, crease, seams, back, offsets, loops } = topology,
    n = vertices.length / 6;
  const world = new T.Vector3(),
    cam = camera.position;
  const edgeMap = new Map<string, number>();
  for (let i = 0; i < edges.length; i += 2) {
    const a = edges[i],
      b = edges[i + 1];
    edgeMap.set(a < b ? a + ":" + b : b + ":" + a, i / 2);
  }
  const faces = new Uint8Array(edges.length / 2),
    sum = new Uint8Array(faces.length);
  // The dot-product field evaluates on FACE: position and stored point normals
  // are averaged first. Converting individual corner signs is a different field.
  for (let f = 0; f < offsets.length - 1; f++) {
    let px = 0,
      py = 0,
      pz = 0,
      nx = 0,
      ny = 0,
      nz = 0;
    const start = offsets[f],
      end = offsets[f + 1],
      count = end - start;
    for (let i = start; i < end; i++) {
      const j = loops[i] * 6;
      px += vertices[j];
      py += vertices[j + 1];
      pz += vertices[j + 2];
      nx += vertices[j + 3];
      ny += vertices[j + 4];
      nz += vertices[j + 5];
    }
    const face =
      (px / count - cam.x) * nx +
        (py / count - cam.y) * ny +
        (pz / count - cam.z) * nz >
      0
        ? 1
        : 0;
    for (let i = start; i < end; i++) {
      const a = loops[i],
        b = loops[i + 1 < end ? i + 1 : start],
        edge = edgeMap.get(a < b ? a + ":" + b : b + ":" + a);
      if (edge !== undefined) {
        faces[edge]++;
        sum[edge] += face;
      }
    }
  }
  const adjacency = new Map<number, number[]>(),
    selected = new Uint8Array(faces.length);
  for (let e = 0; e < faces.length; e++) {
    const a = edges[e * 2],
      b = edges[e * 2 + 1],
      boundary = sum[e] > 0 && sum[e] < faces[e],
      keep = boundary || crease[e] >= 1.309 || (faces[e] < 2 && !seams[e]);
    if (!keep || back[a] || back[b]) continue;
    selected[e] = 1;
    for (const v of [a, b]) {
      let list = adjacency.get(v);
      if (!list) adjacency.set(v, (list = []));
      list.push(e);
    }
  }
  const curves: number[][] = [],
    used = new Uint8Array(selected.length);
  const trace = (start: number, edge: number) => {
    const curve = [start];
    let v = start,
      e = edge;
    while (!used[e]) {
      used[e] = 1;
      v = edges[e * 2] === v ? edges[e * 2 + 1] : edges[e * 2];
      curve.push(v);
      const next = adjacency.get(v)!;
      if (next.length !== 2) break;
      e = next[0] === e ? next[1] : next[0];
    }
    if (curve.length > 1) curves.push(curve);
  };
  for (const [v, list] of adjacency)
    if (list.length !== 2) for (const e of list) if (!used[e]) trace(v, e);
  for (let e = 0; e < selected.length; e++)
    if (selected[e] && !used[e]) trace(edges[e * 2], e);
  const own = !visibility;
  visibility ??= new SourceVisibility(
    source,
    [{ role: 1, offset: 0, vertices: source.length / 6 }],
    camera,
  );
  const samples: ContourSample[] = [],
    view = new T.Vector3(),
    result: { p: T.Vector3; x: number; y: number }[][] = [];
  for (const curve of curves) {
    let segment: { p: T.Vector3; x: number; y: number }[] = [];
    const emit = () => {
      if (segment.length > 1) result.push(segment);
      segment = [];
    };
    const points = curve.map(
        (index) =>
          new T.Vector3(
            vertices[index * 6],
            vertices[index * 6 + 1],
            vertices[index * 6 + 2],
          ),
      ),
      screen = points.map((p) => p.clone().project(camera)),
      arc = [0];
    for (let j = 1; j < points.length; j++)
      arc.push(
        arc[j - 1] +
          Math.hypot(
            ((screen[j].x - screen[j - 1].x) *
              Math.min(height * aspect, 1920)) /
              2,
            ((screen[j].y - screen[j - 1].y) * Math.min(height, 1920)) / 2,
          ),
      );
    const total = arc.at(-1)!,
      closed = curve[0] === curve.at(-1),
      count = Math.max(2, Math.floor(total) + (closed ? 0 : 1));
    let edge = 1;
    for (let j = 0; j < count; j++) {
      const target = (total * j) / (closed ? count : count - 1);
      while (edge < arc.length - 1 && arc[edge] < target) edge++;
      const t =
        (target - arc[edge - 1]) / Math.max(1e-12, arc[edge] - arc[edge - 1]);
      world.copy(points[edge - 1]).lerp(points[edge], t);
      view.copy(world).project(camera);
      const x = (view.x + 1) * 0.5 * aspect,
        y = (view.y + 1) * 0.5,
        padding = topology.layer === 1 ? 0.1 : 0;
      if (
        view.z > 1 ||
        view.z < -1 ||
        x < -padding * aspect ||
        x > (1 + padding) * aspect ||
        y < -padding ||
        y > 1 + padding ||
        !visibility.visible(world, topology.layer)
      ) {
        emit();
        continue;
      }
      segment.push({ p: world.clone(), x, y });
    }
    emit();
  }
  if (own) visibility.dispose();
  for (const curve of result) {
    for (let k = 0; k < smooth; k++) {
      const old = curve.map((p) => [p.x, p.y]);
      for (let i = 1; i < curve.length - 1; i++) {
        curve[i].x = (old[i - 1][0] + old[i][0] + old[i + 1][0]) / 3;
        curve[i].y = (old[i - 1][1] + old[i][1] + old[i + 1][1]) / 3;
      }
    }
    const first = curve[0],
      last = curve.at(-1)!,
      sign = last.x - first.x + last.y - first.y >= 0 ? 1 : -1;
    const curveSamples: ContourSample[] = [];
    for (let i = 0; i < curve.length; i++) {
      const a = curve[Math.max(0, i - 1)],
        b = curve[Math.min(curve.length - 1, i + 1)],
        dx = b.x - a.x,
        dy = b.y - a.y,
        length = Math.hypot(dx, dy);
      if (length > 1e-9)
        curveSamples.push({
          x: curve[i].x,
          y: curve[i].y,
          tx: (dx / length) * sign,
          ty: (dy / length) * sign,
        });
    }
    for (let i = 0; i < curveSamples.length - 1; i++)
      curveSamples[i].next = { ...curveSamples[i + 1] };
    samples.push(...curveSamples);
  }
  return samples;
}
