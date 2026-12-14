/** Bounded ownership of GPU or CPU resources. Reads keep recently used entries. */
export class ResourceCache<T> {
  private entries = new Map<string, { value: T; bytes: number }>();
  bytes = 0;
  readonly budget: number;
  readonly maxEntries: number;
  private dispose: (value: T) => void;
  constructor(budget: number, dispose: (value: T) => void, maxEntries = 12) {
    this.budget = budget;
    this.dispose = dispose;
    this.maxEntries = maxEntries;
  }
  get size() {
    return this.entries.size;
  }
  get(key: string) {
    const entry = this.entries.get(key);
    if (entry) {
      this.entries.delete(key);
      this.entries.set(key, entry);
    }
    return entry?.value;
  }
  set(key: string, value: T, bytes: number) {
    this.delete(key);
    if (bytes > this.budget) {
      this.dispose(value);
      return;
    }
    this.entries.set(key, { value, bytes });
    this.bytes += bytes;
    while (this.bytes > this.budget || this.size > this.maxEntries)
      this.delete(this.entries.keys().next().value!);
  }
  delete(key: string) {
    const entry = this.entries.get(key);
    if (!entry) return;
    this.entries.delete(key);
    this.bytes -= entry.bytes;
    this.dispose(entry.value);
  }
  clear() {
    for (const key of this.entries.keys()) this.delete(key);
  }
}
