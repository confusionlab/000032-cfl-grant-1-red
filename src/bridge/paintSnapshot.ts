import * as T from "three";

export type PaintColorState = {
  uuid: string;
  color?: number[];
  emissive?: number[];
  background?: number[];
};
const geometryCache = new WeakMap<
  T.BufferGeometry,
  { signature: string; arrays: ArrayLike<number>[]; json: any }
>();
const arrayTypes: Record<string, any> = {
  Float32Array,
  Float64Array,
  Uint32Array,
  Uint16Array,
  Uint8Array,
  Int32Array,
  Int16Array,
  Int8Array,
  Uint8ClampedArray,
};
function geometrySnapshot(geometry: T.BufferGeometry) {
  const attributes = [
    geometry.index,
    ...Object.values(geometry.attributes),
    ...Object.values(geometry.morphAttributes).flat(),
  ].filter(Boolean) as (T.BufferAttribute | T.InterleavedBufferAttribute)[];
  const arrays = attributes.map((a) => a.array);
  const signature =
    Object.keys(geometry.attributes).join("/") +
    "/" +
    attributes
      .map(
        (a) =>
          `${a.itemSize}/${a.count}/${(a as T.BufferAttribute).version ?? (a as T.InterleavedBufferAttribute).data.version}`,
      )
      .join("/");
  let cached = geometryCache.get(geometry);
  if (
    !cached ||
    cached.signature !== signature ||
    arrays.some((array, i) => array !== cached!.arrays[i])
  ) {
    const json = geometry.toJSON();
    const pack = (value: any) => {
      if (!value || typeof value !== "object") return;
      if (Array.isArray(value.array) && arrayTypes[value.type])
        value.array = new arrayTypes[value.type](value.array);
      if (value.arrayBuffers)
        for (const key of Object.keys(value.arrayBuffers))
          value.arrayBuffers[key] = new Uint32Array(value.arrayBuffers[key]);
      for (const entry of Object.values(value))
        if (!ArrayBuffer.isView(entry)) pack(entry);
    };
    pack(json);
    cached = { signature, arrays, json };
    geometryCache.set(geometry, cached);
  }
  // Transfer an independent typed-buffer copy. Never detach live mesh data.
  return structuredClone(cached.json);
}
/** Object3D JSON is convenient for a worker snapshot, but its hexadecimal
 * colors lose authored precision and decomposed transforms can move seeds. */
export function capturePaintScene(scene: T.Scene) {
  const meta: any = {
    geometries: {},
    materials: {},
    textures: {},
    images: {},
    shapes: {},
    skeletons: {},
    animations: {},
    nodes: {},
  };
  scene.traverse((node) => {
    const geometry = (node as T.Mesh).geometry;
    if (geometry && !meta.geometries[geometry.uuid])
      meta.geometries[geometry.uuid] = geometrySnapshot(geometry);
  });
  const json: any = scene.toJSON(meta);
  for (const key of Object.keys(meta)) {
    const values = Object.values(meta[key]);
    if (values.length) json[key] = values;
  }
  const transfer: ArrayBuffer[] = [];
  const collect = (value: any) => {
    if (ArrayBuffer.isView(value)) {
      if (!transfer.includes(value.buffer as ArrayBuffer))
        transfer.push(value.buffer as ArrayBuffer);
      return;
    }
    if (value && typeof value === "object")
      for (const entry of Object.values(value)) collect(entry);
  };
  collect(json.geometries);
  const freeze = (node: any) => {
    node.matrixAutoUpdate = false;
    node.children?.forEach(freeze);
  };
  freeze(json.object);
  const colors = new Map<string, PaintColorState>();
  const capture = (item: T.Object3D | T.Material) => {
    const value = item as unknown as {
      uuid: string;
      color?: T.Color;
      emissive?: T.Color;
    };
    const background = (item as T.Scene).background;
    if (value.color || value.emissive || background instanceof T.Color)
      colors.set(item.uuid, {
        uuid: item.uuid,
        color: value.color?.toArray(),
        emissive: value.emissive?.toArray(),
        background:
          background instanceof T.Color ? background.toArray() : undefined,
      });
  };
  scene.traverse((node) => {
    capture(node);
    if ((node as T.Mesh).isMesh) {
      const material = (node as T.Mesh).material;
      for (const m of Array.isArray(material) ? material : [material])
        capture(m);
    }
  });
  return { scene: json, colors: [...colors.values()], transfer };
}
export function restorePaintColors(
  scene: T.Object3D,
  states: PaintColorState[],
) {
  const colors = new Map(states.map((state) => [state.uuid, state]));
  const restore = (item: T.Object3D | T.Material) => {
    const state = colors.get(item.uuid),
      value = item as unknown as { color?: T.Color; emissive?: T.Color };
    if (state?.color) value.color?.fromArray(state.color);
    if (state?.emissive) value.emissive?.fromArray(state.emissive);
    if (state?.background)
      (item as T.Scene).background = new T.Color().fromArray(state.background);
  };
  scene.traverse((node) => {
    restore(node);
    if ((node as T.Mesh).isMesh) {
      const material = (node as T.Mesh).material;
      for (const m of Array.isArray(material) ? material : [material])
        restore(m);
    }
  });
}
