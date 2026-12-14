# Validation record

Tested locally on 2026-10-16 with Blender 5.2.2 LTS and the installed desktop
WebGL2 browser. The original Blender scene was not saved or modified by this port.

Passed:

- Production TypeScript/Vite build.
- 14 automated tests before the animation extension: original assets and 4K reference, full-precision EXR atlas,
  source rigs/skin, changing exported motion, valid native ribbon fixture data,
  hard density bounds/types, inheritance, metadata and atomic preset validation.
- Production-build browser load with no shader warnings or runtime errors.
- Actual source GLB import through the file chooser, including the Idle action.
- Separate Blender motion fixture loaded, scrubbed, played and paused; the moving
  meshes and pose-bone changes are painted by the browser renderer.
- Numeric stroke-width edit and layer reset.
- Invalid viewport density 300 restored to 16 on blur; stored settings unchanged.
- Preset download → edit settings → upload same preset → original settings restored.
- Directional emboss control update and restoration.
- Background paint visibility off/on, with character paint retained.
- Actual 4096×2160 PNG downloaded from the production browser application.

The original Idle clip has no changing samples; it was not counted as proof of
animation. The synthetic fixture contains root and pose animation, merged into a
single simultaneous clip. Procedural shadow geometry remains a static export.

Native-pixel crops and per-layer image differences are in local artifacts/.
`tools/compare_renders.py` regenerates the comparison without resampling or
enhancement. After the subsequent RNG, continuous-surface, repair, atlas and film
sampling work, the user accepted **S013-native-atlas-selection** as virtually
identical. User visual approval is recorded in that manifest separately from
numerical pixel differences. The animation extension is evaluated independently
using original Dance and Kiss motion, with source and video checks described in
animation.md.

The original demo animation review passed:

- All 15 tests passed, including all 172 source frames: contiguous ranges,
  changing raw geometry, finite positions/normals and cameras, and valid EXRs.
- Original scene timing retained: Dance 1–80 and hug/kiss 46–137, both 6 fps.
- All 172 Three.js frames rendered at 4096×1597 with 16 film samples each.
- Independent Dance frame 25 and Kiss frame 94 previews matched sequence PNGs
  byte for byte.
- The final BT.709 H.264 MP4 decoded all 688 frames, 4096×1598 including a
  padding row, 28.6667 seconds. The 24 fps container holds each authored pose
  four times. No source poses were dropped.
- Six decoded video frames compared with lossless PNGs: 8-bit RGB RMSE
  3.69–4.08. Native-pixel encoded stroke crops and a six-frame contact sheet
  were reviewed. Source scenes have no audio datablocks or sound strips.
- A stationary background spot check changed by 0.064/255 mean absolute RGB
  between source frames 1 and 16, versus 22.03/255 in the dancer region. This is
  a spot check, rather than a general production flicker guarantee.
- The combined video, individual clips, 4K previews and review images were
  uploaded to the requested private Google Drive snapshot folder.

No GitHub push or public deployment was performed. Source caches and lossless
frame sequences remain local. The Blender add-on source here is an editable
reference copy, not a new installation into the artist's live Blender.

## 2026-10-20 original-demo mathematical refinement on macOS

The animation remains a separate checkpoint from the artist-approved static S013
shot. This pass used the original brush/source assets, Blender 5.2.1 LTS in
isolated background processes, and Chrome WebGL2 on ANGLE Metal / Apple M1 Max.
No source blend was saved, installed extension replaced, commit pushed or app
deployed.

- `pnpm build` passed. `pnpm test` passed 35 tests with zero failures and one
  unused legacy-animation fixture skipped. The complete original-demo integration
  test ran, validating all 172 evaluated source poses, lighting headers, source
  triangle ordinals, cameras and separate animated sphere transforms.
- The private cache was streamed from verified backup ZIP chunks via a loopback
  asset server. `CUSTOM_PAINT_ANIMATION_ASSETS=http://127.0.0.1:5179/animation/`
  selects actual asset bytes for integration tests. It does not substitute
  fixtures or skip missing assets. See backup-and-restore.md.
- The camera upgrade tool produced Blender float inverses for all 172 recorded
  camera matrices into a separate generated manifest. Every inverse matched the
  manifest used in this pass. The tool opens no artist scene.
- The native-film GPU control blended gray 2 and gray 0 to 0.5, while the legacy
  equal-average control produced 1.0. Tests cover transparency Halton carry
  boundaries, contour segment tree coverage and source/sphere BVH transforms.
- Eight native-resolution, 64-sample comparisons used the original Drive Blender
  references: Dance 1/25/80, sphere-on Kiss 67/94/120/137, and sphere-off Kiss 94.
  Every case improved over the previous Mac renderer. Aggregate RGB RMSE changed
  from 24.790 to 21.771/255 (12.2% lower error); Gaussian sigma-24 RMSE changed
  from 13.766 to 9.018/255 (34.5% lower broad color error). These are error
  reductions, not percentages of parity. Measurements perform no image alignment
  or rescaling.
- Full updated Dance and Kiss movies contain 80 and 92 frames respectively at
  2770 × 1080, 16 samples, and the original 6 fps. The combined silent movie
  contains all 172 frames and runs 28.6667 seconds. Both clips and the combined
  movie were fully decoded. Representative encoded frames were compared with
  their original bottom-up RGBA buffers, and join/end decoded pixel hashes match
  the individual clips. Original input ordering and actual-render geometry plus
  transmission-lighting provenance were checked for every captured pose.

Ignored evidence is under `local/parity-refinement-20261020/`, including
`suite-comparison.json`, `aggregate-metrics.json`, `video-verification.json`,
`verification-summary.json`, the interactive `comparison-standalone.html`,
original capture manifests, GPU probes and build/test logs. Temporary raw video
buffers were hashed and removed only after the encoded clips passed validation;
movies, hashes and representative decoded frames remain.

**Visual parity is not accepted.** Stroke boundaries, overlap/path precision and
pigment transport still differ. The finite geometry refraction model does not
fully reproduce EEVEE stochastic IOR packing, thickness-aware screen tracing or
denoising. Build and asset/video checks do not certify visual identity.
