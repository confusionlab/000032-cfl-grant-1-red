import * as T from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";
import { PaintEngine } from "../engine";
import { waitForGpu } from "../tasks";
import { restorePaintColors } from "./paintSnapshot";
import type {
  PaintPreviewRequest,
  PaintPreviewMessage,
} from "./paintPreviewTypes";

let engine: PaintEngine | undefined;
let sourceKey: string | undefined,
  activeId = 0,
  cancelled = false;
let finished:
  | {
      sourceKey: string;
      time: number;
      width: number;
      settings: string;
      shadows: boolean;
    }
  | undefined;
const send = (message: PaintPreviewMessage, transfer: Transferable[] = []) =>
  postMessage(message, { transfer });
onmessage = async ({
  data: request,
}: MessageEvent<PaintPreviewRequest | { type: "cancel"; id: number }>) => {
  if ("type" in request && request.type === "cancel") {
    if (request.id === activeId) cancelled = true;
    return;
  }
  if (!("sourceKey" in request)) return;
  activeId = request.id;
  cancelled = false;
  let reported = 0;
  const progress = (fraction: number) => {
    reported = Math.max(reported, fraction);
    send({ id: request.id, type: "progress", fraction: reported });
  };
  try {
    progress(0);
    if (!engine) {
      const canvas = new OffscreenCanvas(
        request.width,
        Math.round(
          (request.width * request.shot.resolution[1]) /
            request.shot.resolution[0],
        ),
      );
      engine = new PaintEngine(
        canvas as unknown as HTMLCanvasElement,
        request.shot,
      );
      engine.renderQuality = false;
      engine.interactivePreview = true;
      await engine.loadLive(() => progress(0.05));
    }
    progress(0.1);
    engine.previewCancelled = () => cancelled;
    engine.previewYieldDelay =
      request.parameters && sourceKey === request.sourceKey ? 0 : 4;
    if (sourceKey !== request.sourceKey) {
      if (!request.scene || !request.colors || !request.roles)
        throw new Error("Paint scene snapshot is missing");
      const scene = await new T.ObjectLoader().parseAsync(request.scene);
      restorePaintColors(scene, request.colors);
      engine.gltf?.scene.traverse((node) => {
        (node as T.Light & { shadow?: T.LightShadow }).shadow?.dispose();
      });
      engine.setGltf({ scene, animations: [] } as unknown as GLTF, true);
      engine.scene.background = (scene as T.Scene).background;
      const roles = new Map(request.roles);
      for (const mesh of engine.roleMap.keys())
        engine.roleMap.set(mesh, roles.get(mesh.uuid) ?? 1);
      engine.setLiveFrame(
        request.time,
        request.camera,
        request.shot.resolution,
      );
      sourceKey = request.sourceKey;
      finished = undefined;
    }
    send({ id: request.id, type: "source", sourceKey: request.sourceKey });
    engine.shot.resolution = [...request.shot.resolution];
    engine.shot.fps = request.shot.fps;
    engine.setPaintTime(request.time, request.shot.fps);
    for (const [name, settings] of request.settings)
      engine.updateLayer(name, settings);
    engine.updatePost(request.shot.post);
    engine.renderer.shadowMap.enabled = request.shadows;
    engine.renderer.shadowMap.type = T.PCFShadowMap;
    engine.setMode("paint");
    engine.onPreparationProgress = progress;
    const settings = JSON.stringify(request.settings);
    if (
      finished?.sourceKey === sourceKey &&
      finished.time === request.time &&
      finished.width === request.width &&
      finished.settings === settings &&
      finished.shadows === request.shadows
    )
      engine.renderInteractivePost();
    else {
      finished = undefined;
      await engine.renderInteractivePreview(request.width);
    }
    await waitForGpu(engine.renderer.getContext() as WebGL2RenderingContext);
    if (cancelled)
      throw new DOMException("Paint update superseded", "AbortError");
    if (engine.renderer.getContext().isContextLost())
      throw new Error("Paint preview graphics context was lost");
    // Present directly with bitmaprenderer, avoiding a 4K texture upload and
    // framebuffer copy on the editor's UI thread.
    const bitmap = await createImageBitmap(
      engine.canvas as unknown as OffscreenCanvas,
      {
        imageOrientation: "none",
        colorSpaceConversion: "none",
        premultiplyAlpha: "none",
      },
    );
    if (cancelled) {
      bitmap.close();
      throw new DOMException("Paint update superseded", "AbortError");
    }
    finished = {
      sourceKey: request.sourceKey,
      time: request.time,
      width: request.width,
      settings,
      shadows: request.shadows,
    };
    send(
      {
        id: request.id,
        type: "ready",
        bitmap,
        stats: {
          sourceRevision: engine.nativeSeedRevision,
          seeds: engine.layers.map((layer) => ({
            layer: layer.description.name,
            texture: layer.seeds.uuid,
            count: layer.count,
          })),
        },
      },
      [bitmap],
    );
  } catch (error) {
    if (
      cancelled ||
      (error instanceof DOMException && error.name === "AbortError")
    ) {
      send({ id: request.id, type: "cancelled" });
      return;
    }
    send({
      id: request.id,
      type: "error",
      error: error instanceof Error ? error.message : String(error),
    });
  }
};
