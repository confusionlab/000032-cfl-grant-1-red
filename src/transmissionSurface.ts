import * as T from "three";
import { MeshBVH, MeshBVHUniformStruct } from "three-mesh-bvh";
import type { SequenceFrame } from "./sequences";

/** Unpainted source intersections in camera space. Color-only meshes participate
 * in transmission, but never enter scattering, contours, or ribbon generation. */
export class TransmissionSurface {
  readonly empty = new MeshBVHUniformStruct();
  uniform: MeshBVHUniformStruct | null = null;
  constructor() {
    const geometry = new T.BufferGeometry();
    geometry.setAttribute(
      "position",
      new T.Float32BufferAttribute([-1, -1, -1e6, 1, -1, -1e6, 0, 1, -1e6], 3),
    );
    this.empty.updateFrom(new MeshBVH(geometry));
    geometry.dispose();
  }
  set(
    frame: SequenceFrame,
    source: Float32Array,
    camera: T.Camera,
    occluder: Float32Array | null,
    sphereEnabled: boolean,
  ) {
    this.dispose();
    const matrices =
      sphereEnabled && occluder
        ? (frame.colorOccluders ?? [])
            .filter((o) => o.enabled)
            .map((o) => new T.Matrix4().fromArray(o.matrixWorld))
        : [];
    const positions = new Float32Array(
      source.length / 2 + matrices.length * (occluder?.length ?? 0),
    );
    const p = new T.Vector3();
    let cursor = 0;
    for (let i = 0; i < source.length; i += 6) {
      p.fromArray(source, i).applyMatrix4(camera.matrixWorldInverse);
      positions.set([p.x, p.y, p.z], cursor);
      cursor += 3;
    }
    for (const matrix of matrices) {
      matrix.premultiply(camera.matrixWorldInverse);
      for (let i = 0; i < occluder!.length; i += 3) {
        p.fromArray(occluder!, i).applyMatrix4(matrix);
        positions.set([p.x, p.y, p.z], cursor);
        cursor += 3;
      }
    }
    if (!positions.length) return;
    const geometry = new T.BufferGeometry();
    geometry.setAttribute("position", new T.BufferAttribute(positions, 3));
    const bvh = new MeshBVH(geometry, { targetLeafSize: 8 });
    this.uniform = new MeshBVHUniformStruct();
    this.uniform.updateFrom(bvh);
    geometry.dispose();
  }
  dispose() {
    this.uniform?.dispose();
    this.uniform = null;
  }
}
