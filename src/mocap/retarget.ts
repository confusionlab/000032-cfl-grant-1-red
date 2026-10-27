import * as T from "three";
import { BVHLoader } from "three/addons/loaders/BVHLoader.js";

export interface GltfNode {
  name?: string;
  children?: number[];
  translation?: number[];
  rotation?: number[];
  scale?: number[];
  matrix?: number[];
}
export interface GltfDocument {
  nodes: GltfNode[];
  skins: { joints: number[] }[];
  scenes: { nodes: number[] }[];
  scene?: number;
  buffers: { byteLength: number }[];
  bufferViews: object[];
  accessors: object[];
  animations?: object[];
  [key: string]: unknown;
}
export interface MotionInfo {
  sourceFps: number;
  sourceFrames: number;
  fps: number;
  frames: number;
  duration: number;
  mappedBones: number;
  scale: number;
}
export const canonical = (name: string) =>
  name
    .replace(/^mixamorig[:_]?/i, "")
    .replace(/[^a-z0-9]/gi, "")
    .toLowerCase();

export function parseGlb(bytes: Uint8Array): {
  document: GltfDocument;
  binary: Uint8Array;
} {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (view.getUint32(0, true) !== 0x46546c67 || view.getUint32(4, true) !== 2)
    throw new Error("Expected a glTF 2 binary model");
  const size = view.getUint32(12, true);
  const document = JSON.parse(
    new TextDecoder().decode(bytes.subarray(20, 20 + size)),
  ) as GltfDocument;
  const start = 20 + size;
  return {
    document,
    binary: bytes.slice(start + 8, start + 8 + view.getUint32(start, true)),
  };
}

export function buildRestRig(document: GltfDocument) {
  const joints = new Set(document.skins[0].joints);
  const nodes = document.nodes.map((data, i) => {
    const node = joints.has(i) ? new T.Bone() : new T.Object3D();
    node.name = T.PropertyBinding.sanitizeNodeName(data.name ?? `node_${i}`);
    if (data.matrix)
      new T.Matrix4()
        .fromArray(data.matrix)
        .decompose(node.position, node.quaternion, node.scale);
    else {
      if (data.translation) node.position.fromArray(data.translation);
      if (data.rotation) node.quaternion.fromArray(data.rotation);
      if (data.scale) node.scale.fromArray(data.scale);
    }
    return node;
  });
  document.nodes.forEach((data, i) =>
    data.children?.forEach((c) => nodes[i].add(nodes[c])),
  );
  const root = new T.Group();
  document.scenes[document.scene ?? 0].nodes.forEach((i) => root.add(nodes[i]));
  root.updateMatrixWorld(true);
  const bones = document.skins[0].joints.map((i) => nodes[i] as T.Bone);
  return { root, bones, nodes };
}

const WORLD = new T.Vector3();
const worldPosition = (o: T.Object3D) => o.getWorldPosition(new T.Vector3());
const worldRotation = (o: T.Object3D) =>
  o.getWorldQuaternion(new T.Quaternion());
const CHILD: Record<string, string> = {
  hips: "spine",
  spine: "spine1",
  spine1: "spine2",
  spine2: "neck",
  neck: "head",
  head: "headtopend",
  leftshoulder: "leftarm",
  leftarm: "leftforearm",
  leftforearm: "lefthand",
  lefthand: "lefthandindex1",
  rightshoulder: "rightarm",
  rightarm: "rightforearm",
  rightforearm: "righthand",
  righthand: "righthandindex1",
  leftupleg: "leftleg",
  leftleg: "leftfoot",
  leftfoot: "lefttoebase",
  rightupleg: "rightleg",
  rightleg: "rightfoot",
  rightfoot: "righttoebase",
};

/** Retarget measured global bone rotations, with rest-direction alignment.
 * Helper joints are included by the source mixer. Target lengths and finger
 * rest poses stay intact. The browser and native export use this same clip.
 */
export function retargetBvh(
  text: string,
  document: GltfDocument,
  name: string,
  fps = 30,
) {
  const sourceFrames = Number(text.match(/Frames:\s*(\d+)/)?.[1]);
  const step = Number(text.match(/Frame Time:\s*([\d.e+-]+)/)?.[1]);
  if (
    !Number.isSafeInteger(sourceFrames) ||
    sourceFrames < 2 ||
    !Number.isFinite(step) ||
    step <= 0
  )
    throw new Error("Invalid BVH timing");
  const reportedFps = 1 / step;
  const nearest = [24, 25, 30, 50, 60, 100, 120, 240].find(
    (f) => Math.abs(f - reportedFps) < 0.01,
  );
  const sourceFps = nearest ?? reportedFps;
  const duration = (sourceFrames - 1) / sourceFps;
  const source = new BVHLoader().parse(text);
  for (const track of source.clip.tracks)
    for (let i = 0; i < track.times.length; i++) track.times[i] = i / sourceFps;
  source.clip.duration = duration;
  const sourceRoot = source.skeleton.bones[0];
  sourceRoot.updateMatrixWorld(true);
  const src = new Map(source.skeleton.bones.map((b) => [canonical(b.name), b]));
  const target = buildRestRig(document);
  const dst = new Map(target.bones.map((b) => [canonical(b.name), b]));
  const hip = dst.get("hips"),
    srcHip = src.get("hips");
  if (!hip || !srcHip) throw new Error("Missing Hips joint");
  function sourceName(key: string) {
    if (src.has("lowerback"))
      return (
        ({ spine2: "neck", neck: "neck1" } as Record<string, string>)[key] ??
        key
      );
    return key;
  }
  const ordered = [...target.bones].sort((a, b) => depth(a) - depth(b));
  const plans = ordered.flatMap((bone) => {
    const key = canonical(bone.name),
      from = src.get(sourceName(key));
    // Finger tracks differ between capture systems. Keep Red's authored hand
    // shape instead of stretching finger chains to an unrelated skeleton.
    if (!from || /hand(?:thumb|index|middle|ring|pinky)/.test(key)) return [];
    const restRotation = worldRotation(bone);
    const child = CHILD[key],
      tc = child ? dst.get(child) : undefined;
    let sc = child ? src.get(sourceName(child)) : undefined;
    if (key === "spine1" && sc === from) sc = src.get("neck1");
    if (key === "head")
      sc = from.children.find((b) => b.type === "Bone") as T.Bone | undefined;
    let align = new T.Quaternion();
    if (tc && sc) {
      const a = worldPosition(tc).sub(worldPosition(bone));
      const b = worldPosition(sc).sub(worldPosition(from));
      if (a.lengthSq() > 1e-10 && b.lengthSq() > 1e-10)
        align.setFromUnitVectors(a.normalize(), b.normalize());
    }
    return [
      {
        bone,
        from,
        correction: align.multiply(restRotation),
        values: [] as number[],
      },
    ];
  });
  if (plans.length < 18)
    throw new Error(
      `Unsupported skeleton: only ${plans.length} major joints matched`,
    );
  const leg = (map: Map<string, T.Bone>) => {
    const a = map.get("leftupleg"),
      b = map.get("leftleg"),
      c = map.get("leftfoot");
    if (!a || !b || !c) throw new Error("Missing leg joints");
    return (
      worldPosition(a).distanceTo(worldPosition(b)) +
      worldPosition(b).distanceTo(worldPosition(c))
    );
  };
  const scale = leg(dst) / leg(src);
  const restFloor = Math.min(
    ...["leftfoot", "rightfoot", "lefttoebase", "righttoebase"].map(
      (k) => dst.get(k)?.getWorldPosition(WORLD).y ?? Infinity,
    ),
  );
  const mixer = new T.AnimationMixer(sourceRoot);
  const action = mixer.clipAction(source.clip);
  action.setLoop(T.LoopOnce, 1);
  action.clampWhenFinished = true;
  action.play();
  const count = Math.round(duration * fps) + 1;
  const times = new Float32Array(count),
    positions: number[] = [];
  const rootStart = new T.Vector3(),
    offset = new T.Vector3();
  const previous = plans.map(() => new T.Quaternion());
  for (let i = 0; i < count; i++) {
    const time = Math.min(i / fps, duration);
    times[i] = i / fps;
    mixer.setTime(time);
    sourceRoot.updateMatrixWorld(true);
    const p = worldPosition(srcHip).multiplyScalar(scale);
    if (i === 0) {
      rootStart.copy(p);
      offset.set(-p.x, 0, -p.z);
    }
    hip.position.copy(p.add(offset));
    for (let n = 0; n < plans.length; n++) {
      const plan = plans[n];
      const world = worldRotation(plan.from).multiply(plan.correction);
      const parent = plan.bone.parent
        ? worldRotation(plan.bone.parent)
        : new T.Quaternion();
      plan.bone.quaternion.copy(parent.invert().multiply(world)).normalize();
      if (i && previous[n].dot(plan.bone.quaternion) < 0)
        plan.bone.quaternion.set(
          -plan.bone.quaternion.x,
          -plan.bone.quaternion.y,
          -plan.bone.quaternion.z,
          -plan.bone.quaternion.w,
        );
      previous[n].copy(plan.bone.quaternion);
      plan.bone.updateMatrixWorld(true);
      plan.values.push(...plan.bone.quaternion.toArray());
    }
    if (i === 0) {
      const floor = Math.min(
        ...["leftfoot", "rightfoot", "lefttoebase", "righttoebase"].map(
          (k) => dst.get(k)?.getWorldPosition(WORLD).y ?? Infinity,
        ),
      );
      offset.y = restFloor - floor;
      hip.position.y += offset.y;
      target.root.updateMatrixWorld(true);
    }
    positions.push(...hip.position.toArray());
  }
  mixer.stopAllAction();
  mixer.uncacheRoot(sourceRoot);
  const tracks: T.KeyframeTrack[] = [
    new T.VectorKeyframeTrack(hip.name + ".position", times, positions),
  ];
  plans.forEach((plan) =>
    tracks.push(
      new T.QuaternionKeyframeTrack(
        plan.bone.name + ".quaternion",
        times,
        plan.values,
      ),
    ),
  );
  const info: MotionInfo = {
    sourceFps,
    sourceFrames,
    fps,
    frames: count,
    duration: (count - 1) / fps,
    mappedBones: plans.length,
    scale,
  };
  return { clip: new T.AnimationClip(name, info.duration, tracks), info };
}
function depth(o: T.Object3D): number {
  return o.parent ? 1 + depth(o.parent) : 0;
}

export function trimMotion(
  clip: T.AnimationClip,
  start: number,
  end: number,
  fps: number,
  inPlace = false,
) {
  const last = Math.round(clip.duration * fps);
  if (
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 0 ||
    end < start ||
    end > last
  )
    throw new Error(`Choose a range between 0 and ${last}`);
  const count = end - start + 1;
  const tracks = clip.tracks.map((track) => {
    const size = track.getValueSize(),
      values: number[] = [];
    // Interpolants give exact boundary samples even if future caches use
    // reduced keys. Inclusive endpoints are kept; duration is never stretched.
    const interpolant = (
      track as T.KeyframeTrack & { createInterpolant(): T.Interpolant }
    ).createInterpolant();
    const origin = Array.from(interpolant.evaluate(start / fps));
    for (let i = 0; i < count; i++) {
      const value = Array.from(interpolant.evaluate((start + i) / fps));
      if (track.name.endsWith(".position")) {
        value[0] -= origin[0];
        value[2] -= origin[2];
        if (inPlace) {
          value[0] = 0;
          value[2] = 0;
        }
      }
      values.push(...value);
    }
    const times = Float32Array.from({ length: count }, (_, i) => i / fps);
    return size === 4
      ? new T.QuaternionKeyframeTrack(track.name, times, values)
      : new T.VectorKeyframeTrack(track.name, times, values);
  });
  return new T.AnimationClip(
    `${clip.name} [${start}-${end}]`,
    (count - 1) / fps,
    tracks,
  );
}

/** Add exactly the preview's animation samples to the unchanged Red GLB. */
export function animatedGlb(model: Uint8Array, clip: T.AnimationClip) {
  const { document, binary } = parseGlb(model);
  const chunks: Uint8Array[] = [binary];
  let offset = binary.length;
  const append = (values: ArrayLike<number>, size: number, type: string) => {
    const floats = Float32Array.from(values),
      bytes = new Uint8Array(floats.buffer);
    const viewIndex = document.bufferViews.length;
    document.bufferViews.push({
      buffer: 0,
      byteOffset: offset,
      byteLength: bytes.length,
    });
    const index = document.accessors.length;
    const accessor: Record<string, unknown> = {
      bufferView: viewIndex,
      componentType: 5126,
      count: floats.length / size,
      type,
    };
    if (size === 1) {
      accessor.min = [floats[0]];
      accessor.max = [floats[floats.length - 1]];
    }
    document.accessors.push(accessor);
    chunks.push(bytes);
    offset += bytes.length;
    return index;
  };
  const samplers: object[] = [],
    channels: object[] = [];
  for (const track of clip.tracks) {
    const split = track.name.lastIndexOf("."),
      name = track.name.slice(0, split),
      property = track.name.slice(split + 1);
    const node = document.nodes.findIndex(
      (n) => T.PropertyBinding.sanitizeNodeName(n.name ?? "") === name,
    );
    if (node < 0) throw new Error(`Export bone missing: ${name}`);
    const input = append(track.times, 1, "SCALAR"),
      output = append(
        track.values,
        track.getValueSize(),
        property === "quaternion" ? "VEC4" : "VEC3",
      );
    channels.push({
      sampler: samplers.length,
      target: {
        node,
        path: property === "quaternion" ? "rotation" : "translation",
      },
    });
    samplers.push({ input, output, interpolation: "LINEAR" });
  }
  document.animations = [{ name: clip.name, channels, samplers }];
  document.buffers = [{ byteLength: offset }];
  let json = new TextEncoder().encode(JSON.stringify(document));
  const padded = new Uint8Array(Math.ceil(json.length / 4) * 4).fill(32);
  padded.set(json);
  json = padded;
  const output = new Uint8Array(28 + json.length + offset),
    view = new DataView(output.buffer);
  view.setUint32(0, 0x46546c67, true);
  view.setUint32(4, 2, true);
  view.setUint32(8, output.length, true);
  view.setUint32(12, json.length, true);
  view.setUint32(16, 0x4e4f534a, true);
  output.set(json, 20);
  view.setUint32(20 + json.length, offset, true);
  view.setUint32(24 + json.length, 0x004e4942, true);
  let pos = 28 + json.length;
  for (const chunk of chunks) {
    output.set(chunk, pos);
    pos += chunk.length;
  }
  return output;
}
