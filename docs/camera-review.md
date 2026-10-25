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

The exporter discovers `SH*` scenes and camera-bound timeline markers, including
returns to a previous camera. It samples the middle of each segment and proposes
stroke sizes from the projected character height. These are initial presets for
visual review, not approved settings. Camera movement or stepped transform keys
within one segment can require additional frames and tuning before final video
rendering. Camera markers alone do not prove all framing changes are covered.

Geometry Nodes crowds are realized only in the isolated process. Meshes and
normals are evaluated at render detail; Blender supplies unpainted linear lighting.
Three.js generates final strokes. The baseline `public/shot` stays intact. Raw
buffers, snapshots, presets and stills remain private and ignored by Git.

The October 26 inspection found nine marker-defined camera segments across
Opening, Running, Exit and Dance. Dance is absent from `00_EDIT`; the edit also
trims Opening. Review all authored cameras now, then confirm the intended edit
and timing before exporting an animation. The first automated attempt used
SwiftShader in T3 preview and did not finish the still set; native Chrome UI
access stopped because Computer Use could not determine its URL. No visual
approval or full animation render has occurred.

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
capture page. It waits for all nine PNGs and validates their dimensions before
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
