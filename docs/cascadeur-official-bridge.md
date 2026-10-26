# Current Blender–Cascadeur bridge: upstream 1.2.0

For everyday blocking/animation, use the installed
[two-button Animation Roundtrip companion](animation-roundtrip.md). It wraps the
unmodified upstream release and replaces the manual sequence described below.
Kiha explicitly requested this separate automation after reverting the old custom
workflow; the historical patched bridge and scene companion remain disabled.

On 2026-10-26 Kiha requested reverting the installed custom workflow to the
unmodified upstream **Cascadeur Bridge for Blender 1.2.0**, by Aron Nemeth:
<https://github.com/nemethar/cascadeur-bridge/releases/tag/1.2.0>.
Use the maintained `nemethar/cascadeur-bridge` repository, not the older
`arcsikex/cascadeur_bridge` repository. The release asset is
`cascadeur_bridge-1.2.0.zip`. This is the upstream third-party
bridge, not a claim that it is maintained by the Cascadeur application vendor.

## Active Windows setup

- Blender 5.2.2 LTS: upstream extension
  `bl_ext.user_default.cascadeur_bridge` 1.2.0 enabled. Its release requires
  Blender 4.4+ and Cascadeur 2026.2+.
- The standard **CSC Bridge** sidebar and its model/scene/animation controls
  remain available for manual transfers. Everyday character animation uses the
  separate **Animation > Blender / Cascadeur** two-button panel. The historical
  custom Simple Blender scene buttons are disabled.
- The custom `cascadeur_scene_bridge` companion is removed from the active
  add-ons directory and retained in the restore backup.
- Both sides use the upstream release's port 53145 and matching native scripts
  under `resources/scripts/python/scripts/blender_bridge` in Cascadeur.
  Legacy bridge scripts under `commands/externals` have been archived.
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
The earlier legacy upstream 1.1.0 installation was replaced with the maintained
1.2.0 extension. Its preferences and legacy files are backed up separately in
`cascadeur-official-restore-backups/20261026-081605/`.

## Setup on another computer

Download the upstream release above. Back up the current Blender preferences,
bridge add-ons, and Cascadeur native bridge scripts first. Finish or cancel
pending bridge transfers before replacing the add-on. Disable the custom scene
companion and legacy add-on, install the upstream ZIP as a Blender extension,
set the Cascadeur executable, then use **Install Automatically** under Cascadeur
Setup to install matching native scripts. The manual instructions copy
`csc_files/blender_bridge` into Cascadeur's `resources/scripts/python/scripts`
directory and require restarting Cascadeur.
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

- Live extension installation and enablement, saved preferences, and disabled
  companion and legacy add-on. All installed Python files and native scripts
  match the unmodified 1.2.0 release.
- The open artist file's object/action/scene identities and unsaved state were
  unchanged during installation; no creative source file was saved.
- A disposable animated cube exported through upstream Blender code, imported
  through upstream Cascadeur commands, exported back, and imported in a separate
  background Blender process.

The 1.2.0 native import and return both succeeded, with four seconds allowed for
Cascadeur to settle between requests. This verifies basic transport, not a
complete rigged-character round trip or a fix for Cascadeur playback performance.

The later [real-character validation](cascadeur-roundtrip-validation.md) passed
the direct Red/Black FBX and Import Action path, including an edited native
pose and repeated imports. It also found the required return-offset setting
and a memory/history blocker in the additional Quick Rig/AutoPosing test.
The initial unmodified manual sequence was not qualified for rigged animation.
Later [companion validation](animation-roundtrip.md#verification-on-this-pc)
passed a calibrated rigged return over the complete 2,180-frame Black shot,
real AutoPosing control edits, repeated imports and conflict protection.
