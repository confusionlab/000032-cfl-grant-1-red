# Original demo animation review

The Dance and Kiss review uses the original demo's `dance` (1–80) and `hug`
(46–137) scenes from `Demo/Migrated Test System/reference/confusion_grant_03.blend`.
Both are authored at 6 fps and 2770×1080. Timing and camera transforms are
preserved. The two shots together contain 172 distinct frames, 28⅔ seconds.

## Data boundary

Blender evaluates the original rigs, GN crowd instances, GN-combined kiss meshes,
procedural shadows and animated camera at each source frame. The exporter realizes
instances only in its isolated process, classifies material regions into Red,
Black/crowd and Shadow, and exports world-space positions and smooth normals.
Triangles outside the camera's overscan are culled. No painted geometry is
exported. Original unpainted Blender lighting is saved as linear half-float EXR.
This retains the source lighting without translating its shader graph to glTF.

Three.js rasterizes mesh labels/normals, builds continuous source BVHs and the
shared contour guide, then generates strokes and adaptive coverage independently
for every frame. The original brush atlas, accepted S013 shader behavior and
project settings are used. The background remains a painted layer. The final
Blender painted image is never an animation input.

This is an offline geometry cache workflow, rather than realtime rig playback.
It supports changing topology and the existing GN shadow animation. Cached
sources must be re-exported after changing Blender animation or geometry.

## Reproduce

1. Run Blender in the background with `tools/export_demo_sequence.py -- --source
   ABSOLUTE_BLEND --output public/animation`. It never saves a blend file. For
   representative frames first, add `--preview`. `--geometry-only` reuses existing
   raw lighting exports. Generated caches are private and ignored by Git.
2. Install `tools/video-requirements.txt` into the local Python runtime and run
   `python tools/capture_video.py`. The frame sink binds only to 127.0.0.1:5174
   and accepts the local app origin 127.0.0.1:5173. It controls no browser.
3. Run the Vite app at port 5173 and open `/animation.html`. Preview the two shots,
   then choose **Render full sequence**. The browser renders each deterministic
   frame at 4096×1597 with 16 film samples and sends its actual PNG to the sink.
   **Stop after frame** preserves completed output. Keep the tab open while
   rendering; this is an offline job and browser GPU throttling affects speed.
4. The sink writes `local/video/frames`, then encodes the individual shots and
   `CustomPaint_Dance_and_Kiss_4K.mp4` using H.264 CRF 14. Encoded dimensions are
   4096×1598 (one padding row for YUV 4:2:0), 24 fps with each original 6 fps
   frame held four times. No optical flow or invented in-between motion is used.
5. Review `local/video/manifest.json`, decode the encoded video and inspect
   representative frames before uploading to the private Drive snapshot folder.

`python tools/capture_video.py --encode-only` re-encodes a completed sequence
without rerendering its paint. Delivery uses explicit BT.709 matrix metadata.
`tools/review_video.py` verifies full decoding and six frame comparisons;
`tools/finalize_animation.py` records input/output checksums and preview
reproduction. `tools/make_animation_review.py` creates the local playable
`/review/` page with the observed Drive links.

The videos have no audio because these scene files do not supply an audio edit.
This review checks the real animated scene in the port; static S013 visual
acceptance is separate from judging temporal coherence in the new video.
