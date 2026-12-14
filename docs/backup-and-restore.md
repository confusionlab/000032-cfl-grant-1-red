# Backup and restore

GitHub contains the Studio application, shaders, Blender add-on source snapshot,
export/capture tools, tests, documentation and dependency lockfile:
https://github.com/confusionlab/000032-cfl-grant-1-red

Large source assets and private project material stay out of Git. The complete
2026-10-20 archive is in the project's private Google Drive folder:
https://drive.google.com/drive/folders/1AxvIIe1dknfw0urDbYlTHPM_oSf4HkAQ

The archive covers these original locations, using logical names so restoration
does not depend on the original drive letters:

- `repo`: the local Code checkout, including all `public/` caches, `local/`
  research and snapshots, comparison artifacts, and the Blender Python source.
- `workspace`: the original Codex workspace with Blender implementation scripts,
  diagnostics, tests and work logs.
- `drive_project`: the original mapped Drive project, including the Custom Paint
  scenes, linked libraries, original Blender demos, backups and Test Render files.

`node_modules`, `dist`, Python bytecode and `.git` internals are omitted because
they can be regenerated. Git history is preserved separately in `repository.bundle`.
Google Docs `.gdoc` virtual pointers are not readable local binaries; the native
documents remain in Drive and are listed separately in `native-documents.json`.
The backup does not include browser profile data or unsaved browser controls.
Use Studio's Save preset button to persist controls changed in the browser.

Download the entire backup folder, including `manifest.json`, `transport.json`,
`project_backup.py`, all `data-*` files and `repository.bundle`. Keep the
`Pieces-01`, `Pieces-02` and `Pieces-03` subfolders; the helper locates their files
automatically. Files above
the connector's 100 MiB limit are split into pieces of at most 80 MiB.
The `join` command reassembles them and verifies their SHA-256 checksums.
`cloud-verification.json`
records the uploaded file IDs and sizes. The manifest maps every original file
to SHA-256 chunks in ordinary ZIP archives, storing repeated content once.
The Python helper needs only the standard library, without installed packages.

```powershell
python project_backup.py join C:\Backups\CFL-2026-10-20
python project_backup.py verify C:\Backups\CFL-2026-10-20
python project_backup.py restore C:\Backups\CFL-2026-10-20 --output C:\Restored\CFL
```

The output directory must not already exist. Restore verifies every reconstructed
file against its original SHA-256 and never writes over the original roots.
Use `--only-root repo` to restore only the Studio checkout and its assets.

Restore into an ordinary folder first. Set up the working checkout from GitHub
or `git clone repository.bundle`, copy restored `repo/public`, `repo/local` and
`repo/artifacts` there, run `pnpm install --frozen-lockfile`, then `pnpm test` and
`pnpm build`. Launch with `Start-CustomPaint.ps1`. For Blender, restore the whole
Custom Paint folder together so its relative library references remain intact.
Original source/driver files may also contain machine-specific paths; review
those before regenerating assets on a different computer.

The original S013/S015 acceptance and the original-demo S030 comparisons remain
separate. Backing up a visual checkpoint does not mark its fidelity as accepted.

## Testing a streamed cache

When the complete private cache cannot fit on disk, the same integration assertions can read asset bytes from an archive-backed server:

```sh
CUSTOM_PAINT_ANIMATION_ASSETS=http://127.0.0.1:5179/animation/ pnpm test
```

The local `public/animation/original.json` is still required. The server must return the actual original source binaries and EXRs at their manifest paths. HTTP failures fail the test; geometry is checked for finite positions/normals and lighting dimensions are checked. With the full local restore, omit the environment variable. This option does not skip the complete-cache integration test.

New render-source exports preserve Blender's float camera inverse. To upgrade older camera metadata without touching an artist scene, run `tools/complete_camera_matrices.py` inside Blender with separate `--manifest` and `--output` paths, retain the input manifest, then use the generated manifest with the same original cache files. The tool refuses to overwrite its input.
