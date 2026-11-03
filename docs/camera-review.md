# Simple Blender camera approval

`/camera-review.html` is a separate approval page using the established paint
engine and original oil atlas. It does not render a video. Character width,
length and density are stored by durable camera configuration; repeated
configurations share a style. The
**Save camera presets** button downloads the current settings.

Export from an isolated snapshot, including current artist edits when needed.
The live session can be copied with `bpy.data.libraries.write` using the scene
datablocks and `path_remap='ABSOLUTE'`; this leaves the live file path and dirty
state intact. Never save over the artist's original.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -b --python-exit-code 1 --python tools/export_camera_review.py -- --source 'C:\absolute\snapshot.blend' --output public/camera-review
python tools/capture_video.py --root local/camera-review/output --port 5174
pnpm dev --port 5173 --strictPort
```

Use a hardware-accelerated WebGL2 browser at
http://127.0.0.1:5173/camera-review.html. Render one still or the full approval
set. Each PNG is 3840 pixels wide, preserves the source aspect ratio, and uses
16 film samples. At the current 2.4:1 aspect this is 3840 × 1600. Output is in
`local/camera-review/output/preview`. `?capture=1` starts the still set on load.
It never starts animation rendering or encoding.

For viewing completed output on a phone, use `/camera-stills.html` rather than
the renderer interface. The phone gallery only loads saved PNGs.

The exporter discovers `SH*` scenes, camera-bound timeline markers, and hard
camera jumps caused by Constant interpolation. This includes the camera's
parents, constraint targets, driver target IDs, and camera data such as the lens.
The previous key's Constant interpolation holds its value until the **next**
keyframe; that next keyframe is the cut. Multiple axes and lens changes at the
same frame become one parameter mark. Inactive cameras, unchanged held values,
and equivalent rotations do not produce extra marks. Each candidate is checked
against the evaluated camera transform and projection. Smooth movement alone
does not create a cut. NLA strip offsets, scales and repetitions are mapped to
scene time; animated strip time and reversed strips require baking and produce
an explicit error rather than guessed timing.

It samples the middle of each resulting segment and proposes stroke sizes from
the projected character height. These are initial presets for visual review,
not approved settings. Additional frames can still be useful for continuous
camera movement within a segment. Subframe cuts are recorded at their exact
source time and start a rendered style at the first integer frame after the cut.

Geometry Nodes crowds are realized only in the isolated process. Meshes and
normals are evaluated at render detail; Blender supplies unpainted linear lighting.
Three.js generates final strokes. The baseline `public/shot` stays intact. Raw
buffers, snapshots, presets and stills remain private and ignored by Git.

The expanded October 26 inspection found **26 parameter segments**: 12 Opening,
5 Running, 5 Exit and 4 Dance. The earlier marker-only pass found nine and missed
17 Constant-keyframe cuts. Dance is absent from `00_EDIT`; the edit also trims
Opening. Confirm the intended edit and timing before exporting an animation.
No visual approval or full animation render has occurred.

## Keeping parameters synced to source keys

### Refresh directly from the Studio

Click **Refresh from Blender** with `Simple Blender.blend` open and Blender Lab
connected on the Windows PC. Stop Blender playback and finish Edit Mode first.
The button includes unsaved edits without saving over the artist file, changing
its active scene/frame/selection, or replacing an installed add-on. A private
snapshot and job logs are retained under `Paint Studio/Blender Imports` in Drive.

The PC runs the exporter in a separate background Blender process. Progress is
shared between clients; closing the browser does not stop the job. The exporter
also evaluates source frames consumed by `00_EDIT` beyond a scene's playback
end, in its isolated copy only. Camera events, edit coverage and all generated
assets must validate before the new manifest replaces the previous one. Failed
jobs retain the last working inputs and can be retried.

The Studio saves paint settings before starting and before automatically loading
the completed inputs. A failed save offers **Load updated Blender** after the
settings are saved. Matching camera configurations retain their styles. Run
**Calculate paths** afterward to prepare the new geometry. This refresh still
exports camera preview points, not every animation frame.

The server uses the existing loopback Blender Lab protocol at port 9876. Server
environment overrides are `CUSTOM_PAINT_BLEND_FILE` (absolute expected artist
file) and `CUSTOM_PAINT_BLENDER_PORT`; browser requests cannot provide paths or
code. Refresh is disabled in isolated test stores. Vite dev and preview both
provide the same-origin endpoint. The job requires Node 22.18 or newer and the
PC to remain awake. Blender must stay available until the snapshot is captured;
the remainder runs independently from the open artist scene.

Each parameter mark stores its Blender source anchors and a timing-independent
camera configuration. Moving the source keyframe or camera marker and re-exporting updates
the mark boundary and end of the previous segment. The renderer holds the mark's
parameters until the next cut; it does not blend styles through a hard cut.

The browser autosaves edited settings by camera configuration, supports loading and
saving `custom-paint-camera-presets/2` files, and reports unmatched saved styles.
For an offline hardware render with those edits, download the preset bank and
pass it back to the source exporter:

```powershell
# The same command as above, with a fresh isolated Blender snapshot and:
# --presets C:\absolute\camera-presets.json
```

The exporter and Studio match camera content before consulting legacy source
anchors. The configuration includes the scene/camera name, authored held and
static controller transforms, parent inverses, constraint placement, lens,
sensor, shift, clipping, DOF and image aspect. Smooth channels, driver-driven
shake, frame numbers, key indices and action/controller names do not enter the
identity. Repeated held configurations share a style even at different cuts.
Numbers match within `max(0.0001, 0.00001 * magnitude)`, including across rounded
hash boundaries. Camera IDs are labels; tolerant content comparison is the
authority for restoring a bank.

Changing known camera content creates a separate style, even if its old source
anchor is unchanged. Recreated/renamed actions and retimed keys can retain styles
when the camera content is equivalent. Controller hierarchy changes can require
reassignment. Older banks without configuration data migrate by their original
anchors; ambiguous or conflicting styles require review. Scene-order `/1`
presets remain refused. No IDs or properties are written into the artist's
scene. The approval renderer's narrow `/2` bank uses its own browser cache and
portable preset file. Full Studio styles use the shared PC Drive store described
in [project-storage.md](project-storage.md).

**Sync occurs on source re-export**, not continuously inside the open Blender
session. `--marks-only` refreshes `marks.json` for inspection without exporting
mesh/lighting caches. A complete export writes new versioned inputs and publishes
`review.json` atomically when ready. Old inputs and completed still runs remain
available, so retiming cannot accidentally reuse a different frame's cached EXR.

To upgrade **existing inputs from their exact original immutable snapshot**
without repainting or re-exporting geometry, pass `--refresh-configurations`.
This requires the same snapshot path, camera events and ranges, retains a private
manifest backup, records a SHA-256 snapshot fingerprint, and rejects a changed
fingerprinted snapshot. New timing or camera edits require a full source export.

## Hardware capture on Windows

The T3 collaborative preview can use SwiftShader. Use the native Chrome capture
runner for offline 4K output instead. It uses a separate, private browser profile,
Direct3D11 and Chromium's `--force-high-performance-gpu` switch. The page records
the actual WebGL renderer and refuses software, unidentified GPUs, or a device
that does not match the required renderer (default: `RTX 5090`). No normal Chrome
preferences, GPU driver settings or Blender files are changed.

```powershell
pnpm exec vite --host 127.0.0.1 --port 5186 --strictPort
# In a second terminal, with the project Python runtime:
python tools/capture_camera_stills.py
```

Use `--chrome ABSOLUTE_CHROME_EXE` if Chrome is installed elsewhere, or
`--require-renderer DEVICE_SUBSTRING` for a different hardware device. The runner
uses a loopback-only sink on port 5177 and restricts its accepted origin to the
capture page. It waits for every planned PNG and validates its dimensions before
publishing `public/camera-review/latest.json`. Each run keeps its own images,
GPU report, checksums, exact settings and per-frame times under
`public/camera-review/runs/`; the isolated profiles stay under `local/`. These
are private ignored assets. Interrupted runs do not replace the latest complete
set. No animation or encoding is triggered.

`/camera-stills.html` is the lightweight phone gallery. It displays the completed
PNG set without loading Three.js, source geometry or a GPU renderer on the phone.
Each image opens at full resolution. Stroke presets remain drafts until Kiha's
visual approval.

Verified on October 26: Chrome reported `NVIDIA GeForce RTX 5090`, Direct3D11,
and completed nine 3840 × 1600 PNGs at 16 film samples in 27.8 seconds including
startup and asset loading. Every PNG was decoded and checked against its saved
dimensions and SHA-256. The gallery was fetched from the Mac mini over Tailscale;
an actual iPhone Safari load remains a user check. This proves the dedicated
capture path, not the GPU used inside T3's independent collaborative preview.

The high-performance switch is defined in
[Chromium's GPU switches](https://chromium.googlesource.com/chromium/src/+/HEAD/gpu/config/gpu_switches.cc).

The expanded 26-mark set was also captured on the RTX 5090. Each still's gallery
entry includes its parameter boundary and source-key references. Each approval
mark starts with a fresh paint engine so an earlier camera's preview or repair
state cannot carry across the cut. `--reverse` renders marks in reverse order for
checking that isolation; it does not reverse the animation or source timeline.
The final forward/reverse check produced 25 byte-identical PNGs out of 26.
Opening mark 173 showed adaptive coverage variation: 1.76% of pixels differed by
more than two RGB levels, with mean absolute RGBA error 0.131/255. Preview
approval and animation temporal coherence remain separate checks.

## Verify camera mark behavior

The main Studio now opens **Simple Blender → 00_EDIT** using Original-demo paint.
The scene-strip row follows the edit's actual start, end and trim offsets. The
diamond rail, camera-mark selector and Previous/Next mark buttons select
camera configurations, including Constant jumps on the camera, its controllers and lens.
The scene selector also exposes every camera scene, including scenes not used in
the edit. Source marks share a style between their source-scene and edit views.

This is the approval stage: one evaluated still per parameter segment, clearly
labeled with its edit and source sample frames. Playback and video export are
unavailable for these sparse previews. The imported clip span covers scene strips;
the edit's underlying movie, music and empty tail are not painted scene clips.
Full frame-by-frame animation and audio export follow approval. No still sequence
is advertised or encoded as the full animation.

Each configuration stores the full Studio settings in the shared PC Drive file.
**Save preset** downloads a portable camera bank, and **Load preset** imports it.
Other devices using the PC app load the shared settings automatically. Timing comes from the latest source export,
while style matching uses source IDs and anchors. Re-export after changing Blender
keys or edit trims; this is snapshot sync, not a live Blender connection.

The exporter includes `editInfo` and each scene strip's `frameStart`, `sourceStart`,
channel and mute state. Mapping is `editFrame = sourceFrame - sourceStart + frameStart`;
do not rescale by the referenced scene's FPS. Samples are selected inside the used
trim. Overlapping clips, reversed/nested scene inputs and camera overrides require
a dedicated export instead of silently guessing their timing or camera.

```powershell
python -m unittest discover -s tests/python -v
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -b --factory-startup --python-exit-code 1 --python tests/blender/camera_marks.py
pnpm build
pnpm test
```

The Blender fixture checks layered action slots, parent and lens jumps, inactive
cameras, equivalent quaternion keys, source retiming and scaled NLA strips in a
separate empty process. It never opens or saves an artist file.

## Studio timeline and grid

Use **Timeline / Grid** in the Studio toolbar. Grid shows one browser-painted
thumbnail for every camera point in the full edit. The
**Columns** input accepts 1–6; one column fits the complete image into the
available preview area with `object-fit: contain`. Selecting a card updates the
same paint controls as the timeline. Repeated camera IDs share styles.

Selecting a camera point sets **Copy camera / Paste camera** to copy all layer,
scene, project, post and visibility settings. Selecting a layer in the sidebar
sets **Copy layer / Paste layer** to copy that layer's effective paint controls,
including inherited values. Select another layer to paste, for example Red to
Black. Layer paste retains the destination source metadata, other layers, post
and visibility. Both modes use **Ctrl+C / Ctrl+V** on Windows and **Cmd+C /
Cmd+V** on macOS. The toolbar names the active copy/paste target. A layer clipboard
can only paste onto a layer; a camera clipboard can only paste onto a camera.
Ordinary text/input editing keeps its normal shortcuts. Arrow keys navigate;
Up/Down move a grid row, Page Up/Down move one camera, and Home/End select the
first/last point. Rapid requests commit only the latest frame, and a clipboard
read cannot paste onto a different camera or layer if selection changes in the meantime.

The Studio's portable bank remains `custom-paint-studio-marks/1`, with optional camera
configuration metadata for backward compatibility. **Save preset / Load
preset** downloads/restores the full bank. Authored Studio state now autosaves
to the PC's shared Google Drive file; see [project-storage.md](project-storage.md).
Browser storage is a recovery copy. The separate approval renderer uses
the narrower `/2` stroke-only bank. Both match configuration content; these are
different preset formats. Unmatched styles stay in the bank; conflicting styles
are reported rather than silently selected. Unreadable existing browser data is
kept instead of overwritten by startup defaults.

Grid painting is lazy, prioritizes the selected/visible cards, and uses one
separate paint renderer with the real original atlas and evaluated source inputs.
Grid images always render at the same 4096 px width and film sample count as
the 4K PNG export (3 samples for every input). Column count only
changes CSS fitting; one column fits the complete image without cropping. No reference
PNG or Blender final render supplies thumbnail pixels.

### Calculate paths

After exporting updated Blender camera inputs and refreshing the Studio, click
**Calculate paths**. This prepares every camera point at the fixed 4096 px
render width and render density. It captures the evaluated GPU stroke states, visible
instance order and ribbon paths using the real source inputs and current paint
settings. It does not change the live Blender scene or export new source inputs.
Progress and a **Stop calculation** button remain available. Paint styles are
captured when the calculation starts; the calculation does not alter them.

Artifacts are compressed in the PC Drive `Paint Studio/geometry-cache` folder
and served to other devices. The cache uses up to 2 GiB of compressed disk data
and 64 MiB of per-tab artifact memory, removing old derived entries as needed.
New pages/devices can reuse PC results. Repeating Calculate reuses matching
entries. This is separate from the browser's raster-thumbnail cache below.

Keys include actual geometry/lighting content, evaluated camera, source depth,
layer, path settings, seed/frame when randomized, output size and density mode.
Changing those inputs rebuilds the affected entries. Post effects, layer
visibility and draw-only color/canvas/bump changes retain reusable paths.
On a miss, normal live generation remains available. Optional native topology
exports additionally cache CPU visibility, mesh contours and seed placement;
those calculations run in a worker. Existing Simple Blender exports work
without requiring topology files. Shader rasterization, source-buffer uploads
and final painting still run on the viewing device.

Full-resolution raster caching uses 64 MiB of memory and up to 512 MiB/192
IndexedDB entries, keeping the camera set reusable at 4K.
Offscreen image URLs are released. Keys include the versioned source inputs,
camera/sample data, complete style, visibility, size and quality, so editing a
style or re-exporting inputs cannot reuse old pixels. Cached thumbnails can
cover a timeline seek while its live frame loads. Source requests deduplicate;
the Simple Blender source cache is bounded to 192 MiB and decoded EXR pixels to
128 MiB. Each frame still owns its GPU textures, preventing reuse of disposed
textures. Raster cache failures fall back to the current session. Authored Studio
settings use PC/Drive persistence; browser recovery remains available while the
PC is unavailable. Timing sync still requires a Blender source re-export.

Slider inputs apply the latest value every 16 ms instead of waiting for a pause
in dragging. Base stroke size edits retain the same seed textures; density,
seed, source changes and the curve safety budget still rebuild them as needed.
The selected grid card hosts the live 4K canvas, just like Timeline. Other cards
use cached images; their background painting yields during editing, and
superseded thumbnail jobs cancel between samples.

Previews progressively refine to the same 3 film samples and MSAA mode as the
Studio PNG export. The footer distinguishes **Refining** from **Final quality**.
Post controls reuse the accumulated linear image without repainting strokes.
Settled 4K frames automatically populate the shared grid/timeline raster cache;
cached camera images remain visible until the live frame finishes refining.
Grid and timeline use the same edit-frame seed when Random Seed Per Frame is on.
No lower-resolution path calculations or reduced-density strokes are used.

The **Main · Red + Black** paint layer includes both named hero rigs; **Crowd**
contains only the procedural/authored crowd. Old camera inputs are upgraded in
memory by their scoped object names, so this works after a page refresh without
re-exporting Blender. Future exports assign Black to Main directly. Geometry and
lighting files, camera identities and saved paint presets remain unchanged.
Role changes invalidate derived caches and old depth groups are recalculated;
the two heroes retain separate contour boundaries and their source colors.

## Ending hand bleed (camera point 30)

The Together camera in SH030_Exit / SH030_Ending has a pigment-only black bleed
attached to Red's original right-hand bone. Timing uses Blender **source** frames:
it begins at 685, grows along Red's right hand and arm until 797, then retracts over 797–826 and is
fully gone at 826. The evaluated hand position follows the animated rig on every
exported frame. Fresh imports also carry three feathered anatomical capsules
following the hand, forearm and upper arm. They stop pigment at the shoulder and
keep the torso, head, other arm and legs red. Legacy snapshots without arm bounds
retain their original influence until refreshed. No sphere is added to geometry, lighting, labels, visibility or
path generation. Each stroke samples one feathered, slightly varied influence
at its source anchor, so the entire stroke changes pigment instead of being
cut by a circular pixel mask. Black, crowd and background partitions are excluded.

Select point 30 and use **Bleed timing preview · held pose** to inspect the color
animation on the current cached pose. **Use frame timing** restores its actual
source timing; the ordinary point-30 still is after recovery. This preview changes
pigment only, reuses the existing stroke paths, and never replaces the normal
cached thumbnails or saved camera style. Clip exports always use the real source
frame and animated pose, independent of the preview slider. Fresh Blender imports
carry the hand attachment automatically; the existing cache has been upgraded
without changing mesh/lighting assets or camera IDs.

```powershell
node tests/browser/camera-grid.mjs http://127.0.0.1:5187 --hand-bleed-only
```

The isolated GPU test checks growth, recovery, exact path-buffer hashes and path
calculation counts on the original source assets. Source 826 must restore the
original pigment image (within GPU byte rounding).

## Export one camera point as an animated clip

Blender imports exclude the named Ground/Floor meshes in the isolated exporter,
before both raw lighting renders and geometry extraction. They never enter the
paint inputs or clip exports. The original blend and its floor remain intact;
floor datablocks stay available to procedural crowd dependencies in the export
copy. Use **Refresh from Blender** to update previously cached inputs.

Select a camera point in the grid or timeline, then click **Export camera clip**.
Studio exports every frame from that point's first through last edit frame,
inclusive, at the original 00_EDIT FPS. The result is a painted MP4, 4096 px wide,
with the same three paint samples as Studio. The height fits the source aspect;
MP4 adds at most one bottom padding row to satisfy its even-dimension format.
The selected point's complete paint style (all layers, visibility and post) is
captured when export starts. Music from 00_EDIT is mixed for exactly that range.

SH010 is intentionally static per camera point. It evaluates and paints only
that point's representative Studio frame once, then holds the painted image
for the entire range. This also freezes any per-frame paint seed to the preview
frame. The MP4 still contains every output frame at the original FPS, with the
same duration and continuous aligned music. SH020, SH030 and other scenes
continue evaluating and painting every frame. Progress and verification receipts
distinguish painted frames from output frames.

This uses the **last imported Blender snapshot**. Click **Refresh from Blender**
first to include subsequent Blender edits. Export never touches the live scene,
installs an add-on, or writes over an original blend. A PC job makes its own
snapshot copy, evaluates animated geometry and raw lighting for each source
frame, and paints with the original brush in isolated hardware Chromium.
It does not turn the sparse camera approval stills into a slideshow.

The PC keeps rendering if you switch points, edit styles, or close/reload Studio.
Progress, **Cancel clip**, and **Download camera clip** are shared across devices.
Keep the PC and app server running. Only one camera clip runs at once; completed
MP4s and job receipts remain under `Paint Studio/Camera Clips` in the configured
private PC/Drive data folder. Only the latest clip is shown in the download UI.
Source inputs use one-frame acknowledgements, so temporary mesh/EXR disk usage
does not grow with the clip's length. MP4 is published only after decoding it and
checking that every expected frame is present. Interrupted workers release their
lock on the next status/start check; partial videos are never offered as complete.

For the real GPU clip test, also set `CUSTOM_PAINT_CLIP_TEST=1` on the isolated
test server, then run:

```powershell
node tests/browser/camera-grid.mjs http://127.0.0.1:5187 --camera-clip-only
```

It checks cancellation, a ten-frame SH010 hold painted only once, Studio paint pixels
at its approval frame (within one byte of GPU rounding), original FPS, music, download, reloading/switching points
while exporting, and preservation of the imported source. Generated files and
evidence stay in ignored `local/` folders.

## Hardware end-to-end check (Studio)

The main Studio opens only Simple Blender's full `00_EDIT`. Demo libraries,
individual source scenes, animation/glTF import and Compare are no longer Studio
options. Paint/Source and Timeline/Grid remain. All Studio previews, cached
seek images and PNG exports use fixed 4K (4096 px wide) and render density.
Resolution/density selectors and modifier-key export size overrides are removed.
Legacy preferences are accepted but normalized to full render resolution/density.

Dragging the timeline temporarily shows only the raw source lighting at the same
full 4K output size. This route reads no geometry, topology, seeds or stroke-path
artifacts and does not change the saved Paint/Source view. Rapid moves discard
stale image loads. Releasing the pointer, finishing a keyboard scrub, cancelling
the drag or leaving the slider paints only the final selected camera point;
the last source image remains visible while that paint frame loads.

With the real private camera inputs present, start an isolated test store:

```powershell
$env:CUSTOM_PAINT_DATA_DIR = Join-Path $PWD ('local/ui-test-' + [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())
$env:CUSTOM_PAINT_TEST_STORE = '1'
pnpm exec vite --host 127.0.0.1 --port 5187 --strictPort
# In a second terminal:
node tests/browser/camera-grid.mjs http://127.0.0.1:5187
# Focused checks, using the same isolated store and private source inputs:
node tests/browser/camera-grid.mjs http://127.0.0.1:5187 --preview-only
node tests/browser/camera-grid.mjs http://127.0.0.1:5187 --scrub-only
```

The runner follows the isolated Windows hardware Chrome setup above. It requires
the RTX 5090, uses a separate profile, and keeps screenshots/reports under
ignored `local/camera-review/e2e/`. It tests visible thumbnails and captions,
one-column fit, actual pixel changes after editing a cached style, button and
keyboard copy/paste (including post and visibility), rapid seeks, portable bank
download/upload, reload persistence, disk-cache reuse, lazy scrolling, the fixed
full-edit input, fixed 4K output and narrow-screen desktop emulation. The preview
checks compare decoded RGBA pixels against real 3-sample exports, verify live
slider updates in both views, and check seed/post-processing reuse.
It disables system-clipboard access in its own browser to exercise the in-app
fallback without replacing the artist's Windows clipboard.

The browser retime case changes timing/anchor metadata only inside that isolated
browser; it does not modify artist files or cached source buffers. The separate
Blender fixture proves equivalent configurations from actual retimed and renamed
actions, conversion noise, repeated poses, shake, and changed lens/name/constraint
placement. This verifies snapshot-to-browser linking, not a live Blender sync or
physical iPhone Safari connectivity.

Verified on the Windows PC on 2026-11-03: `pnpm build`, all 74 Node tests,
six Python tests, both real-Blender fixture groups, and the hardware browser
workflow passed. The existing 26-point private export was upgraded in place
with a retained manifest backup; its mesh/lighting inputs and live Blender file
were unchanged. Hardware Chrome reported RTX 5090 / Direct3D11, displayed the
22-point edit plus unused source scenes, and restored previews after reload with
two disk-cache hits and zero repaint requests at that checkpoint. The final
private evidence is `local/camera-review/e2e/2026-11-02T15-27-21-740Z/report.json`.
