import { stableStringify } from "./camera-marks.ts";
import {
  emptyProject,
  validateProjectSnapshot,
  validateProjectValue,
  type ProjectSnapshot,
  type ProjectOperation,
} from "./project-state.ts";
import type { Control } from "./model.ts";

export interface SaveStatus {
  phase: "loading" | "saved" | "saving" | "offline" | "conflict";
  path: string;
  pending: number;
  message?: string;
  conflicts: string[];
}
interface SyncOptions {
  controls: Control[];
  layers: string[];
  status: (s: SaveStatus) => void;
  changed: (state: ProjectSnapshot) => void;
  fetch?: typeof fetch;
  storage?: Storage;
}
const journalKey = "custom-paint-pc-recovery/1";
export class ProjectSync {
  private state = emptyProject();
  private pending = new Map<string, ProjectOperation>();
  private conflicts: string[] = [];
  private timer: number | undefined;
  private polling: number | undefined;
  private busy: Promise<void> | undefined;
  private etag: string | undefined;
  private online = false;
  private storagePath = "";
  private stopped = false;
  private message = "";
  private protectUnreadable = false;
  private options: SyncOptions;
  constructor(options: SyncOptions) {
    this.options = options;
  }
  private request = (...args: Parameters<typeof fetch>) =>
    (this.options.fetch ?? fetch)(...args);
  private get storage() {
    return this.options.storage ?? localStorage;
  }
  get connected() {
    return this.online;
  }
  get dirty() {
    return this.pending.size > 0;
  }
  get storageLocation() {
    return this.storagePath;
  }
  get isTestStore() {
    return this.testStore;
  }
  private testStore = false;
  get snapshot() {
    const result = structuredClone(this.state);
    for (const op of this.pending.values())
      result.records[op.key] = {
        version: op.expectedVersion,
        updatedAt: "",
        value: structuredClone(op.value),
      };
    return result;
  }
  get<T>(key: string): T | undefined {
    const value = this.pending.has(key)
      ? this.pending.get(key)!.value
      : this.state.records[key]?.value;
    return value == null ? undefined : (structuredClone(value) as T);
  }
  private notify() {
    this.options.status({
      phase: this.conflicts.length
        ? "conflict"
        : !this.online
          ? "offline"
          : this.pending.size
            ? "saving"
            : "saved",
      path: this.storagePath,
      pending: this.pending.size,
      message: this.message,
      conflicts: [...this.conflicts],
    });
  }
  private journal() {
    if (this.protectUnreadable) {
      this.message =
        "Prior browser recovery was retained. Keep this tab open until the PC save is confirmed.";
      return;
    }
    try {
      this.storage.setItem(
        journalKey,
        JSON.stringify({
          schema: journalKey,
          pending: [...this.pending.values()],
        }),
      );
    } catch {
      this.message =
        "Browser recovery is unavailable. Keep this tab open until Drive confirms the save.";
    }
  }
  set(key: string, value: unknown) {
    const accepted = validateProjectValue(
      key,
      value,
      this.options.controls,
      this.options.layers,
    );
    const previous = this.pending.get(key);
    if (
      stableStringify(
        previous ? previous.value : (this.state.records[key]?.value ?? null),
      ) === stableStringify(accepted)
    )
      return;
    this.pending.set(key, {
      key,
      value: structuredClone(accepted),
      expectedVersion:
        previous?.expectedVersion ?? this.state.records[key]?.version ?? 0,
    });
    this.journal();
    this.notify();
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.flush(), 600);
  }
  async open() {
    let raw: string | null = null;
    try {
      raw = this.storage.getItem(journalKey);
      if (raw) {
        const saved = JSON.parse(raw);
        if (
          saved?.schema !== journalKey ||
          !Array.isArray(saved.pending) ||
          saved.pending.length > 4096
        )
          throw new Error("Invalid recovery file");
        const accepted = new Map<string, ProjectOperation>();
        for (const op of saved.pending) {
          if (
            !Number.isSafeInteger(op.expectedVersion) ||
            op.expectedVersion < 0 ||
            accepted.has(op.key)
          )
            throw new Error("Invalid recovery version");
          accepted.set(op.key, {
            ...op,
            value: validateProjectValue(
              op.key,
              op.value,
              this.options.controls,
              this.options.layers,
            ),
          });
        }
        this.pending = accepted;
      }
    } catch {
      try {
        this.storage.setItem(
          journalKey + "/unreadable/" + Date.now(),
          raw ?? "",
        );
      } catch {
        this.protectUnreadable = true;
      }
      this.message = "An unreadable browser recovery copy was retained.";
    }
    await this.refresh();
    this.polling = window.setInterval(() => {
      if (!document.hidden && !this.busy) void this.refresh();
    }, 3000);
    window.addEventListener("pagehide", this.onPageHide);
    if (this.pending.size) void this.flush();
  }
  private accept(state: unknown) {
    const next = validateProjectSnapshot(
      state,
      this.options.controls,
      this.options.layers,
    );
    if (next.revision < this.state.revision) return;
    this.state = next;
    this.options.changed(this.snapshot);
  }
  async refresh() {
    const requestedRevision = this.state.revision;
    try {
      const response = await this.request("/api/project-state", {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
        headers: this.etag ? { "If-None-Match": this.etag } : {},
      });
      if (response.status === 304) {
        this.online = true;
        this.notify();
        return;
      }
      const data = await response.json();
      if (!response.ok)
        throw new Error(data.error ?? "PC storage is unavailable");
      if (data.state.revision < this.state.revision) {
        if (requestedRevision < this.state.revision) return;
        throw new Error(
          "The PC state moved backwards. Local recovery was retained; reload after checking the saved file.",
        );
      }
      this.storagePath = data.storage.path;
      this.testStore = data.storage.testStore;
      this.online = true;
      this.message = "";
      this.etag = response.headers.get("ETag") ?? undefined;
      this.accept(data.state);
      this.notify();
      if (this.pending.size && !this.conflicts.length) void this.flush();
    } catch (error) {
      this.online = false;
      this.message = String(error);
      this.notify();
    }
  }
  async flush(): Promise<void> {
    if (this.busy) return this.busy;
    if (this.stopped || !this.pending.size || this.conflicts.length) {
      this.notify();
      return;
    }
    this.busy = (async () => {
      while (this.pending.size && !this.conflicts.length && !this.stopped) {
        const operations = [...this.pending.values()]
          .slice(0, 128)
          .map((op) => structuredClone(op));
        try {
          const response = await this.request("/api/project-state", {
            method: "PATCH",
            signal: AbortSignal.timeout(15000),
            headers: {
              "Content-Type": "application/json",
              "X-Custom-Paint-Request": "1",
            },
            body: JSON.stringify({ operations }),
          });
          const data = await response.json();
          if (response.status === 409) {
            // Last-used UI preferences can follow the latest interaction. Paint
            // records remain revision-checked and require an explicit choice.
            const next = validateProjectSnapshot(
              data.state,
              this.options.controls,
              this.options.layers,
            );
            this.conflicts = data.conflicts.filter(
              (key: string) => !key.startsWith("ui/"),
            );
            for (const key of data.conflicts as string[])
              if (key.startsWith("ui/")) {
                const op = this.pending.get(key);
                if (op) op.expectedVersion = next.records[key]?.version ?? 0;
              }
            this.accept(next);
            this.online = true;
            this.message = this.conflicts.length ? data.error : "";
            this.journal();
            if (this.conflicts.length) break;
            continue;
          }
          if (!response.ok) throw new Error(data.error ?? "PC save failed");
          const next = validateProjectSnapshot(
            data.state,
            this.options.controls,
            this.options.layers,
          );
          for (const sent of operations) {
            const current = this.pending.get(sent.key);
            if (!current) continue;
            if (stableStringify(current.value) === stableStringify(sent.value))
              this.pending.delete(sent.key);
            else current.expectedVersion = next.records[sent.key]?.version ?? 0;
          }
          this.storagePath = data.storage.path;
          this.testStore = data.storage.testStore;
          this.online = true;
          this.message = "";
          this.etag = undefined;
          this.accept(next);
          this.journal();
          this.notify();
        } catch (error) {
          this.online = false;
          this.message = String(error);
          this.journal();
          break;
        }
      }
    })();
    try {
      await this.busy;
    } finally {
      this.busy = undefined;
      this.notify();
    }
  }
  async retry() {
    this.conflicts = [];
    await this.refresh();
    await this.flush();
  }
  async resolveConflict(keepDraft: boolean) {
    const keys = [...this.conflicts];
    if (!keys.length) return;
    for (const key of keys) {
      const op = this.pending.get(key);
      if (!op) continue;
      if (keepDraft) op.expectedVersion = this.state.records[key]?.version ?? 0;
      else this.pending.delete(key);
    }
    this.conflicts = [];
    this.message = "";
    this.journal();
    this.options.changed(this.snapshot);
    await this.flush();
    this.notify();
  }
  private onPageHide = () => {
    this.journal();
    // Fetch keepalive has a small payload limit. Larger pending banks remain in
    // the recovery journal and resume on the next visit instead of being lost.
    if (!this.busy && !this.conflicts.length && this.pending.size) {
      const body = JSON.stringify({
        operations: [...this.pending.values()].slice(0, 128),
      });
      if (new TextEncoder().encode(body).length < 60000)
        void this.request("/api/project-state", {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            "X-Custom-Paint-Request": "1",
          },
          body,
          keepalive: true,
        }).catch(() => {});
    }
  };
  close() {
    this.stopped = true;
    window.clearTimeout(this.timer);
    window.clearInterval(this.polling);
    window.removeEventListener("pagehide", this.onPageHide);
  }
}
