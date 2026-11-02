# Durable Studio state on the Windows PC

The Studio saves its authored state through the PC to this absolute Google Drive
path:

```text
G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Paint Studio\project-state.json
```

The same endpoint serves localhost and the private Tailscale HTTPS address.
Browsers do not need filesystem access or their own Drive mount. The Windows PC
is the writer; the Google Drive desktop application handles its normal cloud
sync. A save acknowledgement confirms the PC filesystem write, not completion
of Google's subsequent upload.

Saved state includes complete camera styles and configuration identities,
project/scene/layer parameters, post effects, layer visibility, non-camera
profiles, grid/timeline preferences, preview quality, selected layer/scope and
last selected scene/camera. Rebuildable raster previews stay in the browser's
bounded cache. Source assets and Blender/Cascadeur files keep their existing
locations and are never modified by the state API.

**Calculate paths** stores reusable stroke geometry separately in
`Paint Studio/geometry-cache` on the PC Drive. These compressed, rebuildable
artifacts are shared with other devices through the PC, with a 2 GiB disk limit.
See [camera-review.md](camera-review.md#calculate-paths) for preparation and
invalidation rules. Authored settings continue to use `project-state.json` and
its revision backups.

## Everyday use

Refresh an existing Studio tab once after this update. Its old camera bank is
copied into a `recovery/…` record on the PC, and styles missing from the shared
bank are migrated. Existing PC styles take priority over a differing older
browser copy; the recovery record preserves that copy. New clients load the PC
bank directly. An unreadable browser bank is retained rather than overwritten.

Changes autosave after a short debounce. The **Saved to Drive** status appears
after the server has written and flushed the file and atomically replaced the
previous state. Expand the status to see the exact file path. **Save to Drive**
flushes pending changes immediately; **Save preset** still downloads a portable
camera bank.

Visible clients check for newer state every three seconds using conditional
reads. Paint changes to the active camera update its controls without stealing
another device's selected camera. Last-used navigation/layout preferences are
restored when opening the app. Browser local storage is a pending-edit recovery
journal and compatibility cache, not the authoritative saved bank. Clearing it
does not remove saved PC parameters.

If the PC/Drive is unavailable, the status says **Not saved to Drive** and the
pending changes are kept in browser recovery. Retry after reconnecting. If two
devices edit the same camera/profile concurrently, the second write stops with
**Save conflict**. Choose **Use saved version** or **Save my draft instead**;
neither happens silently. Different camera/profile records merge independently.
Last-used UI preferences follow the latest interaction.

## Files and recovery

Each successful replacement retains the previous committed state as a compressed
JSON snapshot under `Paint Studio\revisions\`. There is no automatic deletion
of these authored revisions. Keep the PC file, revisions and browser-migration
records with the private project. None belongs in GitHub.

The server uses a cross-process write lock, validates the complete save batch,
checks per-record versions, flushes a unique temporary file, and renames it into
place. A malformed state file blocks writes and is kept unchanged. Retries after
a lost response are idempotent, and a newer edit made during a save stays queued.
For manual recovery, stop the app, preserve the current file, and inspect a
decompressed revision before restoring it. Close/reload clients after a manual
restore. Do not run separate writable servers on different Drive-synced copies;
all devices should use the PC's shared app address.

`CUSTOM_PAINT_DATA_DIR` can explicitly select another absolute server-side data
directory when relocating the project. There is no client-supplied path or
silent fallback to a repository folder if Drive is unavailable. Non-Windows
servers require that explicit setting. Vite development and preview modes both
install the same `/api/project-state` middleware; a static-only host cannot save
to the PC.

## Verification

`tests/project-store.test.mjs` exercises real files and HTTP requests: re-opening
state, compressed history, concurrent writers, stale versions, idempotent retry,
same-origin enforcement, malformed-file preservation, offline journal recovery,
and edits made while a previous save is still in flight. Native camera-unit
stroke lengths such as 4.2 are retained unchanged even though normalized Studio
sliders stop at 4; workload limits remain enforced.

Hardware browser edits must use an isolated server, for example:

```powershell
$env:CUSTOM_PAINT_DATA_DIR = Join-Path (Get-Location) 'local\drive-store-e2e\new-run'
$env:CUSTOM_PAINT_TEST_STORE = '1'
pnpm exec vite --host 127.0.0.1 --port 5187 --strictPort
# In another terminal:
node tests/browser/camera-grid.mjs http://127.0.0.1:5187
```

Use a fresh data directory for each browser test run. The runner refuses the
artist's live Drive store. It clears its browser-local storage before reloading
and verifies that the PC still restores its style, visibility, post settings and
layout. Actual Drive atomic replacement and compressed-backup recovery were
also checked in a separate `Paint Studio\Verification\…` folder; those test
parameters never enter the live `project-state.json`.
