# Blender math used by original-demo rendering

This records the implemented contracts and their limits. It is not a visual
parity certificate. Source nodes and Blender 5.2 implementation were inspected
in separate background processes; the artist scene is never saved by this work.

## Camera and contour geometry

`export_render_sources.py` records both the camera world matrix and Blender's
float inverse from the actual RENDER dependency graph. `engine.ts` retains them
without a decompose/recompose or JavaScript inverse round trip. Older generated
manifests can be upgraded into a separate file by `complete_camera_matrices.py`.

For each browser-extracted contour segment with endpoints A and B, the query is:

```
t = clamp(dot(P - A, B - A) / dot(B - A, B - A), 0, 1)
Q = A + t * (B - A)
distance = min(length(P - Q))
edge tangent = (endpoint tangent A + endpoint tangent B) / 2
```

This follows Sample Nearest's edge domain and Geometry Proximity's edge target.
`contourSegments.ts` supplies a balanced BVH. Near-first traversal now establishes
its distance bound directly, avoiding the jump-flood raster construction and
nine raster reads per query when actual segments exist. The raster path remains
available for contour samples without segments. Separate
curves are never joined across a visibility break. Main uses the camera bounds;
Environment retains the original 10% overscan. Contour extraction, float rounding
and nearest-edge ties can still produce different paths from Blender.

## Height and transparency

The brush/canvas height combination uses Blender's cubic Smooth Maximum:

```
h = max(k - abs(a - b), 0) / k
smooth_max = max(a, b) + h^3 * k / 6
```

For k = 0 it returns max(a, b). Transparency jitter uses Float32-rounded Halton
base 7 at sample index i + 1, matching EEVEE's transparency sampling dimension.
The existing world-space hashed threshold retains its derivative-dependent
spatial scales. Platform sine/hash and raster precision can still differ.

## Film accumulation

For a spatial pixel offset d relative to the sample's subpixel jitter:

```
r = dot(d, d) / 1.5^2
Gaussian weight = exp(-0.5 * r / 0.284^2), if r < 1
luminance weight(rgb) = 1 / (4 + R + 2G + B)
```

Native-mode film weights colors by both factors. History color is weighted by
its stored geometric film weight times its luminance weight. Alpha stores the
independent geometric weight sum; it is not accumulated paint opacity. RGB is
rounded to half precision after each sample; film weights retain Float32.
`sampling.ts` keeps the established non-original averaging path separate.

## Pigment refraction and remaining renderer gap

The source strokes have Back Plane = 0 and authored IOR = 1000. EEVEE packs
IOR > 1 as `1 - (510 / 1023) / IOR`. Its lower neighboring 10-bit quantization
value unpacks to IOR = 510. The current shader traces `refract(I, N, 1/510)`
against camera-space unpainted source triangles and projects the hit into the
original unpainted transmission-lighting input. A miss uses the source anchor.
The animated sphere enters this color-transport BVH only.

This is not the complete EEVEE transport algorithm. Stochastic IOR packing,
thickness-aware screen tracing, probes and denoising are not fully ported. No
finished Blender paint render or generated native stroke mesh is substituted
for browser-generated paint. Exact geometry, overlap and pigment behavior remain
open fidelity work.

See [original-demo-checkpoint.md](original-demo-checkpoint.md) for the eight-pose
measurements and [validation.md](validation.md) for animation and asset checks.
Blender source attribution and links are retained in [NOTICE.md](../NOTICE.md).
