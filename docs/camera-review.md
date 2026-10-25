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
