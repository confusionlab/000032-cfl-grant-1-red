# Set up the Blender ↔ Cascadeur scene bridge on this PC

> Historical custom workflow. Kiha switched the active Windows installation to
> unmodified upstream Bridge 1.2.0 from `nemethar/cascadeur-bridge` on 2026-10-26. Follow
> [the current upstream setup](cascadeur-official-bridge.md) instead. Do not run
> this custom installer unless Kiha requests restoring the custom workflow.

This is the agent runbook. Everything needed to install the bridge is in this
repository, including the locally patched base dependency. Read this file and
[the workflow](cascadeur-scene-bridge.md), then carry out setup and verification.
Do not assume a conversation from the Mac is available on this PC.

## Intended behavior

Use **Simple Blender → Cascadeur**: Export, Import, Open, Export All Scenes.
One native `.casc` per shot, beside the `.blend`; Assets and Edit are excluded.
Red/Black have named folders and their own Center of Mass tracks. Cameras have
named tracks under Cameras. There are no empty generated folders. Export
replaces Cascadeur animation; Import updates existing Blender character actions
without creating duplicates. The base bridge's separate **Import Action** button
creates a new action: use the companion's Import button for this project.
Perspective cameras travel Blender → Cascadeur; camera edits do not return to
Blender. See the workflow for rig and animation limitations.

## 1. Locate the real PC applications and creative files

1. Pull `origin/main` in this repo's Windows checkout; preserve local changes.
2. Locate installed Blender and Cascadeur executables. Paths below are examples,
   not assumptions. The tested Mac versions were Blender 5.2.1 / Cascadeur 2026.2.3;
   native Windows verification must happen here.
3. Locate the private Drive project's `Main/Simple Blender/Simple Blender.blend`.
   GitHub stores code, not the `.blend`, `.casc`, transfer samples, or artwork.
   Sync/copy the **whole** sibling `Simple Blender - Cascadeur` folder too,
   including `scene.json`, `Transfers`, `source.npz`, baseline FBXs, and Backups.
   Confirm Drive files are downloaded locally before running the bridge.
4. The existing `SH030_Exit.casc` contains artist animation repaired on the Mac.
   Preserve and open it. **Do not Export to apply setup or test the installation**:
   that replaces the existing Cascadeur animation with Blender's animation.
5. Save and close Blender and Cascadeur before replacing their script files.
   Back up current creative files; do not overwrite either from Git or a sample.

## 2. Install both add-ons and the native commands

Sources: `blender/addons/cascadeur_bridge` (patched upstream base, GPL-3.0)
and `blender/addons/cascadeur_scene_bridge` (companion, version 0.2.2).
Do not substitute an upstream download: it lacks our local automatic workflow.

From the repository root, use PowerShell with the actual executable paths:

```powershell
$blenderExe = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
$cascadeurExe = 'C:\Program Files\Cascadeur\cascadeur.exe'
& $blenderExe --background --python tools/install_cascadeur_bridge.py -- --cascadeur $cascadeurExe
```

Do not append a production `.blend` or `--factory-startup`. The installer copies
both add-ons into this Blender version's user scripts, installs the Cascadeur
commands, sets its executable preference, enables both add-ons, and saves user
preferences. It backs up existing add-ons, replaced commands, and preferences
under Blender's user configuration `cascadeur-install-backups/<timestamp>`.
It never opens or saves creative files. Look for `CASCADEUR_INSTALL_OK`; Blender
can exit successfully even when a Python script fails, so inspect its output.

The installer preserves an existing bridge port, or uses 53145 on a fresh PC;
`--port 48152` is available if needed. Both sides must use the same localhost
port. If Program Files denies writes, explain that Windows requires permission
to install the native command files; use the appropriate elevated installation
step. No internet-facing port or broad firewall change is needed.

Alternatively run `python tools/package_cascadeur_scene_bridge.py` for two ZIPs
under `artifacts/cascadeur-scene-bridge`, install both in Blender, configure the
base bridge executable, click Install Requirements, enable the companion, and
restart both applications. The automated installer is preferred.

## 3. Rebind copied metadata paths without changing animation

Saved metadata contains absolute paths from the previous computer. With both
apps closed, run this first as a dry run using the actual Windows `.blend` path:

```powershell
python tools/relocate_cascadeur_projects.py --blend 'D:\My Drive\Projects\000032-cfl-grant-1-red\Main\Simple Blender\Simple Blender.blend'
# After reviewing that all shots point to the copied Windows project:
python tools/relocate_cascadeur_projects.py --blend 'D:\My Drive\Projects\000032-cfl-grant-1-red\Main\Simple Blender\Simple Blender.blend' --apply
```

Keep the original Blender filename and scene folder names. This validates all
shots, backs up changed metadata, and rewrites only the managed path fields in
`scene.json`. It never rewrites `.casc`, animation, or source samples. Missing
baseline/source files mean the transfer folder is incomplete; recover those
files instead of re-exporting the artist animation. `python` may be replaced
with `py -3` on Windows. Run the tool against the folder you intend to use;
avoid simultaneous editing/sync conflicts from the Mac.

## 4. Verify here, without overwriting the artist's work

- Launch Blender normally. Confirm both add-ons enabled and the Simple Blender
  Cascadeur panel visible. Confirm the configured Cascadeur executable.
- Open the existing shot through **Open**. Confirm the repaired Red, Black,
  Cameras folders, correct Center of Mass ownership, and existing animation.
- To verify export/import, make an isolated copy of the `.blend` in a temporary
  folder. Use a short frame range, two characters, and a moving perspective
  camera. Export there; confirm native AutoPosing, named tracks, and camera motion.
  Change a character pose in Cascadeur and Import into the disposable Blender
  copy twice. Confirm the same actions, no new objects, correct character, and
  no accumulating offset. Never use production Export as a connectivity test.
- Check normal selection, AutoPosing, Center of Mass visibility, FPS, and an
  actual edit/Undo in the disposable project. The earlier Mac session exceeded
  a 6 GB limit and lost Undo history; artwork was saved and the app restarted.
  Avoid keeping many large validation copies open.
- Report actual Windows results, versions, and backup locations. A successful
  install script or Mac test is not proof of a Windows animation round trip.

Optional source checks (Node 24 is needed for native Zstandard-file tools):

```powershell
python tests/blender/cascadeur_pc_setup_test.py
python tests/blender/cascadeur_scene_files_test.py
node --test tests/cascadeur-animation-preservation.test.mjs
```

The repo's browser `pnpm build` passes. Its full browser test suite has a known
missing local `public/animation/render-sources/dance/0002.bin` fixture; this is
unrelated to bridge installation. Do not repair unrelated browser work as part
of this setup. Keep private creative files and generated ZIPs out of Git.
