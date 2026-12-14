import * as T from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";

/** Dispose an evicted asset, never merely a shot temporarily taken off stage. */
export function disposeGltf(gltf: GLTF) {
  const geometries = new Set<T.BufferGeometry>(),
    materials = new Set<T.Material>(),
    skeletons = new Set<T.Skeleton>(),
    textures = new Set<T.Texture>();
  gltf.scene.traverse((o) => {
    if (!(o as T.Mesh).isMesh) return;
    const mesh = o as T.Mesh;
    geometries.add(mesh.geometry);
    for (const material of Array.isArray(mesh.material)
      ? mesh.material
      : [mesh.material])
      materials.add(material);
    if ((mesh as T.SkinnedMesh).isSkinnedMesh)
      skeletons.add((mesh as T.SkinnedMesh).skeleton);
  });
  for (const material of materials)
    for (const value of Object.values(material))
      if (value instanceof T.Texture) textures.add(value);
  geometries.forEach((g) => g.dispose());
  materials.forEach((m) => m.dispose());
  skeletons.forEach((s) => s.dispose());
  textures.forEach((t) => t.dispose());
}
