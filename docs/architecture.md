# Browser paint pipeline

The accepted static baseline is S013. User visual approval and numerical image differences are recorded separately in that checkpoint.

- model.ts: bounded controls, inheritance and atomic presets.
- main.ts: studio panel, comparison, glTF import, timeline and PNG export.
- engine.ts: source G-buffers, per-layer instanced ribbons, repair and film export.
- blenderRandom.ts: Blender 5.2 Jenkins/LCG face distribution and random channels.
- surfaces.ts: continuous projected-source BVH queries for visibility and fitting.
- flow.ts: shared contour direction, actor distance and surface-normal guide.
- shaders.ts: fitting, growth, intact brush shading and compositor.
- repair.ts, gaps.ts, coverage.ts: occupied gap-cell compaction, nearest gaps and native-style four-intersection coverage queries.
- display.ts, sampling.ts: Blender E-Gamut AgX LUT and Gaussian/Halton film.
- animation.ts: original evaluated demo cache playback and offline frame export.
- tools/: isolated exporters, fidelity fixtures, frame capture/encoding and review.
- blender/addons/custom_paint: editable reference copy of Blender add-on v0.3.7.

Flow: source geometry + linear color / labels / normals → shared contour guide → deterministic per-layer seeds → continuous visibility + narrow-feature fit → grown paths → up to three bounded gap-repair passes → whole oil-brush ribbons → film accumulation → emboss / aberration / sensor noise / AgX → PNG or video.

Length 1 = 0.1 image height; width 1 = 0.01 image height. By default, object transform, depth and mesh scale do not multiply those dimensions. Feature Fit intentionally adapts a stroke to the visible shape. Spill Balance translates a whole brush inward/outward; it never clips alpha at the model silhouette. Physical stroke depth resolves occlusion between layers. Layer list order is not a paint stack.

**Distance Stroke Scale** under Stroke shape optionally multiplies both stroke
length and width by camera depth. Zero preserves the existing output. At one,
the multiplier is `clamp(10 / depth, 0.125, 4)`; intermediate amounts blend in
logarithmic space. Ten scene units is neutral. This applies per seed before
path growth and fitting, using uncompressed source depth, across both geometry
paths. The background canvas and opacity are unchanged. Old styles default to
zero; the slider follows ordinary inheritance, camera saves and layer copy/paste.
Its value participates in path cache keys, so Calculate paths prepares the
chosen distance scaling as well. This Studio control does not edit Blender.

The real linear half-float atlas retains subtle height gradients. U follows length, V follows width. Paint tile selection reproduces Blender's STEPPED Map Range (floor(mean(Random)*37) wrapped by 36); native coverage uses its separate floor(mean(Random)*36) convention. Relief, color variation and firm oil alpha are shader operations. Film sampling uses shifted Halton samples, dithered transparency and a fitted native Gaussian pixel filter. The Blender 5.2 E-Gamut AgX 3D LUT is a color transform, never scene image data.

The static calibration shot uses the exported native guide. Live geometry and the animated demo build a GPU nearest-boundary guide from labels/normals, smooth double-angle directions twice, then steer paths during growth. Source geometry BVHs avoid hard pixel-label errors at silhouettes and depth comparisons. Animated guide depth-discontinuity behavior can still differ from the CPU guide.

Repair measures each layer independently; an opaque background cannot suppress character coverage. Only actual occupied gap cells consume the safety budget, with directional cell coordinates and native-style centroids. The cap is 2048 repair candidates per layer/pass and 65536 base candidates. Four coverage intersections preserve the original engine's opacity/overlap behavior. Numeric and type limits match Blender metadata. Appearance-only edits skip placement; other edits invalidate relevant guide/coverage/shape work. Idle does not redraw. CPU submission timings are not a GPU frame-rate guarantee.

Native ribbon binaries are diagnostic fixtures. They are not the default browser stroke generator. Exporters force render branches in isolated memory before producing density fixtures; source files are never saved.

Two motion paths exist. glTF supports imported rigs and ordinary clips, with Three.js source lighting. The original demo review uses per-frame evaluated raw meshes plus original unpainted Blender lighting, preserving changing topology, GN crowds and procedural shadows. All final strokes are generated in Three.js. See animation.md. Offline export uses message-task yields so a hidden browser does not impose timer delays between film samples.

Remaining work includes broader production-scale/temporal profiling, reducing animated BVH/coverage readbacks and arbitrary asset-role editing. Numerical material and repair differences from Blender remain, despite accepted static visual fidelity. No live Blender installation or scene is silently changed.
