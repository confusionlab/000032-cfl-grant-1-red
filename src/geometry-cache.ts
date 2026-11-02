import { stableStringify } from "./camera-marks.ts";
import { number as num, flag, type Settings } from "./model.ts";
import {
  geometryVersion,
  seedKey,
  unpackBase,
  unpackSeeds,
  type GeometryInput,
  type PreparedGeometry,
  type SeedRequest,
} from "./geometry-data.ts";

const digest = async (bytes: Uint8Array) =>
  Array.from(
    new Uint8Array(
      await crypto.subtle.digest("SHA-256", bytes as Uint8Array<ArrayBuffer>),
    ),
    (b) => b.toString(16).padStart(2, "0"),
  ).join("");
const hashes = new WeakMap<ArrayBufferLike, Map<string, Promise<string>>>();
export function arrayHash(array: ArrayBufferView) {
  let map = hashes.get(array.buffer);
  if (!map) {
    map = new Map();
    hashes.set(array.buffer, map);
  }
  const key = array.byteOffset + "/" + array.byteLength;
  let hash = map.get(key);
  if (!hash) {
    hash = digest(
      new Uint8Array(array.buffer, array.byteOffset, array.byteLength),
    );
    map.set(key, hash);
  }
  return hash;
}
export async function geometryIdentity(input: GeometryInput) {
  const arrays = [
    input.data,
    input.triangles,
    ...input.topology.flatMap((t) => [
      t.vertices,
      t.edges,
      t.crease,
      t.seams,
      t.back,
      t.offsets,
      t.loops,
    ]),
  ];
  const content = await Promise.all(arrays.map(arrayHash));
  return digest(
    new TextEncoder().encode(
      stableStringify({
        version: geometryVersion,
        content,
        layers: input.topology.map((t) => t.layer),
        camera: input.frame.camera,
        parts: input.frame.parts,
        resolution: input.resolution,
      }),
    ),
  );
}
export const artifactKey = (value: unknown) =>
  digest(new TextEncoder().encode(stableStringify(value)));
export function geometrySeedRequests(
  settings: { role: number; settings: Settings }[],
  renderQuality: boolean,
  timeFrame: number,
): SeedRequest[] {
  const result = new Map<string, SeedRequest>();
  for (const { role, settings: s } of settings) {
    if (!flag(s, "Original Demo")) continue;
    const random = flag(s, "Random Seed Per Frame"),
      request = {
        group: role === 2 ? 2 : 1,
        density: num(
          s,
          renderQuality ? "Render Density" : "Viewport Density",
          12,
        ),
        threshold: num(s, "Density Threshold", 0.5),
        seed: num(s, "Seed") + (random ? timeFrame : 0) + (random ? 2 : 4),
      };
    result.set(seedKey(request), request);
  }
  return [...result.values()];
}

/** Shared PC artifacts plus bounded per-tab memory. Authored presets are never stored here. */
export class GeometryCache {
  readonly stats = {
    memoryHits: 0,
    pcHits: 0,
    baseCalculations: 0,
    seedCalculations: 0,
    pathCalculations: 0,
    writes: 0,
    writeFailures: 0,
  };
  private memory = new Map<string, ArrayBuffer>();
  private bytes = 0;
  private pending = new Map<string, Promise<ArrayBuffer>>();
  private worker?: Worker;
  private next = 0;
  private jobs = new Map<
    number,
    { resolve: (b: ArrayBuffer) => void; reject: (e: Error) => void }
  >();
  private endpoint: string;
  private memoryBudget: number;
  constructor(
    endpoint = "/api/geometry-cache/",
    memoryBudget = 64 * 1024 * 1024,
  ) {
    this.endpoint = endpoint;
    this.memoryBudget = memoryBudget;
  }
  private remember(key: string, buffer: ArrayBuffer) {
    const old = this.memory.get(key);
    if (old) this.bytes -= old.byteLength;
    this.memory.delete(key);
    if (buffer.byteLength > this.memoryBudget) return;
    while (
      this.bytes + buffer.byteLength > this.memoryBudget &&
      this.memory.size
    ) {
      const first = this.memory.keys().next().value!;
      this.bytes -= this.memory.get(first)!.byteLength;
      this.memory.delete(first);
    }
    this.memory.set(key, buffer);
    this.bytes += buffer.byteLength;
  }
  async getArtifact(
    key: string,
    validate: (b: ArrayBuffer) => unknown,
  ): Promise<ArrayBuffer | undefined> {
    const memory = this.memory.get(key);
    if (memory) {
      this.stats.memoryHits++;
      this.remember(key, memory);
      return memory;
    }
    try {
      const response = await fetch(this.endpoint + key, { cache: "no-store" });
      if (response.ok) {
        const buffer = await response.arrayBuffer();
        validate(buffer);
        this.stats.pcHits++;
        this.remember(key, buffer);
        return buffer;
      }
    } catch {
      /* rebuild unavailable/corrupt derived data */
    }
  }
  async putArtifact(key: string, buffer: ArrayBuffer) {
    this.remember(key, buffer);
    try {
      const response = await fetch(this.endpoint + key, {
        method: "PUT",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Custom-Paint-Request": "1",
        },
        body: buffer,
      });
      if (!response.ok) throw new Error("Cache save failed");
      this.stats.writes++;
    } catch {
      this.stats.writeFailures++;
    }
  }
  private calculate(
    input: GeometryInput,
    request?: SeedRequest,
    selection?: Uint8Array,
  ): Promise<ArrayBuffer> {
    if (typeof Worker === "undefined")
      return import("./geometry-data.ts").then((m) =>
        m.calculateGeometry(input, request, selection),
      );
    if (!this.worker) {
      this.worker = new Worker(
        new URL("./geometry-worker.ts", import.meta.url),
        { type: "module" },
      );
      this.worker.onmessage = ({ data }) => {
        const job = this.jobs.get(data.id);
        if (!job) return;
        this.jobs.delete(data.id);
        if (data.error) job.reject(new Error(data.error));
        else job.resolve(data.buffer);
      };
      this.worker.onerror = () => {
        for (const job of this.jobs.values())
          job.reject(new Error("Geometry calculation worker failed"));
        this.jobs.clear();
        this.worker?.terminate();
        this.worker = undefined;
      };
    }
    return new Promise((resolve, reject) => {
      const id = ++this.next;
      this.jobs.set(id, { resolve, reject });
      this.worker!.postMessage({ id, input, request, selection });
    });
  }
  private resolve(
    key: string,
    calculate: () => Promise<ArrayBuffer>,
    validate: (b: ArrayBuffer) => unknown,
  ): Promise<ArrayBuffer> {
    const pending = this.pending.get(key);
    if (pending) return pending;
    const operation = (async () => {
      const memory = this.memory.get(key);
      if (memory) {
        this.stats.memoryHits++;
        this.remember(key, memory);
        return memory;
      }
      try {
        const response = await fetch(this.endpoint + key, {
          cache: "no-store",
        });
        if (response.ok) {
          const buffer = await response.arrayBuffer();
          validate(buffer);
          this.stats.pcHits++;
          this.remember(key, buffer);
          return buffer;
        }
      } catch {
        /* unavailable or corrupt cache is rebuilt from real source */
      }
      const buffer = await calculate();
      validate(buffer);
      this.remember(key, buffer);
      try {
        const response = await fetch(this.endpoint + key, {
          method: "PUT",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Custom-Paint-Request": "1",
          },
          body: buffer,
        });
        if (!response.ok) throw new Error("PC geometry cache unavailable");
        this.stats.writes++;
      } catch {
        this.stats.writeFailures++;
      }
      return buffer;
    })();
    this.pending.set(key, operation);
    void operation.finally(() => this.pending.delete(key)).catch(() => {});
    return operation;
  }
  async prepare(
    input: GeometryInput,
    requests: SeedRequest[],
  ): Promise<PreparedGeometry> {
    const key = await geometryIdentity(input),
      base = await this.resolve(
        key,
        () => {
          this.stats.baseCalculations++;
          return this.calculate(input);
        },
        (b) => unpackBase(b, input.data.length / 6),
      );
    const result = unpackBase(base, input.data.length / 6);
    for (const request of new Map(
      requests.map((r) => [seedKey(r), r]),
    ).values()) {
      const id = seedKey(request),
        variant = await digest(
          new TextEncoder().encode(geometryVersion + "/" + key + "/" + id),
        );
      const buffer = await this.resolve(
        variant,
        () => {
          this.stats.seedCalculations++;
          return this.calculate(input, request, result.selection);
        },
        unpackSeeds,
      );
      result.seeds.set(id, unpackSeeds(buffer));
    }
    return result;
  }
  dispose() {
    this.worker?.terminate();
    this.worker = undefined;
    for (const job of this.jobs.values())
      job.reject(new Error("Geometry cache closed"));
    this.jobs.clear();
    this.memory.clear();
    this.bytes = 0;
  }
}
