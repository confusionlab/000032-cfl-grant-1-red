import type { Shot, Settings } from "../model";
import type { PaintColorState } from "./paintSnapshot";
export type PaintPreviewStats = {
  sourceRevision: number;
  seeds: { layer: string; texture: string; count: number }[];
};

export type PaintPreviewRequest = {
  id: number;
  sourceKey: string;
  parameters?: boolean;
  shot: Shot;
  scene?: object;
  colors?: PaintColorState[];
  roles?: [string, number][];
  camera: {
    matrixWorld: number[];
    projection: number[];
    near: number;
    far: number;
  };
  time: number;
  width: number;
  settings: [string, Settings][];
  shadows: boolean;
};
export type PaintPreviewMessage =
  | { id: number; type: "source"; sourceKey: string }
  | { id: number; type: "cancelled" }
  | { id: number; type: "progress"; fraction: number }
  | {
      id: number;
      type: "ready";
      bitmap: ImageBitmap;
      stats?: PaintPreviewStats;
    }
  | { id: number; type: "error"; error: string };
