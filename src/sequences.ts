import * as T from "three";
import { EXRLoader } from "three/addons/loaders/EXRLoader.js";
import type { Settings, Shot } from "./model.ts";
import { parseSourceTopology } from "./nativeContours.ts";
import type {ParameterMark} from './camera-marks.ts';
import {validateHandBleed,type HandBleed} from './hand-bleed.ts';

export interface SequenceFrame {
  handBleed?:HandBleed;
  frame: number;
  geometry: string;
  lighting: string;
  originalLighting?: string;
  pigmentLighting?: string;
  transmissionLighting?: string;
  seedTriangles?: string;
  sourceTopology?: string;
  parts: {
    name?: string;
    material?: string;
    sourceLayer?: number;
    role: number;
    offset: number;
    vertices: number;
  }[];
  camera: { matrixWorld: number[]; projection: number[] };
  sourceDepthRanges?: Record<string, [number, number]>;
  colorOccluders?: {
    name: string;
    matrixWorld: number[];
    color: number[];
    enabled: boolean;
  }[];
}
export interface Sequence {
  /** Sparse approval stills, never a frame-complete animation or video. */
  previewOnly?: boolean;
  parameterMark?: ParameterMark;
  appearance?: string;
  librarySource?: string;
  id: string;
  label: string;
  fps: number;
  frameRange: number[];
  resolution: number[];
  frames: SequenceFrame[];
  paintLayers?: { name: string; roles: number[]; settings: Settings }[];
  post?: Shot["post"];
  colorOccluderMesh?: string;
}
export interface SequenceManifest {
  schema: string;
  appearance?: string;
  source: string;
  shots: Sequence[];
}
const finite = (x: unknown) => typeof x === "number" && Number.isFinite(x);
// The current full-detail Running crowd export reaches 549 MiB. Keep geometry
// bounded separately from lighting, and outside the much smaller resident cache.
export const sourceGeometryLimit = 1024 * 1024 * 1024;
export function assetPath(path: unknown): string {
  if (
    typeof path !== "string" ||
    !path ||
    path.includes("\\") ||
    path.startsWith("/") ||
    path.split("/").some((p) => p === ".." || p === ".") ||
    /[:?#\x00-\x1f]/.test(path)
  )
    throw new Error("Animation assets must use paths within their folder.");
  return path;
}
/** Validate before allocating geometry or uploading it to the GPU. */
export function parseSequenceManifest(value: unknown): SequenceManifest {
  const m = value as SequenceManifest;
  if (
    !m ||
    m.schema !== "custom-paint-animation/1" ||
    !Array.isArray(m.shots) ||
    !m.shots.length ||
    m.shots.length > 32
  )
    throw new Error("Choose a Custom Paint animation manifest.");
  const ids = new Set<string>();
  for (const s of m.shots) {
    if (
      !s ||
      typeof s.id !== "string" ||
      !/^[-A-Za-z0-9_]{1,64}$/.test(s.id) ||
      ids.has(s.id) ||
      typeof s.label !== "string"
    )
      throw new Error("Invalid or duplicate animation shot.");
    ids.add(s.id);
    if (
      !finite(s.fps) ||
      s.fps <= 0 ||
      s.fps > 240 ||
      !Array.isArray(s.resolution) ||
      s.resolution.length !== 2 ||
      s.resolution.some((n) => !Number.isInteger(n) || n < 1 || n > 16384)
    )
      throw new Error("Invalid animation timing or image size.");
    if (!Array.isArray(s.frames) || !s.frames.length || s.frames.length > 10000)
      throw new Error("Invalid animation frames.");
    let previous = -Infinity;
    for (const f of s.frames) {
      if(f.handBleed)validateHandBleed(f.handBleed);
      if (!Number.isInteger(f.frame) || f.frame <= previous)
        throw new Error("Animation frames must be ordered and unique.");
      previous = f.frame;
      assetPath(f.geometry);
      assetPath(f.originalLighting ?? f.lighting);
      if (f.pigmentLighting) assetPath(f.pigmentLighting);
      if (f.transmissionLighting) assetPath(f.transmissionLighting);
      if (f.seedTriangles) assetPath(f.seedTriangles);
      if (f.sourceTopology) assetPath(f.sourceTopology);
      if (
        !f.camera ||
        [f.camera.matrixWorld, f.camera.projection].some(
          (a) =>
            !Array.isArray(a) || a.length !== 16 || a.some((n) => !finite(n)),
        )
      )
        throw new Error("Invalid animation camera.");
      if (
        f.sourceDepthRanges &&
        Object.values(f.sourceDepthRanges).some(
          (r) =>
            !Array.isArray(r) ||
            r.length !== 2 ||
            r.some((v) => !finite(v)) ||
            r[0] <= 0 ||
            r[1] < r[0],
        )
      )
        throw new Error("Invalid source depth bounds.");
      if (
        !Array.isArray(f.parts) ||
        f.parts.some(
          (p) =>
            !Number.isInteger(p.role) ||
            p.role < 1 ||
            p.role > 255 ||
            (p.sourceLayer !== undefined && ![1, 2].includes(p.sourceLayer)) ||
            ![p.offset, p.vertices].every(
              (n) => Number.isInteger(n) && n >= 0,
            ) ||
            p.vertices % 3 !== 0,
        )
      )
        throw new Error("Invalid source mesh ranges.");
      if (
        f.colorOccluders?.some(
          (o) =>
            !Array.isArray(o.matrixWorld) ||
            o.matrixWorld.length !== 16 ||
            o.matrixWorld.some((n) => !finite(n)) ||
            !Array.isArray(o.color) ||
            o.color.length !== 3 ||
            o.color.some((n) => !finite(n) || n < 0),
        )
      )
        throw new Error("Invalid pigment occluder.");
    }
    if (s.colorOccluderMesh) assetPath(s.colorOccluderMesh);
    if (s.paintLayers) {
      if (!Array.isArray(s.paintLayers) || s.paintLayers.length > 32)
        throw new Error("Invalid animation paint layers.");
      for (const layer of s.paintLayers) {
        if (
          !layer ||
          typeof layer.name !== "string" ||
          !Array.isArray(layer.roles) ||
          layer.roles.some((r) => !Number.isInteger(r) || r < 1 || r > 255) ||
          !layer.settings ||
          typeof layer.settings !== "object" ||
          Array.isArray(layer.settings)
        )
          throw new Error("Invalid animation paint profile.");
        for (const [key, value] of Object.entries(layer.settings)) {
          if (
            (typeof value === "number" && !finite(value)) ||
            (Array.isArray(value) && value.some((v) => !finite(v)))
          )
            throw new Error("Paint settings must be finite.");
          if (
            ["Render Density", "Viewport Density"].includes(key) &&
            (!Number.isInteger(value) ||
              Number(value) < 0 ||
              Number(value) > 16)
          )
            throw new Error("Paint density must be an integer from 0 to 16.");
          if (
            key === "Curve Detail Level" &&
            (!Number.isInteger(value) ||
              Number(value) < 1 ||
              Number(value) > 12)
          )
            throw new Error("Curve detail must be from 1 to 12.");
          if (
            key === "Coverage Detail" &&
            (!Number.isInteger(value) ||
              Number(value) < 64 ||
              Number(value) > 512)
          )
            throw new Error("Coverage detail must be from 64 to 512.");
          const upper = ["Min Stroke Length", "Max Stroke Length"].includes(key)
            ? 4
            : ["Min Stroke Width", "Max Stroke Width"].includes(key)
              ? 10
              : null;
          if (
            upper !== null &&
            (!finite(value) || Number(value) < 0 || Number(value) > upper)
          )
            throw new Error("Stroke size exceeds the supported slider range.");
        }
      }
    }
  }
  return {
    ...m,
    shots: m.shots.map((s) => ({
      ...s,
      appearance: m.appearance,
      librarySource: m.source,
    })),
  };
}
export function validateFrameGeometry(frame: SequenceFrame, data: ArrayBuffer) {
  if (data.byteLength % 24 || data.byteLength > sourceGeometryLimit)
    throw new Error("Invalid or oversized source geometry.");
  const ranges = [...frame.parts].sort((a, b) => a.offset - b.offset);
  let end = 0;
  for (const p of ranges) {
    if (p.offset < end || p.offset + p.vertices > data.byteLength / 24)
      throw new Error("Source geometry range is invalid.");
    end = p.offset + p.vertices;
  }
  const values = new Float32Array(data);
  for (const v of values)
    if (!Number.isFinite(v))
      throw new Error("Source geometry contains non-finite values.");
  return values;
}
/** Check dimensions before EXR decompression can allocate a large pixel array. */
export function validateLightingHeader(
  data: ArrayBuffer,
  resolution: number[],
) {
  const bytes = new Uint8Array(data),
    view = new DataView(data);
  if (bytes.length < 12 || view.getUint32(0, true) !== 20000630)
    throw new Error("Invalid EXR lighting asset.");
  let offset = 8;
  const string = () => {
    let text = "";
    while (offset < bytes.length && bytes[offset])
      text += String.fromCharCode(bytes[offset++]);
    offset++;
    return text;
  };
  while (offset < bytes.length && bytes[offset]) {
    const name = string(),
      type = string();
    if (offset + 4 > bytes.length) break;
    const size = view.getUint32(offset, true);
    offset += 4;
    if (size > bytes.length - offset) throw new Error("Truncated EXR header.");
    if (name === "dataWindow" && type === "box2i" && size === 16) {
      const width =
          view.getInt32(offset + 8, true) - view.getInt32(offset, true) + 1,
        height =
          view.getInt32(offset + 12, true) -
          view.getInt32(offset + 4, true) +
          1;
      if (
        width !== resolution[0] ||
        height !== resolution[1] ||
        width * height > 32 * 1024 * 1024
      )
        throw new Error("Lighting dimensions do not match the animation shot.");
      return;
    }
    offset += size;
  }
  throw new Error("EXR data window is missing.");
}
export class AnimationAssets {
  private cache = new Map<string, ArrayBuffer>();
  private bytes = 0;
  private pending=new Map<string,Promise<ArrayBuffer>>();
  private epoch=0;
  private decoded=new Map<string,ReturnType<EXRLoader['parse']>>();
  private decodedBytes=0;
  readonly stats={reads:0,bufferHits:0,decodes:0,decodedHits:0};
  private read: (path: string) => Promise<ArrayBuffer>;
  readonly budget: number;
  constructor(
    read: (path: string) => Promise<ArrayBuffer>,
    budget = 64 * 1024 * 1024,
  ) {
    this.read = read;
    this.budget = budget;
  }
  static fromUrl(root: string,budget=64*1024*1024) {
    return new AnimationAssets(async (path) => {
      const r = await fetch(new URL(assetPath(path), root));
      if (!r.ok || r.headers.get("content-type")?.includes("text/html"))
        throw new Error(
          `Missing animation asset: ${path}. Restart the Studio server after exporting a new asset folder.`,
        );
      return r.arrayBuffer();
    },budget);
  }
  static fromFiles(files: FileList | File[]) {
    const list = Array.from(files),
      manifest =
        list.find((f) =>
          /(^|\/)original\.json$/.test(f.webkitRelativePath || f.name),
        ) ??
        list.find((f) =>
          /(^|\/)animation\.json$/.test(f.webkitRelativePath || f.name),
        );
    if (!manifest)
      throw new Error(
        "The folder needs animation.json (or original.json) and its exported assets.",
      );
    const name = manifest.webkitRelativePath || manifest.name,
      root = name.slice(0, name.lastIndexOf("/") + 1),
      map = new Map(list.map((f) => [f.webkitRelativePath || f.name, f]));
    return {
      manifest,
      assets: new AnimationAssets(async (path) => {
        const file = map.get(root + assetPath(path));
        if (!file) throw new Error(`Missing animation asset: ${path}`);
        return file.arrayBuffer();
      }),
    };
  }
  async get(path: string) {
    assetPath(path);
    const cached = this.cache.get(path);
    if (cached) {
      this.stats.bufferHits++;
      this.cache.delete(path);
      this.cache.set(path, cached);
      return cached;
    }
    const pending=this.pending.get(path);if(pending)return pending;
    const epoch=this.epoch;
    const request=(async()=>{
      this.stats.reads++;
      const data=await this.read(path);
      const limit=path.endsWith('.bin')?sourceGeometryLimit:256*1024*1024;
      if(data.byteLength>limit)throw new Error('Animation asset exceeds its size limit.');
      if(epoch===this.epoch&&data.byteLength<=this.budget){
        while(this.bytes+data.byteLength>this.budget&&this.cache.size){const key=this.cache.keys().next().value!;this.bytes-=this.cache.get(key)!.byteLength;this.cache.delete(key);}
        this.cache.set(path,data);this.bytes+=data.byteLength;
      }
      return data;
    })();
    this.pending.set(path,request);
    try{return await request;}finally{if(this.pending.get(path)===request)this.pending.delete(path);}
  }
  private decodeLighting(bytes: ArrayBuffer,path:string) {
      let parsed=this.decoded.get(path);
      if(parsed){this.stats.decodedHits++;this.decoded.delete(path);this.decoded.set(path,parsed);}
      else{
        this.stats.decodes++;
        parsed=new EXRLoader().setDataType(T.HalfFloatType).parse(bytes);
        if(!parsed.data)throw new Error('Lighting EXR has no pixel data.');
        const size=parsed.data.byteLength,budget=128*1024*1024;
        if(size<=budget){
          while(this.decodedBytes+size>budget&&this.decoded.size){const key=this.decoded.keys().next().value!;this.decodedBytes-=this.decoded.get(key)!.data!.byteLength;this.decoded.delete(key);}
          this.decoded.set(path,parsed);this.decodedBytes+=size;
        }
      }
      const texture = new T.DataTexture(
        parsed.data,
        parsed.width,
        parsed.height,
        parsed.format,
        parsed.type,
      );
      texture.colorSpace = T.LinearSRGBColorSpace;
      texture.minFilter = T.LinearFilter;
      texture.magFilter = T.LinearFilter;
      texture.needsUpdate = true;
      return texture;
  }
  /** Source scrubbing never fetches geometry, topology, seeds or paint buffers. */
  async sourceLighting(resolution:number[],frame:SequenceFrame) {
    const path=frame.originalLighting??frame.lighting;
    const bytes=await this.get(path);
    validateLightingHeader(bytes,resolution);
    return this.decodeLighting(bytes,path);
  }
  async frame(shot: Sequence, frame: SequenceFrame, signal?:AbortSignal) {
    signal?.throwIfAborted();
    const [
      geometry,
      image,
      occluder,
      pigment,
      seedIds,
      topologyBytes,
      transmission,
    ] = await Promise.all([
      this.get(frame.geometry),
      this.get(frame.originalLighting ?? frame.lighting),
      shot.colorOccluderMesh
        ? this.get(shot.colorOccluderMesh)
        : Promise.resolve(null),
      frame.pigmentLighting
        ? this.get(frame.pigmentLighting)
        : Promise.resolve(null),
      frame.seedTriangles
        ? this.get(frame.seedTriangles)
        : Promise.resolve(null),
      frame.sourceTopology
        ? this.get(frame.sourceTopology)
        : Promise.resolve(null),
      frame.transmissionLighting
        ? this.get(frame.transmissionLighting)
        : Promise.resolve(null),
    ]);
    signal?.throwIfAborted();
    const topology = topologyBytes ? parseSourceTopology(topologyBytes) : null;
    const data = validateFrameGeometry(frame, geometry);
    validateLightingHeader(image, shot.resolution);
    if (pigment) validateLightingHeader(pigment, shot.resolution);
    if (transmission) validateLightingHeader(transmission, shot.resolution);
    if (seedIds && seedIds.byteLength !== (data.length / 18) * 4)
      throw new Error("Invalid source triangle ordinals.");
    if (occluder) {
      if (occluder.byteLength % 36)
        throw new Error("Invalid pigment occluder triangles.");
      for (const v of new Float32Array(occluder))
        if (!Number.isFinite(v))
          throw new Error("Non-finite pigment occluder geometry.");
    }
    const lighting = this.decodeLighting(image,frame.originalLighting??frame.lighting);
    let pigmentLighting: T.DataTexture | null = null;
    let transmissionLighting: T.DataTexture | null = null;
    try {
      pigmentLighting = pigment ? this.decodeLighting(pigment,frame.pigmentLighting!) : null;
      transmissionLighting = transmission ? this.decodeLighting(transmission,frame.transmissionLighting!) : null;
    } catch (e) {
      lighting.dispose();
      pigmentLighting?.dispose();
      throw e;
    }
    return {
      data,
      lighting,
      pigmentLighting,
      transmissionLighting,
      topology,
      seedTriangles: seedIds ? new Uint32Array(seedIds) : null,
      occluder: occluder ? new Float32Array(occluder) : null,
    };
  }
  clear() {
    this.epoch++;this.pending.clear();this.decoded.clear();this.decodedBytes=0;
    this.cache.clear();
    this.bytes = 0;
  }
  get byteLength() {
    return this.bytes;
  }
  get decodedByteLength(){return this.decodedBytes;}
}

/** A new seek replaces pending work. Stale loads never replace the visible pose. */
export class LatestFrame<T, R> {
  private revision = 0;
  private pending: {
    value: T;
    revision: number;
    resolve: (v: boolean) => void;
    reject: (e: unknown) => void;
  } | null = null;
  private running = false;
  private load: (v: T) => Promise<R>;
  private commit: (r: R, v: T) => void;
  private discard: (r: R) => void;
  constructor(
    load: (v: T) => Promise<R>,
    commit: (r: R, v: T) => void,
    discard: (r: R) => void = () => {},
  ) {
    this.load = load;
    this.commit = commit;
    this.discard = discard;
  }
  request(value: T) {
    const revision = ++this.revision;
    this.pending?.resolve(false);
    return new Promise<boolean>((resolve, reject) => {
      this.pending = { value, revision, resolve, reject };
      void this.drain();
    });
  }
  invalidate() {
    this.revision++;
    this.pending?.resolve(false);
    this.pending = null;
  }
  private async drain() {
    if (this.running) return;
    this.running = true;
    try {
      while (this.pending) {
        const task = this.pending;
        this.pending = null;
        try {
          const result = await this.load(task.value);
          if (task.revision === this.revision) {
            this.commit(result, task.value);
            task.resolve(true);
          } else {
            this.discard(result);
            task.resolve(false);
          }
        } catch (e) {
          if (task.revision === this.revision) task.reject(e);
          else task.resolve(false);
        }
      }
    } finally {
      this.running = false;
    }
  }
}
