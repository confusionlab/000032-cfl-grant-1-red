# Simple Blender authoring project

The render base is now **Original demo · Dance**, using the Dance/Kiss paint
renderer. Choose **Original demo · Kiss** or **S013 · Original oil** in the
bridge's Paint style selector. Each style has its own browser settings bank;
older S013 settings are retained. Render presets record the selected style.
Red and Black share the Main paint treatment in original-demo mode; the crowd
has its own Environment treatment. The original paint renderer uses its canvas
material and film sampling, without S013's coverage repair or extra emboss.
Use Source for fast staging, or lower the preview resolution for paint review.
The bridge opens in Source for fast layout; PNG/MP4 exports always render paint
using the selected treatment, including when Source is visible.
Pinch the trackpad over the preview to zoom around the cursor; two-finger scroll
pans the image. Dragging also pans. **Fit** centers the complete view and **1:1**
shows rendered pixels at actual size, including a 4096 px preview. These view
controls preserve the Blender camera and export framing.

Preview interaction reuses identical authoring frames and keeps up to three
decoded shot assets on the GPU. A separate LRU cache holds at most twelve
displayed views within 128 MiB, including 4096 px previews. Keys include the
shot revision, animated pose/camera, lighting/materials, crowd visibility,
paint settings, per-frame randomness, post effects and actual output size.
Source skips paint-only passes. Scrubbing, scene changes and viewport navigation show
Source immediately at up to 960 px. After 450 ms without input, Paint resumes
at the selected resolution, including 4096 px. Holding a pointer or playing the
timeline keeps Source active. Sidebar controls keep Paint visible. A small corner percentage reports completed
paint preparation stages, then disappears when the image is ready.
The temporary layout source skips crowd shadow-map rendering. Authored shadows
remain enabled for Paint, settled Source review, and exports.

Interactive painting runs in a separate worker with its own OffscreenCanvas.
The worker receives the current evaluated scene, camera, materials, lights,
paint roles and settings. Navigation terminates unfinished work immediately;
sidebar parameters retain the worker and reuse its evaluated scene, visibility,
contours and seed buffers. Width and length update GPU strokes, relief reuses
stroke coverage, and emboss uses only the final post pass. Density and seed
changes resample the stroke cloud. Slider feedback uses up to 960 px, then
restores the selected resolution after input settles. Large parameter previews
cancel cooperatively; old jobs cannot commit pixels. GPU passes settle individually to bound the
queue ahead of Source rendering, and large previews render in small tiles.
Preview lighting textures are capped at 960 px; stroke geometry and the final
paint image use the requested resolution. Exports retain full-size lighting.
Typed geometry buffers transfer without detaching the live scene. Finished
paint bitmaps display directly rather than uploading through the Source
renderer. Completed views remain cached, and an idle
worker stays warm. Explicit Source view returns to the selected resolution
after input settles. Parameter changes never block the editor on stroke work.
Offline PNG/MP4 exports bypass display snapshots and keep every source frame.
First-time paint generation and shader compilation can still be slow on a
software WebGL renderer, particularly at 4096 px.
Replacing a stroke cloud releases its previous GPU instance binding, so a later
frame with more strokes cannot inherit an earlier frame's smaller draw limit.
Live lighting and glTF topology differ from the historical cached demo inputs;
see [the renderer notes](original-demo-checkpoint.md).

The separate, self-contained authoring file is in the project's private Drive:

`Main/Simple Blender/Simple Blender.blend`

Open `Open Simple Blender.command` in the same folder on this Mac. It launches a
new Blender process with the file-local tools, leaving existing Blender windows
alone. No add-on installation or automatic embedded script execution is needed.
Opening the blend directly also works; the shared data and sequencer are native
Blender features. To enable the optional tools in that case, run the embedded
`Simple Blender Tools.py` text in the Text Editor with Alt-P.

## Scenes and editing

- `00_EDIT`: master Video Sequencer with three Scene Strips, 120 frames each.
  Add the soundtrack here; trim/reorder the shots here.
- `01_ASSETS`: editable Human, Red, Black, Crowd.People, Crowd.Character, Crowd, and Ground.
- `SH010_Opening`, `SH020_Movement`, `SH030_Ending`: independent shot layout,
  cameras, lighting, rigs and pose Actions. The starting pose is relaxed Idle;
  these are staging templates with no new performance animation.

The initial template uses 24 fps and 1920 × 1080. The current authoring file's
scenes are set to 10 fps, with existing keyframe numbers retained. With the tools enabled, the `Animate`,
`Assets`, and `Edit` workspaces select the corresponding scenes. The N sidebar's
`Simple Blender` tab provides scene buttons, Add Shared Asset, Duplicate as
Independent Shot, and Refresh All Asset Instances.

## Shared asset contract

The actual production Human geometry and rest skeleton are shared by both main
characters and the retained rigged Crowd.Character extra. Red/Black appearance uses object-level
material assignments, so it does not require duplicate geometry. Model geometry,
materials, and compatible rest-skeleton edits propagate immediately to all users
of those datablocks.

`Asset.Human` is the main-character base. Red and Black now explicitly inherit
its geometry, weights, skeleton, modifier setup and new accessory parts. Their
materials, placement and shot pose Actions remain independent. Mesh edits,
weight painting and armature Edit Mode edits share immediately. Use **Refresh
All Asset Instances** after replacing geometry, changing modifiers or weight-group
names, or adding/removing base parts. Weight-group names and indices are refreshed
along with shared mesh data; armature modifiers target each variant's own rig.

The base leg repair retains the original mesh shape, bone names, hierarchy,
bone rolls and existing Actions. It aligns both leg chains symmetrically, places
ankles inside the boots, and rebuilds normalized knee/ankle/toe weights with each
lower leg isolated to its own side. Preserve Volume is enabled. A pre-repair live
snapshot and the previous saved file are retained beside the authoring blend.
The optional rigged Crowd.Character extra inherits the same corrected base;
the simplified procedural crowd continues to use the two Person meshes.

The shared main rig keeps the standard 65-bone Mixamo humanoid hierarchy and
ordinary FK posing. Marionette explicitly supports Mixamo skeletons directly:
https://animatica.ai/marionette/docs/your-rig . The repaired Human, Red and Black
passed both hierarchy checks and the installed Animatica Choreographer skeleton
reader. Marionette itself was not installed during validation, so its handles
and pose solver have not been exercised. No extra control bones or IK constraints
were introduced. Select a shot's Red/Black rig when keying a performance; edit
`Human.Rig` in armature Edit Mode for shared rest-skeleton changes.

The procedural crowd now uses the artist's original `Person.005` and `Person.006`
from `People.001` in `Main/Blender/confusion_grant_03.blend`, captured from the
open scene without saving it. `Asset.Crowd.People` retains their editable Mirror
and Subdivision modifiers. The two relative heights are preserved, scaled to the
existing character height, and grounded. They share the crowd's black material.
The masters overlap at one origin; hide one locally while editing the other.
Each scatter point picks one variant deterministically. `Character Source` points
to this collection and `Pick Character` enables selection of separate children.
Existing population, area, seed, facing, scale and shot staging are retained.

Each shot owns independent rig objects and Actions. Pose and keyframe a shot rig
to animate that shot. Move the asset's `.Control` Empty for staging/root motion.
The crowd uses Blender's Distribute Points on Faces → Instance on Points, with
per-shot average population, seed, dimensions, facing and scale. Population is
converted to density; random surface scattering varies the exact count by seed.
Characters remain collection instances; there is no Realize Instances node,
agent-state mesh or procedural walking system. Animate Crowd.Control for root
motion. It does not require the old paint add-on. The simplified people are static
meshes; add a rigged Crowd.Character asset for an independently animated extra.

Use Refresh All Asset Instances after adding/removing master objects, replacing
a mesh datablock, or changing master modifiers. It remaps rig targets and new
parts, preserves shot poses/Actions and control placement, and retains modified
per-shot GN inputs. Prefix intentional shot-only modifiers with `Shot.`. Internal
part transforms are asset-owned unless the object has `sb_local_transform=True`.

Changing an asset's Object Mode transform requires Refresh; mesh Edit Mode
changes propagate immediately. Renaming/replacing skeleton bones requires an
explicit animation migration. Shared mesh shape keys also remain shared.

The new file contains appended assets, with no external blend dependencies. It
is independent of the old Custom Paint production libraries; updating those old
files does not change this new authoring file. Source hashes and attribution
context are retained in `source-provenance.json` beside the blend. Existing
third-party asset rights continue to apply.

## Push to three.js

The local bridge is at `http://127.0.0.1:5173/bridge.html`. The updated
`Open Simple Blender.command` starts the renderer and opens Blender with the
file-local bridge controls. In an already-open Blender session, load and run the
folder's **Simple Blender Tools.py** once; the embedded older helper is retained
so the bridge installer does not overwrite your open file or unsaved edits.

In **N sidebar → Simple Blender → three.js Bridge**, use **Push to three.js**.
It takes a separate snapshot including unsaved edits, refreshes asset instances
in an isolated Blender process, and exports changed shots. It never saves over
the authoring blend. **Push Edit Only** updates strip trims/order and soundtrack
without re-exporting shot geometry. Use Blender Save normally to keep edits.

The browser reloads completed exports automatically, retaining paint settings
and the review position. Choose a shot or the complete edit; Source is the fast
layout/animation view and Paint generates strokes in three.js with the original
oil atlas. Presets are saved locally and can be downloaded/imported. Render frame
downloads a PNG. Render selected sequence captures exact frame times and encodes
an MP4 using local ffmpeg; its painted PNG originals remain under
`local/bridge-renders/<job-id>/frames`. Stop after frame preserves finished work.

Shot GLBs, camera/light/material/crowd tracks, audio, and the edit manifest live
under ignored `public/bridge/`. Each GLB contains exactly one shot. Content-based
revisions reuse unchanged shot files; an atomic `project.json` update publishes
only a complete project. Previous versions remain available if a push fails.
The original brush and Blender display LUT remain in the private `public/shot/`
assets; no old Blender rendered plates are loaded by the bridge renderer.

Supported authoring input is ordinary meshes, rigs, shape keys, transforms,
sampled camera framing/lens and Sun/Point/Spot lighting, plus the native crowd's
root-placement motion. Each crowd variant's starting geometry is evaluated once;
use independent rigged instances for individually animated crowd members.
Core glTF retains four strongest skinning weights per vertex. Rendering uses
three.js lighting/shadows and the existing paint engine; it is not an EEVEE or
Cycles parity guarantee. Sun energy is mapped to the renderer's directional
intensity convention. Paint roles are Background=1, Red=2, Black/Crowd=3,
Shadow=4, inherited from parents when absent on a new accessory.

The first edit implementation supports hard cuts, strip trims, channels, and
soundtrack placement/volume. Reverse/time remapping, fades, and other VSE effects
are rejected explicitly; their previous browser preview remains intact. Avoid
animating arbitrary Geometry Nodes deformations or crowd-prototype poses for
this live GLB path. These need a separate geometry-cache translation.

Run `python3 tools/setup_simple_bridge.py --folder '/absolute/Simple Blender'`
to regenerate the file-local launcher/configuration without rewriting the blend.
The browser server binds to loopback only and has no deployment step.

The current artist edit includes a MOVIE strip (`Rearranged Shortened Rachmaninoff
Music.mov`). The bridge does not support MOVIE strips, so a full push currently
retains the previous browser project. Individual updated shot GLBs were exported
and checked with the browser's three.js loader; both person variants appear with
one mesh per agent. The movie strip and the author's sequencer edit remain intact.

## Reproduce and verify

SH020 now has a separate Red escape Action based on the existing private
`Main/Blender/Human/Run Forward.fbx` Mixamo capture. It runs at 1.22 times the
capture speed, with forward lean, tense shoulders, lateral weave, and periodic
looks back. Root travel is unwrapped across the whole shot; the camera follows
Red and the shot-local ground extends along his path. The original Red Action
is retained, and the shared 65-bone Mixamo skeleton and base mesh are unchanged.
This is an adaptation of the existing run capture, not a purchased panic clip.

The SH020 camera hierarchy is `Red.Rig > SH020.Red.CameraFollow >
SH020.Red.CameraOffset > Camera`. CameraFollow uses Red's hips X/Y travel,
without inheriting the running hip bounce or twist. Animate CameraOffset for
editable camera position/rotation on top of the follow. The camera retains
its small local motion Action; its former world-space Action remains saved.
`tools/parent_red_camera.py --source INPUT --output NEW_BLEND` performs the
conversion on a copy and verifies the world-space framing over the full shot.

`tools/geometry_red_camera_shake.py` converts the procedural layer to native
Geometry Nodes (Blender 5.2+). Select `SH020.Red.CameraShake` and open
**Modifiers > Camera Shake**. **Shake Amount** controls the whole effect:
0 disables it, 1 is the default, and 2 doubles it. **Speed**, **Translation**,
**Rotation**, and **Seed** are also exposed; the inputs can be keyframed.
The node group `Camera Shake · Red` uses Scene Time and two centered 4D noise
textures to output a camera-local transform. A native Geometry Attribute
constraint on the single `SH020_Movement.Camera` reads that matrix. This camera
retains its original animation and lens data and is the active render camera.
The shake controller is parented beside it under CameraOffset to avoid a
dependency cycle. CameraOffset remains editable. There are no shake drivers or frame handlers.
`tools/add_red_camera_shake.py` retains the earlier F-curve setup as a migration
source; conversion runs on a new copy with `--source INPUT --output NEW_BLEND`
and checks all 1,000 frames, including exact framing at zero amount.
`tools/single_red_camera.py --source INPUT --output NEW_BLEND` removes the
earlier duplicate render camera, preserves the original camera Action, and
checks exact camera transforms throughout the shot. The saved verification
also compares shake amounts 0, 1, and 2 over all 1,000 frames.

`tools/stage_red_escape.py --source INPUT --motion FBX --output NEW_BLEND`
stages this motion in an isolated copy. `tools/verify_red_escape.py --before
INPUT --after NEW_BLEND --report REPORT` checks the original Actions, geometry,
weights, skeleton, unrelated poses, master edit, boot clearance, and framing.
Native Blender previews remain distinct from browser paint output.

Use Blender's bundled Python and a new output path:

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python tools/create_simple_blender.py -- \
  --assets '/absolute/path/to/Main/Custom Paint' \
  --output '/absolute/path/to/new/Simple Blender.blend'

blender --background --factory-startup --python-exit-code 1 \
  --python tools/verify_simple_blender.py -- \
  --file '/absolute/path/to/Simple Blender.blend' \
  --report local/simple-blender-setup/verification.json
```

Creation refuses to overwrite an existing blend. Verification reopens the saved
file, checks its dependencies, timing, asset transforms, sharing and animation
isolation, renders source previews, tests accessory propagation and independent
shot duplication, and confirms input/source hashes are unchanged. Verification
edits exist only in its isolated process and are never saved. Native source
previews are not three.js paint output.

For the person replacement, `tools/replace_simple_crowd_people.py` takes
`--source`, `--people` (a private library containing the two original objects),
`--provenance` (the captured source metadata), and a new `--output` path.
It refuses to overwrite files or reapply an existing person import.
`tools/verify_simple_people.py --before OLD_BLEND --after NEW_BLEND --report REPORT`
checks preserved staging/poses and refresh behavior, compares native variant
instances with exported placement matrices, and renders each shot in isolation.
