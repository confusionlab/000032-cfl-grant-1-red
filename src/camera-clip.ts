import type { Preset } from "./model";
import type { ProjectSync } from "./project-sync";

type Point = { markId: string; editRange: number[]; fps: number };
type ClipState = {
  id?: string;
  phase: string;
  message?: string;
  done?: number;
  total?: number;
  range?: number[];
  outputName?: string;
};
/** PC owns the job; changing points or closing this tab cannot interrupt it. */
export function installCameraClipExport(hooks: {
  point: () => Point | null;
  preset: () => Preset;
  flush: () => void;
  project: ProjectSync;
}) {
  document
    .querySelector(".header-actions")!
    .insertAdjacentHTML(
      "beforeend",
      '<button id="export-camera-clip" title="Export every frame of this camera point, using the last imported Blender snapshot">Export camera clip</button><button id="cancel-camera-clip" class="hidden">Cancel clip</button><a id="camera-clip-download" class="primary hidden" download>Download camera clip</a>',
    );
  document
    .querySelector(".workbench")!
    .insertAdjacentHTML(
      "afterbegin",
      '<div id="camera-clip-status" class="hidden" role="status" aria-live="polite"></div>',
    );
  const button = document.querySelector<HTMLButtonElement>(
      "#export-camera-clip",
    )!,
    cancel = document.querySelector<HTMLButtonElement>("#cancel-camera-clip")!,
    link = document.querySelector<HTMLAnchorElement>("#camera-clip-download")!,
    label = document.querySelector<HTMLElement>("#camera-clip-status")!;
  let state: ClipState = { phase: "idle" },
    starting = false,
    timer: number | undefined,
    pollRevision = 0,
    requestError = false;
  const running = () =>
    starting || ["starting", "rendering", "encoding"].includes(state.phase);
  function sync() {
    const point = hooks.point();
    button.disabled = running() || !point || state.phase === "unavailable";
    button.title = point
      ? `Export frames ${point.editRange.join("–")} inclusive · ${point.fps} fps · 4K · 3 samples · last imported Blender snapshot`
      : "Select a camera point in 00_EDIT";
    cancel.classList.toggle("hidden", !running());
    cancel.disabled = starting || !state.id;
  }
  function show(value: ClipState) {
    state = value;
    sync();
    label.classList.toggle("hidden", value.phase === "idle");
    label.textContent =
      (value.range ? `Camera clip · frames ${value.range.join("–")} · ` : "") +
      (value.message ?? "");
    label.dataset.phase = value.phase;
    label.dataset.done = String(value.done ?? 0);
    label.dataset.total = String(value.total ?? 0);
    link.classList.toggle("hidden", value.phase !== "complete");
    if (value.phase === "complete" && value.id) {
      link.href = `/api/camera-clips/${value.id}/download`;
      link.download = value.outputName ?? "CustomPaint_camera_4K.mp4";
    }
  }
  async function request(route = "", body?: unknown) {
    const response = await fetch(
      "/api/camera-clips" + route,
      body === undefined
        ? { cache: "no-store" }
        : {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-Custom-Paint-Request": "1",
            },
            body: JSON.stringify(body),
          },
    );
    const value = await response.json();
    if (!response.ok)
      throw Error(value.error ?? "Camera clip export unavailable.");
    return value as ClipState;
  }
  async function poll() {
    window.clearTimeout(timer);
    const revision = pollRevision;
    try {
      if (!starting) {
        const value = await request();
        if (
          revision === pollRevision &&
          !starting &&
          (!requestError ||
            ["starting", "rendering", "encoding"].includes(value.phase))
        ) {
          requestError = false;
          show(value);
        }
      }
    } catch (error) {
      label.classList.remove("hidden");
      label.textContent = String((error as Error).message);
    }
    // Shared PC job status follows exports started from any device, and survives reload.
    timer = window.setTimeout(() => void poll(), running() ? 750 : 4000);
  }
  button.onclick = async () => {
    if (running()) return;
    const point = hooks.point();
    if (!point) return;
    starting = true;
    requestError = false;
    pollRevision++;
    sync();
    label.classList.remove("hidden");
    label.textContent = "Saving settings and starting camera clip…";
    link.classList.add("hidden");
    try {
      hooks.flush();
      const preset = hooks.preset();
      await hooks.project.flush();
      if (!hooks.project.connected || hooks.project.dirty)
        throw Error(
          "Save the current paint settings to Drive before exporting.",
        );
      show(
        await request("", {
          markId: point.markId,
          editRange: point.editRange,
          preset,
          includeAudio: true,
        }),
      );
    } catch (error) {
      requestError = true;
      show({ phase: "error", message: String((error as Error).message) });
    } finally {
      starting = false;
      sync();
      void poll();
    }
  };
  cancel.onclick = async () => {
    if (!state.id) return;
    cancel.disabled = true;
    try {
      await request("/" + state.id + "/cancel", {});
      label.textContent = "Stopping camera clip export…";
    } catch (error) {
      label.textContent = String((error as Error).message);
    } finally {
      sync();
    }
  };
  // Selection can change by grid click, keyboard, timeline, or a remote preference.
  const selectionTimer = window.setInterval(sync, 250);
  void poll();
  window.addEventListener(
    "pagehide",
    () => {
      window.clearTimeout(timer);
      window.clearInterval(selectionTimer);
    },
    { once: true },
  );
}
