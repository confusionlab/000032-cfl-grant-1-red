import * as T from "three";
import type { SequenceFrame } from "./sequences.ts";
import type { SourceTopology } from "./nativeContours.ts";

/** Ordinary evaluated glTF triangles for the original paint graph. No strokes
 * or finished render pixels are imported. Includes skinning and morph targets. */
export function livePaintSource(roles: ReadonlyMap<T.Mesh, number>) {
  const capacity = [...roles.keys()].reduce(
    (sum, mesh) =>
      sum +
      (mesh.geometry.index?.count ??
        mesh.geometry.getAttribute("position").count),
    0,
  );
  const raw = new Float32Array(capacity * 6),
    triangles = new Uint32Array(Math.floor(capacity / 3));
  let cursor = 0,
    uniqueBase = 0;
  const cornerIds = new Uint32Array(capacity);
  const parts: SequenceFrame["parts"] = [];
  const groups = new Map<
    number,
    {
      vertices: number[];
      loops: number[];
      edges: Map<string, [number, number]>;
    }
  >();
  const a = new T.Vector3(),
    b = new T.Vector3(),
    c = new T.Vector3(),
    normal = new T.Vector3();
  let ordinal = 0;
  for (const [mesh, role] of roles) {
    let visible = true;
    for (let node: T.Object3D | null = mesh; node; node = node.parent)
      visible &&= node.visible;
    if (!visible) continue;
    const skinned = mesh as T.SkinnedMesh;
    if (skinned.isSkinnedMesh) skinned.skeleton.update();
    const geometry = mesh.geometry,
      count = geometry.index?.count ?? geometry.getAttribute("position").count;
    const layer = role === 2 ? 2 : 1;
    let group = groups.get(layer);
    if (!group)
      groups.set(
        layer,
        (group = { vertices: [], loops: [], edges: new Map() }),
      );
    const positions: T.Vector3[] = [],
      normals: T.Vector3[] = [],
      welded = new Map<string, number>();
    const localTriangles: number[] = [];
    const visited = new Int32Array(
      geometry.getAttribute("position").count,
    ).fill(-1);
    const index = (corner: number) => {
      const vertex = geometry.index ? geometry.index.getX(corner) : corner;
      if (visited[vertex] >= 0) return visited[vertex];
      const p = mesh
        .getVertexPosition(vertex, new T.Vector3())
        .applyMatrix4(mesh.matrixWorld);
      // glTF commonly splits one geometric vertex at UV and normal seams.
      const key = `${Math.round(p.x * 1e6)}/${Math.round(p.y * 1e6)}/${Math.round(p.z * 1e6)}`;
      let id = welded.get(key);
      if (id === undefined) {
        id = positions.length;
        welded.set(key, id);
        positions.push(p);
        normals.push(new T.Vector3());
      }
      visited[vertex] = id;
      return id;
    };
    const start = Math.max(0, geometry.drawRange.start),
      end = Math.min(count, start + geometry.drawRange.count);
    for (let i = start; i + 2 < end; i += 3) {
      const ids = [index(i), index(i + 1), index(i + 2)];
      a.copy(positions[ids[0]]);
      b.copy(positions[ids[1]]);
      c.copy(positions[ids[2]]);
      normal.subVectors(b, a).cross(c.sub(a));
      if (normal.lengthSq() < 1e-20) continue;
      for (const id of ids) normals[id].add(normal);
      localTriangles.push(...ids);
    }
    const base = group.vertices.length / 6;
    positions.forEach((p, i) => {
      const n = normals[i].normalize();
      group!.vertices.push(p.x, p.y, p.z, n.x, n.y, n.z);
    });
    const offset = cursor / 6;
    for (let i = 0; i < localTriangles.length; i += 3) {
      triangles[ordinal] = ordinal++;
      for (let j = 0; j < 3; j++) {
        const id = localTriangles[i + j];
        const p = positions[id],
          n = normals[id];
        cornerIds[cursor / 6] = uniqueBase + id;
        raw[cursor++] = p.x;
        raw[cursor++] = p.y;
        raw[cursor++] = p.z;
        raw[cursor++] = n.x;
        raw[cursor++] = n.y;
        raw[cursor++] = n.z;
        const u = base + id,
          v = base + localTriangles[i + ((j + 1) % 3)];
        group.loops.push(u);
        group.edges.set(u < v ? `${u}/${v}` : `${v}/${u}`, [u, v]);
      }
    }
    if (cursor / 6 > offset)
      parts.push({
        name: mesh.name,
        role,
        sourceLayer: layer,
        offset,
        vertices: cursor / 6 - offset,
      });
    uniqueBase += positions.length;
  }
  const topology: SourceTopology[] = [...groups].map(([layer, g]) => ({
    layer,
    vertices: Float32Array.from(g.vertices),
    edges: Uint32Array.from([...g.edges.values()].flat()),
    crease: new Float32Array(g.edges.size),
    seams: new Uint32Array(g.edges.size),
    back: new Uint32Array(g.vertices.length / 6),
    offsets: Uint32Array.from(
      { length: g.loops.length / 3 + 1 },
      (_, i) => i * 3,
    ),
    loops: Uint32Array.from(g.loops),
  }));
  return {
    data: raw.subarray(0, cursor),
    triangles: triangles.subarray(0, ordinal),
    parts,
    topology,
    cornerIds: cornerIds.subarray(0, cursor / 6),
  };
}
