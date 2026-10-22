# Blender Master workflow

In Blender's CSC Bridge tab, leave the mode on **Automatic · Blender Master**.
Select one character mesh or its armature and click **Send / Update Character**.
The bridge includes its visible skinned meshes, creates a Mixamo control rig and
AutoPosing on first send, then updates that character's animation on later sends.
Other scene objects are excluded automatically.

Keep the original Blender armature selected when clicking **Import Action**.
The result is a new action; the previous Blender action is retained. Automatic
returns apply edits relative to the saved Cascadeur baseline so the native rig
conversion's pose offsets are not baked into the Blender source. Do not change
the character's skeleton in Cascadeur. Send again after changing the source rig.

Working scenes, baseline FBXs, metadata, and pre-update scene copies are saved
under `Cascadeur Bridge/Characters` in the user's application data directory.
The .casc file retains the Cascadeur setup across application restarts. The
baseline file must remain beside its metadata for an automatic return.

Automatic setup currently supports Mixamo humanoids. Other skeletons retain the
manual import modes. Tested with Blender 5.2.1 and Cascadeur 2026.2.3 on macOS.
These local patches are based on Cascadeur Bridge 1.1.0; reinstalling the upstream
add-on or replacing Cascadeur may require reinstalling the packaged bridge files.
