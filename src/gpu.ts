export function isHardwareRenderer(renderer: string): boolean {
  return !/swiftshader|llvmpipe|softpipe|software|microsoft basic|warp\b/i.test(renderer)
    && /nvidia|geforce|radeon|intel|apple|adreno|mali|powervr/i.test(renderer);
}

export function gpuInfo(gl: WebGLRenderingContext | WebGL2RenderingContext) {
  const extension = gl.getExtension('WEBGL_debug_renderer_info');
  const renderer = String(gl.getParameter(extension ? extension.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
  const vendor = String(gl.getParameter(extension ? extension.UNMASKED_VENDOR_WEBGL : gl.VENDOR));
  return { renderer, vendor, hardware: isHardwareRenderer(renderer), version: String(gl.getParameter(gl.VERSION)) };
}
