# Original Dance and Kiss appearance

Dance/Kiss is now the default application render base, following the artist's
selection. Opening `/` enters the Dance renderer; `?scene=hug` selects Kiss.
The S013 studio remains available at `/?checkpoint=s013`.

The Simple Blender bridge also defaults to **Original demo · Dance**. Its
Paint style selector offers **Original demo · Kiss** and **S013 · Original oil**,
with independent browser settings banks. Exported presets record their style.
The shared defaults in `src/originalDemoProfiles.json` retain the authored
Dance/Kiss paint layers and post settings from the original animation manifest;
the baseline profile does not require downloading the private animation cache.

Live bridge meshes use the same original stroke, canvas, pigment and film
renderer. The browser evaluates skinning/morphs, derives source triangles and
silhouette topology, and accounts for glTF's Y-up axes. Red and Black are one
Main paint source; the crowd remains Environment. The bridge renders its own
Three.js source lighting, whereas the historical demo reads exported unpainted
Blender lighting. glTF triangles also lack the source file's original polygon
ordering, authored seams and crease flags. Selecting the same renderer therefore
does not certify pixel equality between these input paths.

S020 preserves the accepted White World/S013 appearance and S015 video. The oil-physics research remains archived. Dance and Kiss use a separate original-demo/1 renderer and independent settings banks. This browser work does not replace the installed Blender add-on or save the artist's blend file.

Open http://127.0.0.1:5173/?checkpoint=original-demo in Chrome, or choose **Blender animation** in Studio. Select **Dance** or **Kiss**. The frame field uses the original Blender frame numbers. Previous/next, timeline seeking and Play load the evaluated source animation. **Load animation** accepts a folder containing animation.json or original.json and its assets. Imports without original-demo profiles use the established Studio renderer.

Paused original-demo viewports progressively accumulate 32 samples. Shape or color edits restart accumulation; the footer shows progress. Animation displays one fresh preview per source pose rather than finishing 32 samples before moving on. This affects preview noise, not the stroke density or exported motion.

**Export 4K** renders paint at 4096 pixels wide with 64 film samples in the original-demo mode. **Shift-click Export 4K** preserves the original 2770 × 1080 camera resolution, useful for comparing actual pixels. **Alt-click** uses a faster 16-sample preview, explicitly labeled in the download and filename; Shift and Alt can be combined. Export produces paint even when Source view is selected, then restores that view. Download links are invalidated after settings, visibility, pose or sphere changes. Export is disabled during frame loading and locks controls during capture.

**Export clip** renders all source frames at 2770 × 1080, 16 samples per frame, and the original 6 fps. Start-CustomPaint.ps1 starts the loopback encoder on port 5176. Clips and frames are saved under local/original-demo/video/ with unique final video names, separately from S015. **Stop export** finishes the current frame and encodes the completed portion. Interactive playback can be slower than 6 fps; exported timing remains 6 fps.

Original-mode drawing submits 512 strokes per batch while retaining the same front-to-back instance order. This cuts draw submissions by about four versus the earlier 128-stroke batches. A native-resolution, 16-sample Kiss control rendered pixel-for-pixel identically before and after this change. Scene selection also updates the checkpoint URL, and Enter commits a typed source-frame number.

Video capture transfers lossless bottom-up RGBA8 directly to the loopback encoder. FFmpeg flips rows before H.264 encoding with BT.709 metadata. This avoids compressing a PNG in Chrome for every video frame. PNG downloads still use the same paint and display path, with 64 film samples.

## Inputs and ownership of the effect

- The source cache contains all 80 Dance frames and 92 Kiss frames, native cameras, assigned unpainted source meshes, original triangle ordinals and ordinary mesh topology with geometric normals. The visible color geometry and assigned paint geometry are different in the original file; the exporter preserves that distinction.
- `export_render_sources.py` captures these meshes in a callback whose dependency graph explicitly reports `RENDER`. Setting Is Viewport nodes to false in a viewport graph was insufficient: the Environment mesh ordering and stroke IDs differed from an actual render. The exporter exposes raw source, topology and bounds through private node copies, with a cheap material override for the discarded proxy image. Its files contain no paint points or generated strokes. It forces frame step 1 so the original scene's draft-render step cannot skip animation poses.
- Linear EXRs contain **unpainted source lighting**. Camera view and pigment transmission use separate inputs: the original world has a white camera-only emission of 15.2, while transmission sees the HDRI. Using camera lighting for pigment creates white fringes in antialiased boundary samples. `export_transmission_lighting.py` renders the unpainted transmission-world inputs in an isolated process, preserving the original camera inputs. Kiss has separate Sphere-on and Sphere-off transmission lighting with the original Fresnel material. These images are color inputs, not finished paint renders.
- Oil atlas height/alpha, stucco and HDRI are the original assets.
- Three.js performs camera-weighted surface scattering, visibility checks, mesh-edge contour extraction, contour-distance sizing, density thinning, 65-point spiral interpolation, endpoint growth, resampling, smoothing, ribbon construction, alpha sampling, pigment shading and display conversion.
- Finished native PNGs are labeled comparison references only. They are never sampled by the stroke renderer or copied into an export. Native diagnostic contour/field measurements remain under local/, outside application inputs.

Visibility uses the original target scopes: Main tests against its own source; Environment tests against the complete source geometry. Ray targets use point normals rather than corner shading normals, and Environment preserves the original 10% overscan. The same two cached acceleration structures serve contour extraction and point distribution for a pose. Geometry is not rebuilt when only pigment color or bump settings change.

The Kiss couple is one Main paint source. Its animated Sphere changes color lighting only; it contributes no paint-source mesh, contour or stroke. Toggle **Color-only sphere** to inspect that distinction. Compare supports Dance frames 1, 25 and 80, and Sphere-on Kiss frames 67, 94, 120 and 137. Frame 94 also has the Sphere-off comparison. Comparisons are disabled for poses without a matching native reference rather than showing an unrelated frame.

## Validation and limits

The implemented formulas and remaining mathematical gaps are mapped in [blender-parity-math.md](blender-parity-math.md).

Independent Blender node fixtures verify sample IDs, camera-weighted density, corner selection, integer random hashes, ribbon reversal and width variation. Validation now compares against an actual RENDER dependency graph rather than a viewport graph with render branches forced on. At Dance 25, browser source scattering covers all 2,226 native Main stroke IDs and all 5,703 native Environment stroke IDs, with three additional Environment candidates before downstream thinning. Earlier viewport-based Environment measurements are superseded. These are component measurements, not a claim of image equality.

Tests cover animation assets, EXR dimensions, camera matrices, separate animated sphere transforms, bounded caching, stale-seek cancellation, import validation and visibility of overlapping sources. Chrome renders and native-resolution comparison crops are retained in numbered snapshots. Build and test success alone do not certify visual parity.

The browser extracts contours from the unpainted mesh topology. Main uses the native camera bounds; Environment retains 10% overscan. Nearest-edge queries traverse a segment BVH and average the selected edge's endpoint tangent attributes, following Blender's Sample Nearest (EDGE) and Geometry Proximity (EDGES) contracts. Near-first traversal establishes its own search bound, so the raster pass is skipped when segments are available. Contour extraction, float rounding and resulting stroke paths can still differ from native Blender.

Native mode retains the exported camera matrix without a decompose/recompose round trip. New `export_render_sources.py` exports also include Blender's float `matrixWorldInverse`; the renderer preserves it instead of recomputing a double-precision inverse. `complete_camera_matrices.py` can produce a separate upgraded manifest from an existing cache, without opening or saving an artist scene.

The original material's brush/canvas Smooth Maximum uses Blender's cubic formula. Transparency uses the base-7 Halton dimension from EEVEE rather than a golden-ratio offset. Original-demo film accumulation follows EEVEE's Gaussian weights, luminance-weighted spatial and history blending, independent float film weights, and rounded half-float combined colors. The existing S013/non-original accumulation path remains separate.

Native mesh inspection confirms that generated Environment and Main strokes have Back Plane=0 and authored IOR=1000. Pigment now traces finite high-IOR refraction against the unpainted source triangles, including the animated color-only Sphere when enabled. The nominal lower 10-bit IOR quantization value is 510. Hit positions sample the original unpainted transmission-lighting inputs; misses retain the source-anchor fallback. This is a portable geometry-based transport model, not a complete port of EEVEE's stochastic G-buffer quantization, half-resolution screen tracing, light probes or temporal denoising. It does not export Blender's painted geometry or sample its final render.

The 2026-10-20 Mac comparison tested all eight available reference cases at 2770 × 1080 and 64 samples: Dance 1/25/80, Sphere-on Kiss 67/94/120/137, and Sphere-off Kiss 94. Every case improved relative to the preceding Mac renderer. Aggregate RGB RMSE fell from 24.790 to 21.771/255 (12.2% lower error); Gaussian-24 RMSE fell from 13.766 to 9.018/255 (34.5% lower broad color error). These are error reductions, not percentages of visual parity. Native stroke overlap, contour/path precision and pigment transport differences remain visible. The animation has not been marked as virtually identical or artist-approved.

The isolated source export widens a centroid-membership tolerance from 1e-5 to 1e-4 to prevent the original graph dropping Dance's Main character at frames 2 and 56 through float rounding. It never saves this repair to the original file.

Development hot reload stays disabled so code edits do not reset open graphics tabs or unsaved Studio controls. Source edits invalidate Vite's transformed-module cache so a manual refresh receives a consistent source graph. Refresh the intended test tab explicitly. After exporting new asset folders, restart the Studio server before loading them. Large/private caches and native comparisons remain out of Git.

The HDRI is anniversary_lounge, Greg Zaal / Poly Haven, CC0: https://polyhaven.com/a/anniversary_lounge . Existing brush and Blender code attribution in NOTICE.md remains applicable.
