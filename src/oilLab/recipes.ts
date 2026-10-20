import type { Recipe, PaintStroke } from "./types";
const stroke = (
  id: number,
  path: number[][],
  width: number,
  color: string,
  extra: Partial<PaintStroke> = {},
): PaintStroke => ({
  id,
  path,
  width,
  color: [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255),
  ...extra,
});
export function materialStudy(dry = false): Recipe {
  return {
    name: dry ? "Dry underpainting" : "Wet pigment crossing",
    aspect: 1.5,
    strokes: [
      stroke(
        3,
        [
          [0.14, 0.36],
          [0.5, 0.4],
          [0.95, 0.42],
          [1.34, 0.4],
        ],
        0.25,
        "#2253b1",
        { load: 1 },
      ),
      stroke(
        13,
        [
          [0.21, 0.22],
          [0.58, 0.23],
          [1.02, 0.24],
          [1.32, 0.26],
        ],
        0.17,
        "#163b8b",
        { load: 0.55 },
      ),
      stroke(
        25,
        [
          [0.39, 0.1],
          [0.5, 0.3],
          [0.65, 0.5],
          [0.79, 0.69],
          [1.01, 0.83],
        ],
        0.23,
        "#f3ca35",
        { dryBefore: dry, load: 0.85 },
      ),
      stroke(
        17,
        [
          [0.2, 0.76],
          [0.43, 0.74],
          [0.65, 0.75],
        ],
        0.12,
        "#b94531",
        { load: 0.75 },
      ),
      stroke(
        29,
        [
          [0.28, 0.63],
          [0.44, 0.69],
          [0.57, 0.78],
          [0.68, 0.84],
        ],
        0.08,
        "#f4ede0",
        { load: 0.45 },
      ),
      stroke(
        9,
        [
          [1.05, 0.58],
          [1.14, 0.63],
          [1.28, 0.68],
          [1.37, 0.69],
        ],
        0.09,
        "#f5efe3",
        { load: 0.42 },
      ),
    ],
  };
}
