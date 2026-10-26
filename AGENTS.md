The browser application is in src/. Blender source in blender/addons/custom_paint
is a reference snapshot of version 0.3.7; copying it here did not deploy a new
Blender extension. Do not silently replace the active installed add-on or edit
the artist's live scene when working on this browser application.

Use the real original brush and source assets for fidelity comparisons. Never
substitute generated imagery or the final Blender render for the browser paint
output. Reference PNGs may appear only as clearly labeled comparison images.

Run pnpm build and pnpm test. Test asset integration after exporting public/shot.
Preserve originals and current artist edits; exporters run in isolated copies and
must never save over source blend files. Keep generated/large/private assets out
of Git, retain attribution, and do not push or deploy without user instructions.

<!-- project-manager:publishing -->
After completing a coding task, commit your changes and push to origin/main by default, unless the user explicitly requests another branch or workflow. Preserve unrelated changes. Never force-push. If committing or pushing is blocked, explain what remains unpublished.
<!-- /project-manager:publishing -->

For the current Blender/Cascadeur setup, follow
`docs/cascadeur-official-bridge.md`: Kiha reverted the installed bridge to
unmodified upstream 1.2.0 from `nemethar/cascadeur-bridge` and disabled the custom
scene companion on 2026-10-26.
Kiha subsequently requested the separate two-button `animation_roundtrip`
companion. Follow `docs/animation-roundtrip.md` for that active automation; keep
upstream 1.2.0 unmodified. Do not confuse it with the historical scene companion.
Do not silently reinstall the custom workflow. Its historical setup is in
`docs/cascadeur-pc-setup.md` and `docs/cascadeur-scene-bridge.md`.
The historical custom add-ons and installer remain in the repo for recovery.
Preserve existing Cascadeur animation: open existing projects without exporting
over them to test setup.
Creative files and transfer data live in private Drive, not GitHub. Use the
metadata relocation tool when moving the complete project between computers.

For Windows development pages that Kiha will open from another tailnet device,
use the reusable launcher and setup in `docs/windows-tailnet-development.md`.
Verify access from another device before claiming an iPhone URL works. Report
pending administrator setup separately from tested connectivity.

Camera changes include Constant-interpolation jumps of an active camera,
its controllers and lens, as well as camera-switch markers. Keep paint parameter
marks anchored to those source events when retiming; do not key presets by
segment order or stale frame numbers. See `docs/camera-review.md` for export sync.
