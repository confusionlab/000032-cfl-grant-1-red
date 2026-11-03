import { parseCameraStyles, type CameraStyle } from "./camera-styles.ts";
import { parsePreset, type Preset, type Control } from "./model.ts";
import {STUDIO_RENDER_WIDTH} from './render-policy.ts';

export interface ProjectRecord {
  version: number;
  value: unknown;
  updatedAt: string;
}
export interface ProjectSnapshot {
  schema: "custom-paint-project-state/1";
  revision: number;
  updatedAt: string | null;
  records: Record<string, ProjectRecord>;
}
export interface ProjectOperation {
  key: string;
  expectedVersion: number;
  value: unknown;
}
export interface CameraLayout {
  view: "grid" | "timeline";
  columns: number;
}
export interface StudioPreferences {
  activeLayer: string;
  scope: string;
  quality: number;
  density: "render" | "viewport";
  view: "paint" | "source" | "compare";
  input?:'plate'|'gltf'|'sequence';
  resolutionDefault?:'4k/1';
}
export interface CameraSelection {
  library: string;
  scene: string;
  markId?: string;
  cameraId?: string;
  index: number;
}
export const emptyProject = (): ProjectSnapshot => ({
  schema: "custom-paint-project-state/1",
  revision: 0,
  updatedAt: null,
  records: {},
});

export function validateProjectValue(
  key: string,
  value: unknown,
  controls: Control[],
  layers: string[],
): unknown {
  if (
    typeof key !== "string" ||
    key.length > 1024 ||
    !/^(camera\/(?:camera|mark)-[a-f0-9]{20}|profile\/[-A-Za-z0-9_%().]+|ui\/(layout|studio|selection)|recovery\/[a-f0-9-]{36})$/.test(
      key,
    )
  )
    throw new Error("Unknown project record.");
  if (value === null) return null;
  if (key.startsWith("camera/")) {
    const id = key.slice(7),
      entry = value as CameraStyle;
    const accepted = parseCameraStyles({ [id]: entry }, controls, layers)[id];
    if (id !== accepted.mark.markId && id !== accepted.mark.cameraId)
      throw new Error("Camera record ID does not match its content.");
    return accepted;
  }
  if (key.startsWith("profile/")) return parsePreset(value, controls, layers);
  if (key === "ui/layout") {
    const p = value as CameraLayout;
    if (
      !p ||
      !["grid", "timeline"].includes(p.view) ||
      !Number.isInteger(p.columns) ||
      p.columns < 1 ||
      p.columns > 6
    )
      throw new Error("Invalid grid preferences.");
    return { view: p.view, columns: p.columns };
  }
  if (key === "ui/studio") {
    const p = value as StudioPreferences;
    if (
      !p ||
      !layers.includes(p.activeLayer) ||
      !["LAYER", "SCENE", "GLOBAL", "POST"].includes(p.scope) ||
      ![1280, 1920, 2560, 4096].includes(p.quality) ||
      !["render", "viewport"].includes(p.density) ||
      !["paint", "source", "compare"].includes(p.view) || p.input!==undefined&&!['plate','gltf','sequence'].includes(p.input)
    )
      throw new Error("Invalid Studio preferences.");
    return {
      activeLayer: p.activeLayer,
      scope: p.scope,
      // Accept older clients' preferences without restoring reduced previews.
      quality: STUDIO_RENDER_WIDTH,
      density: 'render',
      view: p.view,
      input:p.input??'sequence',
      ...(p.resolutionDefault==='4k/1'?{resolutionDefault:p.resolutionDefault}:{}),
    };
  }
  if (key === "ui/selection") {
    const p = value as CameraSelection;
    if (
      !p ||
      !["simple", "original"].includes(p.library) ||
      typeof p.scene !== "string" ||
      !/^[-A-Za-z0-9_]{1,64}$/.test(p.scene) ||
      !Number.isInteger(p.index) ||
      p.index < 0 ||
      p.index > 100000 ||
      (p.markId !== undefined && !/^mark-[a-f0-9]{20}$/.test(p.markId)) ||
      (p.cameraId !== undefined && !/^camera-[a-f0-9]{20}$/.test(p.cameraId))
    )
      throw new Error("Invalid camera selection.");
    return {
      library: p.library,
      scene: p.scene,
      index: p.index,
      ...(p.markId ? { markId: p.markId } : {}),
      ...(p.cameraId ? { cameraId: p.cameraId } : {}),
    };
  }
  const recovery = value as { schema: string; origin: string; marks: unknown };
  if (
    !recovery ||
    recovery.schema !== "custom-paint-browser-recovery/1" ||
    typeof recovery.origin !== "string" ||
    recovery.origin.length > 512
  )
    throw new Error("Invalid browser recovery.");
  return {
    schema: recovery.schema,
    origin: recovery.origin,
    marks: parseCameraStyles(recovery.marks, controls, layers),
  };
}

export function validateProjectSnapshot(
  value: unknown,
  controls: Control[],
  layers: string[],
): ProjectSnapshot {
  const p = value as ProjectSnapshot;
  if (
    !p ||
    p.schema !== "custom-paint-project-state/1" ||
    !Number.isSafeInteger(p.revision) ||
    p.revision < 0 ||
    !p.records ||
    typeof p.records !== "object" ||
    Array.isArray(p.records) ||
    Object.keys(p.records).length > 4096
  )
    throw new Error("Invalid project state file.");
  const records: Record<string, ProjectRecord> = {};
  for (const [key, entry] of Object.entries(p.records)) {
    if (
      !entry ||
      !Number.isSafeInteger(entry.version) ||
      entry.version < 1 ||
      entry.version > p.revision ||
      typeof entry.updatedAt !== "string"
    )
      throw new Error("Invalid project record version.");
    records[key] = {
      version: entry.version,
      updatedAt: entry.updatedAt,
      value: validateProjectValue(key, entry.value, controls, layers),
    };
  }
  return { ...p, records };
}

export function cameraRecords(
  snapshot: ProjectSnapshot,
): Record<string, CameraStyle> {
  return Object.fromEntries(
    Object.entries(snapshot.records)
      .filter(([key, r]) => key.startsWith("camera/") && r.value !== null)
      .map(([key, r]) => [key.slice(7), r.value as CameraStyle]),
  );
}
export const profileKey = (source: string) =>
  "profile/" +
  encodeURIComponent(source).replace(
    /[!'*~]/g,
    (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase(),
  );
export type { Preset };
