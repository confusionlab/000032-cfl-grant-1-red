# Cascadeur Scene Bridge

> Archived custom workflow; disabled in the active Windows installation at
> Kiha's request on 2026-10-26. See [the current upstream setup](cascadeur-official-bridge.md).

Blender sidebar → **Simple Blender → Cascadeur**.

- **Export** sends the current scene's skinned characters and perspective cameras together, creates their
  Mixamo AutoPosing rigs on first use, saves one `.casc` project for that shot,
  and opens Cascadeur. Subsequent exports replace animation in that project.
- **Import** opens that shot's saved Cascadeur project if necessary, saves its
  current edits, and replaces pose keys in the existing Blender timeline actions.
  It does not add characters, NLA strips, or alternate actions. A character with
  no action receives its first timeline action.
  Hidden Cascadeur tracks are temporarily included in the return FBX, then their
  visibility is restored. Hiding Black while working on Red no longer causes a
  missing-skeleton error. Long shots can take several minutes to evaluate and
  write all pose keys; the buttons stay disabled until the transfer completes.
  Pose keys are written in bulk per curve to avoid repeated scene evaluation
  for every key. Existing action identities and out-of-range keys are retained.
- **Open** beside a scene opens its existing `.casc` without exporting Blender
  motion or importing animation.
- **Export All Scenes** prepares every scene containing skinned characters,
  excluding `00_EDIT`, `01_ASSETS`, and equivalent Assets/Edit scene names.

Save the `.blend` once first. Generated files live alongside it:

```text
Simple Blender.blend
Simple Blender - Cascadeur/
  SH030_Exit-<identity>/
    SH030_Exit.casc
    scene.json
    Transfers/<revision>/
      animation.fbx
      rest.fbx
      source.npz
      baseline.fbx
      return.fbx
    Backups/
      <previous Cascadeur projects>.casc
      Blender actions-<timestamp>.blend
```

Keep the folder with the `.blend`; the baseline and source samples are needed
to cancel rig-conversion offsets and make repeated imports absolute. Each
successful export establishes a fresh baseline. Previous transfer revisions
and pre-overwrite backups are retained. The add-on never saves over the artist's
`.blend`. Save the Blender file normally after an import to keep the animation.
Exports bake disposable rigs, meshes, and cameras and restore the original frame,
mode, selection, actions, and scene. Cameras include evaluated world movement
(including parents and constraints) and animated focal length. Existing shot
projects receive missing cameras on their next Export; later exports update
the same camera objects. Cameras removed from Blender are removed from the
bridge's managed camera set on the next Export. Lights, scenery, and the master
edit are not transferred. Blender's Import button continues to replace character
pose animation; the original Blender cameras remain the shot's authoring source.

Transfer samples are kept separate from authoring keys in Cascadeur. Exports
retain the source key times on the corresponding body/camera tracks and use
Fixed interpolation for the sampled in-between motion. Static tracks keep the
two boundary keys required by Fixed interpolation instead of receiving a key on
every scene frame, and empty tracks are removed. A collapsed folder can still display “Mixed” when
its children have different key/interpolation layouts; this is a timeline
summary, not an additional pose. Re-export older projects to apply this layout.

Both Red and Black are included when their rigs and skinned meshes belong to
the scene and are enabled for rendering. Viewport hiding does not remove a
character from the transfer. Render-hidden rigs/meshes are excluded. Namespaced
copies prevent identical Mixamo bone names from colliding.

Automatic preprocessing currently requires Mixamo humanoid FK skeletons.
Bone constraints, active NLA tracks, linked actions, and actions shared with
another character require preparation before timeline overwrite. Changing
the source frame range requires a new export. Changing the frame rate,
character roster, or skeleton requires archiving the shot's generated folder
and exporting a new setup. Renaming a scene gives it a new folder. Existing
per-character bridge projects are preserved separately.

## Installation

For a new computer, follow [the PC agent setup guide](cascadeur-pc-setup.md).
Both required add-ons are included in this repo, with an installer and a metadata
relocation tool for existing projects.

Requires the installed **Cascadeur Bridge** with its local automatic Mixamo
workflow (`commands/externals/bridge_workflow.py`). This companion adds a new
Blender add-on and a separate Cascadeur command; it does not replace the base
bridge, Custom Paint, or any source `.blend`.

Zip `blender/addons/cascadeur_scene_bridge/`, install the zip in Blender's
Preferences → Add-ons → Install from Disk, and enable **Cascadeur Scene Bridge**.
On first use it copies its command to the Cascadeur path configured in the base
bridge preferences. If updating Cascadeur removes the command, the next use
installs it again. The application folder must be writable by the current user.

Based on the transport and workflow conventions of
[Aron Nemeth's Cascadeur Bridge](https://github.com/arcsikex/cascadeur_bridge).
Licensed GPL-3.0-or-later. Cascadeur's shipped Mixamo quick-rig templates and
Python API are used from the local application; they are not bundled here.

## Verification

`tests/blender/cascadeur_scene_bridge.py` runs in a separate background Blender
process against a recovery copy. It prepares a six-frame, two-character fixture,
checks that export leaves the source object/action counts unchanged, and checks
two identical returns for drift and action identity. The diagnostic transport
`tools/cascadeur_scene_request.py` can send the generated JSON requests through
the same installed Cascadeur command as the Blender panel.

Verified in Blender 5.2.1 and Cascadeur 2026.2.3 on macOS: a two-character shot
at 30 fps with a nonzero start frame, a single-character shot at 12 fps starting
at frame zero, batch export, unchanged returns, changed returns, and repeated
imports retaining the same action identities and object/action counts. Native
scene-file settings and raw ZIP payload preservation also have ordinary Python
tests (`python3 tests/blender/cascadeur_scene_files_test.py`).

`tests/blender/cascadeur_camera_bridge.py` additionally verifies native Cascadeur
camera import, parented movement, animated focal length, and upgrading an existing
character project with multiple cameras. It also checks adding a camera and
removing an obsolete managed camera on a later export.

`tests/blender/cascadeur_sparse_keys.py` compares native FBX exports before and
after key reduction, including a held tail, both characters, all joints, and
camera movement/lens values. The ten-frame fixture removed 106 extra markers;
the maximum world-matrix difference was 0.000023, below the 0.0001 tolerance.
Fixed intervals retain their two boundary keys. Re-export older projects to
apply this layout; opening an existing file alone does not change its keys.

The browser build passed. The current complete suite passed 68 tests, skipped
one, and failed one because its local `public/animation/render-sources/dance/0002.bin`
fixture is absent. Browser code and assets were not changed for this add-on.


## Track organization (0.2.2)

Every export now names the character folders (Red/Black in this project), places
and names each Center of Mass under its owning RigInfo character, separates
shared rig helpers, and groups named camera tracks under Cameras. Empty tracks
and folders are removed. The former Folder0–2 in SH030 were camera tracks.
Organization happens before FBX animation import to avoid re-solving imported
poses when the native editor moves controls between tracks. Open and Import
back to Blender do not silently migrate an existing animated project.

The existing SH030 artist animation was repaired separately using a saved-file
layout migration, with before-repair backups beside its working file. The
migration preserved the complete animation buffer, per-object key timing,
interpolation/settings, and rig graph. A native load comparison of 135 joint,
CoM, and camera transforms across all 2,180 frames measured zero position and
rotation difference. Native re-saving can normalize cached binary values; the
exact migration input is retained in the local repair artifacts as well.
Cascadeur exceeded its 6 GB memory limit during validation and cleared Undo;
project snapshots preserve the artwork, not the Undo stack.

`node --test tests/cascadeur-animation-preservation.test.mjs` checks the saved-file
migration safeguards. The complete browser suite currently has one unrelated
failure: its local dance/0002.bin fixture is missing.

After saving both open documents, Cascadeur was restarted and both were reopened.
Its memory use fell from about 6.7 GB to 3.2 GB, below the configured 6 GB limit.
The working shot reopened with 2,180 frames and the correct CoM tracks.
