/** Studio previews and PNG exports share one fixed output size. CSS only fits it. */
export const STUDIO_RENDER_WIDTH = 4096;

export const studioRenderSamples = (appearance?: string) =>
  appearance === 'original-demo/1' ? 64 : 16;
