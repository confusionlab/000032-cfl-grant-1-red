/** Bounded raster cache. Pixels always come from PaintEngine, never a reference. */
export class PaintPreviewCache {
  private memory = new Map<string, Blob>();
  private bytes = 0;
  private pending = new Map<string, Promise<Blob>>();
  private database: Promise<IDBDatabase | null> | undefined;
  readonly stats = { memoryHits: 0, diskHits: 0, renders: 0 };
  readonly memoryBudget: number;
  readonly diskBudget: number;
  readonly maxEntries: number;
  constructor(
    memoryBudget = 64 * 1024 * 1024,
    diskBudget = 512 * 1024 * 1024,
    maxEntries = 192,
  ) {
    this.memoryBudget = memoryBudget;
    this.diskBudget = diskBudget;
    this.maxEntries = maxEntries;
  }
  private db() {
    return (this.database ??= new Promise<IDBDatabase | null>((resolve) => {
      if (typeof indexedDB === "undefined") {
        resolve(null);
        return;
      }
      try {
        const request = indexedDB.open("custom-paint-camera-previews", 1);
        request.onupgradeneeded = () => {
          const store = request.result.createObjectStore("previews", {
            keyPath: "key",
          });
          store.createIndex("touched", "touched");
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => resolve(null);
        request.onblocked = () => resolve(null);
      } catch {
        resolve(null);
      }
    }));
  }
  private remember(key: string, blob: Blob) {
    const old = this.memory.get(key);
    if (old) this.bytes -= old.size;
    this.memory.delete(key);
    if (blob.size > this.memoryBudget) return;
    while (this.bytes + blob.size > this.memoryBudget && this.memory.size) {
      const first = this.memory.keys().next().value!;
      this.bytes -= this.memory.get(first)!.size;
      this.memory.delete(first);
    }
    this.memory.set(key, blob);
    this.bytes += blob.size;
  }
  async get(key: string): Promise<Blob | undefined> {
    const memory = this.memory.get(key);
    if (memory) {
      this.memory.delete(key);
      this.memory.set(key, memory);
      this.stats.memoryHits++;
      return memory;
    }
    const db = await this.db();
    if (!db) return;
    const blob = await new Promise<Blob | undefined>((resolve) => {
      try {
        const tx = db.transaction("previews", "readwrite"),
          store = tx.objectStore("previews"),
          req = store.get(key);
        let found: Blob | undefined;
        req.onsuccess = () => {
          if (req.result) {
            found = req.result.blob;
            store.put({ ...req.result, touched: Date.now() });
          }
        };
        tx.oncomplete = () => resolve(found);
        tx.onerror = () => resolve(undefined);
        tx.onabort = () => resolve(undefined);
      } catch {
        resolve(undefined);
      }
    });
    if (blob) {
      this.remember(key, blob);
      this.stats.diskHits++;
    }
    return blob;
  }
  async put(key: string, blob: Blob) {
    this.remember(key, blob);
    if (blob.size > this.diskBudget) return;
    const db = await this.db();
    if (!db) return;
    await new Promise<void>((resolve) => {
      try {
        const tx = db.transaction("previews", "readwrite"),
          store = tx.objectStore("previews");
        store.put({ key, blob, size: blob.size, touched: Date.now() });
        const records: { key: IDBValidKey; size: number }[] = [];
        let bytes = 0;
        const cursor = store.index("touched").openCursor();
        cursor.onsuccess = () => {
          const c = cursor.result;
          if (c) {
            records.push({ key: c.primaryKey, size: c.value.size });
            bytes += c.value.size;
            c.continue();
          } else {
            while (
              records.length &&
              (bytes > this.diskBudget || records.length > this.maxEntries)
            ) {
              const old = records.shift()!;
              bytes -= old.size;
              store.delete(old.key);
            }
          }
        };
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
        tx.onabort = () => resolve();
      } catch {
        resolve();
      }
    });
  }
  async resolve(key: string, render: () => Promise<Blob>): Promise<Blob> {
    const running = this.pending.get(key);
    if (running) return running;
    const operation = (async () => {
      const cached = await this.get(key);
      if (cached) return cached;
      this.stats.renders++;
      const blob = await render();
      await this.put(key, blob);
      return blob;
    })();
    this.pending.set(key, operation);
    try {
      return await operation;
    } finally {
      this.pending.delete(key);
    }
  }
  get byteLength() {
    return this.bytes;
  }
  clearMemory() {
    this.memory.clear();
    this.bytes = 0;
  }
}

export async function previewKey(value: unknown) {
  const { stableStringify } = await import("./camera-marks.ts");
  const encoded = new TextEncoder().encode(stableStringify(value));
  // SubtleCrypto is available on localhost/HTTPS. Keep local-only HTTP tailnet
  // previews usable too; the full stable key avoids fallback hash collisions.
  if (!globalThis.crypto?.subtle)
    return "paint-grid/1:" + new TextDecoder().decode(encoded);
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", encoded));
  return (
    "paint-grid/1:" +
    Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
  );
}
