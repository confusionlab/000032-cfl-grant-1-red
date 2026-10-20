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
