import {
  cameraStyleId,
  matchingCameraEntries,
  stableStringify,
  validateConfiguration,
  type ParameterMark,
} from "./camera-marks.ts";
import { parsePreset, type Preset, type Control } from "./model.ts";

export const studioMarkStorage = "custom-paint-studio-marks/1";
export interface CameraStyle {
  mark: ParameterMark;
  preset: Preset;
}
export type CameraStyles = Record<string, CameraStyle>;
export function parseCameraStyles(
  value: unknown,
  controls: Control[],
  layers: string[],
): CameraStyles {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    Object.keys(value).length > 2048
  )
    throw new Error("Invalid camera style bank.");
  const result: CameraStyles = {};
  for (const [id, raw] of Object.entries(value)) {
    const entry = raw as CameraStyle,
      m = entry?.mark;
    if (
      !/^(mark|camera)-[a-f0-9]{20}$/.test(id) ||
      !m ||
      !/^mark-[a-f0-9]{20}$/.test(m.markId) ||
      !Array.isArray(m.anchorIds) ||
      m.anchorIds.length > 256 ||
      m.anchorIds.some(
        (a) => typeof a !== "string" || !/^[a-f0-9]{20}$/.test(a),
      )
    )
      throw new Error("Invalid camera source anchors.");
    validateConfiguration(m);
    result[id] = {
      mark: structuredClone(m),
      preset: parsePreset(entry.preset, controls, layers),
    };
  }
  return result;
}
export function findCameraStyle(
  mark: ParameterMark,
  entries: CameraStyles,
): CameraStyle | undefined {
  const candidates = Object.values(entries);
  const matches = matchingCameraEntries(
    mark,
    candidates.map((e) => ({ ...e.mark, entry: e })),
  );
  if (
    matches.length > 1 &&
    (!mark.configuration ||
      matches.some(
        (m) =>
          !m.configuration ||
          stableStringify(m.entry.preset) !==
            stableStringify(matches[0].entry.preset),
      ))
  )
    throw new Error(
      "Conflicting saved styles for this camera configuration. Load the intended preset.",
    );
  return matches[0]?.entry;
}
export function storeCameraStyle(
  entries: CameraStyles,
  mark: ParameterMark,
  preset: Preset,
): CameraStyles {
  const result = { ...entries };
  // Repeated configurations share one style. Keep unrelated/unmatched styles.
  const matching = matchingCameraEntries(
    mark,
    Object.entries(entries).map(([key, e]) => ({ ...e.mark, key })),
  );
  for (const e of matching) delete result[e.key];
  result[cameraStyleId(mark)] = {
    mark: structuredClone(mark),
    preset: structuredClone(preset),
  };
  return result;
}
