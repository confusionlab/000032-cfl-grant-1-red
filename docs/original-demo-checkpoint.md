# Original Dance and Kiss appearance

S020 preserves the accepted White World/S013 appearance and S015 video. The oil-physics research remains archived. Dance and Kiss use a separate original-demo/1 renderer and independent settings banks. This browser work does not replace the installed Blender add-on or save the artist's blend file.

Open Studio in Chrome: **Original-demo paint is the default**, starting with Dance.
`?scene=hug` starts with Kiss; `?checkpoint=original-demo` remains supported.
`?checkpoint=white-world` opens the White World baseline explicitly. You can
also switch through the Input menu. The frame field uses the original Blender
frame numbers. Previous/next, timeline seeking and Play load the evaluated source
animation. **Load animation** accepts a folder containing animation.json or
original.json and its assets. Imports without original-demo profiles use the
established Studio renderer. This startup default selects the original demo
scene library; it does not convert the separate Simple Blender camera exports
to the Original-demo renderer.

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

Independent Blender node fixtures verify sample IDs, camera-weighted density, corner selection, integer random hashes, ribbon reversal and width variation. Validation now compares against an actual RENDER dependency graph rather than a viewport graph with render branches forced on. At Dance 25, browser source scattering covers all 2,226 native Main stroke IDs and all 5,703 native Environment stroke IDs, with three additional Environment candidates before downstream thinning. Earlier viewport-based Environment measurements are superseded. These are component measurements, not a claim of image equality.

Tests cover animation assets, EXR dimensions, camera matrices, separate animated sphere transforms, bounded caching, stale-seek cancellation, import validation and visibility of overlapping sources. Chrome renders and native-resolution comparison crops are retained in numbered snapshots. Build and test success alone do not certify visual parity.

The browser contour field uses a finite nearest-sample texture. Native queries refine neighboring cached candidates at the actual query position, preserving the selected point's tangent instead of blending unrelated tangents across a Voronoi boundary. Wrapping uses that same nearest point. At Dance 25, all 7,929 native stroke IDs survive downstream thinning; median centerline errors are 0.615 pixels for Main and 0.695 pixels for Environment. The worst Main path error fell from 16.25 to 9.13 pixels. This improves path fidelity but does not establish image equality.

Native mode preserves the original world-coordinate precision and world-space hashed transparency. Native mesh inspection confirms that every generated Environment stroke has Back Plane=0; the Back Plane=1 canvas is separate geometry. All generated strokes therefore use the IOR=1000 material branch. Applying the canvas's IOR=2 to floor strokes was incorrect. Pigment now uses the stable high-IOR source-anchor limit for all strokes, sampling the unpainted transmission-lighting input. The former partial simulation of normal/ray quantization, without EEVEE's complete screen tracing, let small silhouette misses color whole ribbons white. The anchor limit removes the broad white shoulder patch in Kiss and reduces the measured full-frame error, while preserving Sphere-driven pigment changes. This is a deliberate approximation to IOR=1000, rather than a complete EEVEE refraction port.

Contour, pigment, transparency, filtering and overlap differences can still remain. Keep comparisons available for artistic review; snapshots are not automatically marked as accepted. The `diagnostic=visibility` and `diagnostic=pigment` query parameters isolate stroke overlap and pigment transport for engineering comparisons; they are not final-look presets.

The isolated source export widens a centroid-membership tolerance from 1e-5 to 1e-4 to prevent the original graph dropping Dance's Main character at frames 2 and 56 through float rounding. It never saves this repair to the original file.

Development hot reload stays disabled so code edits do not reset open graphics tabs or unsaved Studio controls. Source edits invalidate Vite's transformed-module cache so a manual refresh receives a consistent source graph. Refresh the intended test tab explicitly. After exporting new asset folders, restart the Studio server before loading them. Large/private caches and native comparisons remain out of Git.

The HDRI is anniversary_lounge, Greg Zaal / Poly Haven, CC0: https://polyhaven.com/a/anniversary_lounge . Existing brush and Blender code attribution in NOTICE.md remains applicable.
