import type {
  PaintPreviewRequest,
  PaintPreviewMessage,
  PaintPreviewStats,
} from "./paintPreviewTypes";

/** Navigation can terminate stale work immediately; parameter edits preserve
 * the worker's evaluated scene and cancel large previews cooperatively. */
export class PaintPreview {
  private worker: Worker | null = null;
  private serial = 0;
  private sourceKey: string | null = null;
  stats?: PaintPreviewStats;
  private active: {
    id: number;
    resolve: (bitmap: ImageBitmap | null) => void;
    reject: (error: Error) => void;
    progress: (fraction: number) => void;
    ignored: boolean;
    done: Promise<void>;
    finish: () => void;
    width: number;
  } | null = null;
  private createWorker: () => Worker;
  constructor(
    createWorker = () =>
      new Worker(new URL("./paintPreview.worker.ts", import.meta.url), {
        type: "module",
      }),
  ) {
    this.createWorker = createWorker;
  }
  get busy() {
    return this.active !== null;
  }
  get width() {
    return this.active?.width ?? 0;
  }
  hasSource(key: string) {
    return !!this.worker && this.sourceKey === key;
  }
  waitForIdle() {
    return this.active?.done ?? Promise.resolve();
  }
  supersede() {
    if (!this.active || this.active.ignored) return;
    this.active.ignored = true;
    this.worker?.postMessage({ type: "cancel", id: this.active.id });
  }
  cancel() {
    if (!this.active) return;
    const active = this.active;
    this.active = null;
    this.worker?.terminate();
    this.worker = null;
    this.sourceKey = null;
    active.resolve(null);
    active.finish();
  }
  dispose() {
    this.cancel();
    this.worker?.terminate();
    this.worker = null;
    this.sourceKey = null;
  }
  render(
    request: Omit<PaintPreviewRequest, "id">,
    progress: (fraction: number) => void,
    transfer: Transferable[] = [],
  ) {
    this.cancel();
    const worker = (this.worker ??= this.createWorker());
    const id = ++this.serial;
    return new Promise<ImageBitmap | null>((resolve, reject) => {
      let finish!: () => void;
      const done = new Promise<void>((settled) => {
        finish = settled;
      });
      this.active = {
        id,
        resolve,
        reject,
        progress,
        ignored: false,
        done,
        finish,
        width: request.width,
      };
      worker.onmessage = ({ data }: MessageEvent<PaintPreviewMessage>) => {
        if (data.id !== this.active?.id) {
          if (data.type === "ready") data.bitmap.close();
          return;
        }
        if (data.type === "source") {
          this.sourceKey = data.sourceKey;
          return;
        }
        if (data.type === "progress") {
          if (!this.active.ignored)
            progress(Math.max(0, Math.min(0.99, data.fraction)));
          return;
        }
        const ignored = this.active.ignored;
        this.active = null;
        finish();
        if (data.type === "cancelled") resolve(null);
        else if (data.type === "ready") {
          this.stats = data.stats;
          if (ignored) {
            data.bitmap.close();
            resolve(null);
          } else resolve(data.bitmap);
        } else {
          this.worker?.terminate();
          this.worker = null;
          this.sourceKey = null;
          reject(new Error(data.error));
        }
      };
      worker.onerror = (event) => {
        if (this.active?.id !== id) return;
        this.active = null;
        worker.terminate();
        this.worker = null;
        this.sourceKey = null;
        finish();
        reject(new Error(event.message || "Paint preview worker failed"));
      };
      try {
        worker.postMessage({ ...request, id }, transfer);
      } catch (error) {
        this.active = null;
        worker.terminate();
        this.worker = null;
        this.sourceKey = null;
        finish();
        reject(error);
      }
    });
  }
}
