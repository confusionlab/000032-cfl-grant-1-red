# Current Blender–Cascadeur bridge: upstream 1.1.0

On 2026-10-26 Kiha requested reverting the installed custom workflow to the
unmodified upstream **Cascadeur Bridge for Blender 1.1.0**, by Aron Nemeth:
<https://github.com/arcsikex/cascadeur_bridge/releases/tag/1.1.0>.
The release asset is `cascadeur_bridge.zip`. This is the upstream third-party
bridge, not a claim that it is maintained by the Cascadeur application vendor.

## Active Windows setup

- Blender 5.2.2 LTS: upstream `cascadeur_bridge` 1.1.0 enabled.
- Use the standard **CSC Bridge** sidebar panel and its model/scene/animation
  transfer controls. The custom Simple Blender scene buttons are disabled.
- The custom `cascadeur_scene_bridge` companion is removed from the active
  add-ons directory and retained in the restore backup.
- Both sides use the upstream release's port 48152 and matching native scripts.
- The configured executable remains the writable Cascadeur 2026.2.3 copy at
  `%LOCALAPPDATA%\Programs\Cascadeur-Scene-Bridge-2026.2.3\cascadeur.exe`.
  Its folder name is historical; its active bridge scripts are now upstream.
  The Program Files Cascadeur installation was not changed.

The local restore backup is under Blender's user configuration:
`cascadeur-official-restore-backups/20261026-080753/`. It contains the prior
preferences, both custom add-ons, and prior native command files. Custom
`bridge_workflow.py` and `cascadeur_scene.py` commands were moved out of the
active native commands directory. Installed upstream Python files must remain
unmodified; do not overlay the repository's patched add-on snapshot onto them.

## Setup on another computer

Download the upstream release above. Back up the current Blender preferences,
bridge add-ons, and Cascadeur native bridge scripts first. Finish or cancel
pending bridge transfers before replacing the add-on. Disable the custom scene
companion, install and enable the upstream ZIP, set the Cascadeur executable,
then use its **Install Requirements** button to install matching native scripts.
Choose a writable application copy if Program Files permissions prevent that.

Do not run `tools/install_cascadeur_bridge.py` for this setup: it reinstalls the
custom workflow. The older PC and scene-bridge guides describe that archived
workflow, not the current default. Keep their sources for recovery; reinstall
them only if Kiha requests it.

Preserve all private `.blend`, `.casc`, transfer folders, and artist edits. The
upstream bridge does not provide our per-shot project management, automatic
Mixamo preprocessing, or existing-action overwrite guarantees. Use its standard
transfer options intentionally; test character transfers in copies first.

## Verification and limits

Verified on Windows with Blender 5.2.2 LTS and Cascadeur 2026.2.3:

- Unmodified upstream add-on registration in a separate background Blender.
- Live Blender enablement, saved preferences, and disabled companion.
- The open artist file's object/action/scene identities and unsaved state were
  unchanged during installation; no creative source file was saved.
- A disposable animated cube exported through upstream Blender code, imported
  through upstream Cascadeur commands, exported back, and imported in a separate
  background Blender process.

An immediate return request after native import timed out. A separate retry
after the application settled succeeded. This verifies basic transport, not a
complete rigged-character round trip or a fix for Cascadeur playback performance.
Upstream's release documentation targets older Blender/Cascadeur versions.
