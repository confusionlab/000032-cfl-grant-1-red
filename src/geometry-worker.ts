import {
  calculateGeometry,
  type GeometryInput,
  type SeedRequest,
} from "./geometry-data";
self.onmessage = (
  event: MessageEvent<{
    id: number;
    input: GeometryInput;
    request?: SeedRequest;
    selection?: Uint8Array;
  }>,
) => {
  const { id, input, request, selection } = event.data;
  try {
    const buffer = calculateGeometry(input, request, selection);
    self.postMessage({ id, buffer }, { transfer: [buffer] });
  } catch (error) {
    self.postMessage({ id, error: String(error) });
  }
};
