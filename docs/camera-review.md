# Simple Blender camera approval

`/camera-review.html` is a separate approval page using the established paint
engine and original oil atlas. It does not render a video. Character width,
length and density are stored independently for each camera segment. The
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

Each parameter mark stores its Blender source anchors and a timing-independent
identity. Moving the source keyframe or camera marker and re-exporting updates
the mark boundary and end of the previous segment. The renderer holds the mark's
parameters until the next cut; it does not blend styles through a hard cut.

The browser autosaves edited settings by source anchor, supports loading and
saving `custom-paint-camera-presets/2` files, and reports unmatched saved styles.
For an offline hardware render with those edits, download the preset bank and
pass it back to the source exporter:

```powershell
# The same command as above, with a fresh isolated Blender snapshot and:
# --presets C:\absolute\camera-presets.json
```

The exporter matches presets to the new marks by identity/anchor, not by old
frame numbers or segment order. Scene-order `/1` presets are refused instead of
silently assigning their parameters to newly inserted shots. Multiple matching
styles also require review. Renaming source actions/controllers, replacing keyed
poses, or inserting identical duplicate poses can change an anchor identity and
require reassignment; no IDs or custom properties are written into the artist's
scene. Save the preset file before switching devices/browsers: local autosaves
are browser-specific, while the downloaded bank is portable.

**Sync occurs on source re-export**, not continuously inside the open Blender
session. `--marks-only` refreshes `marks.json` for inspection without exporting
mesh/lighting caches. A complete export writes new versioned inputs and publishes
`review.json` atomically when ready. Old inputs and completed still runs remain
available, so retiming cannot accidentally reuse a different frame's cached EXR.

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
diamond rail, camera-mark selector and Previous/Next mark buttons select separate
camera styles, including Constant jumps on the camera, its controllers and lens.
The scene selector also exposes every camera scene, including scenes not used in
the edit. Source marks share a style between their source-scene and edit views.

This is the approval stage: one evaluated still per parameter segment, clearly
labeled with its edit and source sample frames. Playback and video export are
unavailable for these sparse previews. The imported clip span covers scene strips;
the edit's underlying movie, music and empty tail are not painted scene clips.
Full frame-by-frame animation and audio export follow approval. No still sequence
is advertised or encoded as the full animation.

Each mark stores the full Studio settings locally in this browser. **Save preset**
on a camera mark downloads the complete saved camera style bank, and **Load preset**
restores it on another browser/device. Timing comes from the latest source export,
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
