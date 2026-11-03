/** Shared by both geometry paths. Keep distant strokes visible and bound the
 * near-camera footprint; ten Blender world units is the neutral distance. */
export const distanceStrokeGLSL = `
float distanceStrokeScale(float depth, float amount) {
 if (amount <= 0. || depth <= 0.) return 1.;
 return pow(clamp(10. / max(depth, .0001), .125, 4.), clamp(amount, 0., 1.));
}
`;
