# Custom Paint Studio

Local Three.js renderer for CFL Grant 1 Red. Repository:
https://github.com/confusionlab/000032-cfl-grant-1-red

Local checkout: `C:\Users\Kiha Ahn\Code\000032-cfl-grant-1-red`.

## Run locally

For the private modern-dance browser and selected-range transfer to Cascadeur,
run `Start-MotionLibrary.cmd`. Open <http://127.0.0.1:5180/mocap.html>.
See [Red Motion Library](docs/motion-library.md) for setup and controls.

Run `./Start-CustomPaint.ps1`, or `pnpm dev --port 5173 --strictPort` from this
directory. Open http://127.0.0.1:5173/. The launcher uses the existing Codex Node
runtime on this computer, or Node from PATH. First-time setup: `pnpm install`.
Use a hardware-accelerated WebGL2 browser. Large assets are restored separately
from the private Drive backup; they are not served by GitHub.

Studio opens in **Original-demo paint** by default, using Dance. Use `?scene=hug`
to start with Kiss. Both require the original animation cache in addition to
`public/shot`. For the White World baseline, open `/?checkpoint=white-world` or
choose **Blender shot buffers** in the Input menu. Diagnostic URLs keep their
explicit baseline behavior.

For direct iPhone access over Tailscale on Windows, see the reusable
[PC-wide development setup](docs/windows-tailnet-development.md). It provides
a one-time persistent firewall rule and a launcher usable across Vite projects.

For Simple Blender approval, `/camera-stills.html` displays the rendered camera
stills without loading the renderer on a phone. The
[camera review workflow](docs/camera-review.md) includes camera-switch markers,
Constant-keyframe camera jumps, and stroke presets that follow source retiming
on export.

`pnpm build` performs strict TypeScript checking and builds `dist/`.
`pnpm test` validates bounds, inheritance, exported assets, rig data and an actual
changing animation fixture. Asset tests require a local `public/shot` export.

## What works

The browser generates instanced ribbon strokes on the GPU. It uses the actual
4096px original oil atlas as a full-precision linear EXR, whole brush UVs, screen-space length/width units,
bounded density, adaptive narrow-feature fitting, inward/outward spill placement,
per-layer coverage repair, contour/surface flow, opaque oil edges, relief, and
directional compositor emboss. No final Blender image is used as the paint output.

The sidebar carries the original Blender labels, ranges and descriptions for the
ported controls. Select a layer to edit it, or switch to Scene settings / Project
defaults. Precedence is project → profile → scene → layer. Amber return arrows
remove overrides. Project defaults here affect this browser preset; they do not
write back into Blender. Save/load presets with the buttons. Render-density and
viewport-density modes explicitly select which density slider is active. Export
4K always uses render density. The 1:1 view displays unscaled output pixels.
The checkboxes beside layers toggle their paint independently while keeping the
underlying scene available for inspection.

Two scene inputs use the same paint renderer:

- **Blender shot buffers** use the original linear EXR lighting/color, label map,
  normals and camera. They are fixed to the exported frame and are the closest
  material/lighting comparison with Blender. Compare shows a labeled split with
  the original Blender render.
- **Live glTF scene** renders the real source meshes/rigs in Three.js, then paints
  those buffers. It supports orbiting, clip selection, scrubbing and playback.
  Import a self-contained GLB to replace the input. Mesh custom property
  `custom_paint_layer` maps to layer IDs in shot.json. Name fallbacks recognize
  Red, Black, Human and Shadow; other meshes default to Background. Existing
  sidebar layers/preset remain available for those roles.

The original Idle action is static. **Motion test** loads a separately exported
QA scene with keyed root motion and pose-bone changes. It does not edit the
project's animation. The fixture's exported object actions are merged into a
single simultaneous clip. Its shadow geometry is still a fixed-frame export.

## Export from Blender

The canonical project remains in
`G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Custom Paint`. The local source
snapshot is `local/blender-source.blend`, taken at frame 104. Neither exporter
saves a .blend or alters the open Blender session. Use a saved copy containing
the desired scene and frame. The installed Custom Paint 0.3.7 add-on and linked
Blender libraries must be accessible on this computer.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -b --python-exit-code 1 --python tools/export_blender_shot.py -- --source 'C:\absolute\shot.blend' --output 'C:\Users\Kiha Ahn\Code\000032-cfl-grant-1-red\public\shot'
```

The exporter produces source GLB (skin, camera, animation, baked source modifiers),
original atlas, raw linear EXR source color, non-color labels, encoded view normals,
an untouched 4096×2160 Blender reference, exact settings/override metadata and
native ribbon fixtures for calibration. A 16-bit PNG is retained for inspection;
the browser uses EXR because normal PNG decoding reduces height precision to
8 bits. Procedural source meshes are evaluated
before assigning ID materials. Dithering is off for label maps, so it cannot invent
layer IDs. Paint/guide evaluation is disabled during animation export.

To regenerate the synthetic motion test:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -b --python-exit-code 1 --python tools/export_motion_test.py -- --source 'C:\absolute\shot.blend' --output 'C:\Users\Kiha Ahn\Code\000032-cfl-grant-1-red\public\shot\motion-test.glb'
```

For rig animation, export GLB and import it here. For the existing Dance and Kiss
demo, `/animation.html` uses evaluated raw mesh caches and original unpainted
linear lighting. That preserves changing-topology geometry, GN crowds/shadows
and animated cameras; Three.js generates the final strokes. See
[the animation workflow](docs/animation.md) for export, 4K frame capture and video
encoding. The original demo timing is 6 fps, preserved in a 24 fps review MP4.

## Fidelity status

The user visually accepted snapshot **S013-native-atlas-selection** as virtually
identical on 2026-10-16. This records visual approval, not mathematical pixel
equality. Native-pixel comparisons and numerical differences are retained.
The generator now matches Blender's hash/distribution and exact visible base
stroke counts in the calibration shot, uses continuous source BVH queries,
native-style path growth, the original full-precision atlas (including its
STEPPED tile-selection convention), E-Gamut AgX, dithered oil alpha and film
sampling. Material and adaptive-repair differences remain measurable.
The live GLB input uses Three.js lighting; cached demo animation instead uses
the original unpainted Blender lighting to preserve its look.

Reference images: `public/shot/reference.png`, `artifacts/threejs-4k.png`, and
`artifacts/stroke-comparison.png` (native pixel crops, Blender left / browser right).
Use the 1:1 and comparison views when extending the port. The accepted static
baseline and the new animation's temporal review are separate checkpoints.
See docs/architecture.md.

Generated source caches, Blender snapshots and lossless frame sequences are
ignored by Git and archived separately in private Drive. Checkpoints S014 and
S015 preserve the earlier White World motion review. S030 contains the newer
complete Dance and Kiss clips at 2770×1080 and 6 fps, native stills and comparisons.
See [backup and restore](docs/backup-and-restore.md) for the complete project
archive, including animation caches, Blender libraries and historical work.
Attribution is in NOTICE.md and LICENSE.

Project Manager UUID: 55359BF4-6F4A-441A-8B68-BE68FB5B48A3

The separate experimental Oil Research lab is at `/oil-lab.html`. It compares
spectral pigment mixing, brush pickup and local pressure-driven transport on a
shared paint surface. `/oil-research/research.html` contains the native renders,
interaction video and measured checks after packaging the local captures.
See [the research notes](docs/oil-research.md) for reproduction, evidence and
limitations. This experiment preserves S013; it does not claim equivalence to
photographed real oil paint or certify the new material for animated scenes.

S019 adds independent A (interface exchange), B (brush pickup) and C (surface
transport) switches and all eight combinations. The new review is
`/oil-research/combinations.html`, with selectable native-pixel pairs, wet/dry/Red
boards and eight-way motion. See [the combination notes](docs/oil-combinations.md).
The old cumulative S018 captures are retained under their original filenames.
