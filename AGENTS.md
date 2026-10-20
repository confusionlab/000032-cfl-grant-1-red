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
