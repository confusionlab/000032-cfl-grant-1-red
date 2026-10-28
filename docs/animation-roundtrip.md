# Two-button Blender / Cascadeur workflow

Installed on Kiha's Windows PC on 2026-10-26. Blender 5.2.2 LTS, Cascadeur
2026.2.3, unmodified upstream `nemethar/cascadeur-bridge` 1.2.0. The separate
**Animation Roundtrip 0.4.3** companion automates the project workflow; it does
not reinstall the historical patched bridge or scene companion.
Updated to support both characters together on 2026-10-27.
Updated with one-way scene music transfer on 2026-10-29.
Updated on 2026-10-29 to preserve shared-mesh skin bindings for Red + Black.
New imports use authored Blender key times as of 2026-10-29.
The sidebar displays the selected character set's linked file and next Send action.

## Everyday use

1. Block in Blender. In Object Mode, select the mesh or armature of **one or both
   characters**. Check that the panel lists the characters you intend to send.
2. Open the viewport sidebar with **N**, choose **Animation**, and click
   the Send button under **Blender / Cascadeur** (its label says **Create** or
   **Open existing**, depending on the link). Wait for **Ready**.
3. Animate in the Cascadeur project it opens. Back in Blender, select the **same
   character(s)** and click **Import Back**. Save Blender normally afterward.

There is no manual FBX export, rig setup, offset entry, file search or native
export step. Import Back saves the managed Cascadeur project automatically.
Both selected characters share one native scene and can be posed together. A
single selection still uses the existing single-character workflow. Selecting a
rig and several of its meshes counts as one character; selection order does not
matter. The displayed frame range always uses Blender's
scene Start/End, including when a shorter playback Preview Range is enabled.
Shorter native animation data returns at its original speed, with the final pose
held through the remainder of the sent scene. A longer return is rejected with
the exact expected/actual frame counts to avoid silently dropping edits. Changing
Cascadeur's playback boundary alone does not extend its actual animation data.
Import Back bakes the entire scene interval; use a separate scene/file for a
separate animation clip. Preview-only
partial returns are intentionally unsupported because pose edits can otherwise
affect interpolation outside a short interval.

Continue editing in Cascadeur and importing back as often as needed. Sending
unchanged Blender animation reopens its existing native project. Each exact
selection set has its own link: selecting only Red does not import a Red+Black
group. Keep both selected when returning their shared scene. If you change
the Blender blocking, Send creates a **new revision** and retains the previous
Cascadeur project. Import Back refuses to replace newer Blender bone edits; send the
new blocking first instead. Do not expect automatic merging of simultaneous
animation edits in both applications.

### See whether Send opens a file or creates one

The linked-file box shows whether `Animation.casc` exists for
the exact current Blender file, scene and selected character set, plus its
revision folder. **Copy file path** copies its full path; **Show folder** opens
that revision's folder. Selecting a rig and its mesh still counts as one
character. Red, Black and Red + Black have independent links.

The Send button identifies its next action:

- **Open existing in Cascadeur**: Blender blocking matches the sent or last
  returned animation. It reuses the linked file and preserves native edits.
- **Create new revision**: Blender animation/placement/timing changed, the link
  predates authored-key imports, or its native file is missing. Older revision
  files and backups are retained. The first transfer says **Create Cascadeur
  project**.
- A missing source snapshot blocks reuse until that backup is restored. An
  unreadable receipt reports an error rather than guessing which file to use.

The prediction refreshes when the selection or relevant Blender data changes.
Fingerprint calculation is cached outside panel drawing and deferred during
playback. Send checks the current data again when clicked. A receipt is a link,
not a scan of every manually saved Cascadeur file on the computer.

If the configured Cascadeur application is already running, Send uses that
instance. Opening another managed transfer saves/backups and closes the previous
managed tab. Unmanaged artist documents stay untouched. The same managed tab is
reused when already open. Only music/edit changes may refresh its managed audio
track and save a backup; new blocking never overwrites an earlier revision.

## Authored keyframes on new imports

New transfers now keep the actual Blender keyframe times instead of treating
every sampled frame as a Cascadeur key. The companion reads bone animation and
armature/parent placement curves before export. Each character's native rig
tracks use that character's key times; Red and Black keep separate schedules.
Start/end poses are included to preserve the full sent interval. Native frame 0
corresponds to the Blender scene's Start frame, with no fps-based rescaling.

The FBX transport still samples poses for rig setup. Immediately after the first
native animation import, the companion uses the captured source times to keep
only those keys and the clip boundaries. It does not guess keys or run Unbaking.
It uses Step for uniformly held source intervals, Linear for uniformly linear
intervals, and Bezier otherwise. Blender handles and mixed per-channel curves
are not copied into Cascadeur, so native in-between motion can differ. Authored
key poses are checked before saving. The return-calibration baseline is exported
after native interpolation is configured, keeping unchanged returns aligned.

The first Send from an older baked link creates a **new revision**. Previous
Cascadeur projects are retained without converting their timelines. Import Back
on an existing link remains available until a new Send replaces that link.
Subframe keys in the sent range stop export with an explicit error rather than
being silently rounded. `manifest.json` records the source times, boundary poses
and native interpolation choices under `keyframes`.

Verified in private copies: a 1,300-frame two-character scene kept 110 Black
and 106 Red key times (including placement/boundary poses); a 41-frame single
character kept five times. Two-character return, repeated return, independent
pose edits and mesh deformation also passed. The artist's existing Blender and
Cascadeur files retained their original hashes during installation and testing.

## What is protected

- Exports and return calculations run in a background Blender copy. Send does
  not save over the artist's `.blend` or change its active action.
- Import creates a separate new action for each selected character. All returned
  skeletons and action slots are validated before assignment. If either source
  changes, or either action cannot be assigned, both characters retain their
  previous actions. Previous actions
  receive Fake User and remain available in Blender's Action Editor. The original
  source action also exists in the revision's `snapshot.blend`.
- Every return uses the original sent snapshot and native calibration baseline,
  rather than adding a delta to the last imported animation. Repeated imports
  therefore do not accumulate drift. Frame alignment is measured automatically.
- For two-character sends, unique bone identities and matching skin groups are
  created only in the disposable copy. Separate native RigInfo ownership keeps
  the two Quick Rigs independent. A manifest maps each returned action to its
  original Blender rig; identical source bone names cannot swap the characters.
  Legacy single-character manifests and links remain supported unchanged.
- Linked Blender mesh data is copied per character in the disposable exporter
  before renaming any bone or weight group. Blender 5 stores group names in
  mesh data: renaming one shared skin previously left the second character's
  weights unmatched even though its skeleton animated correctly. Source meshes
  and their shared data remain unchanged in the artist's Blender file.
- Each revision has its own `Animation.casc`. Before saving a managed native
  project, its last disk version is copied into `Backups`. Switching characters
  saves and closes the previous managed tab to limit memory use. Unmanaged
  native artist projects are never saved, closed or imported over by this command.
- Native requests verify the intended Cascadeur process before changing any
  project, so a second installation cannot silently receive a transfer.
- Bone animation or timing changes during an in-flight return stop assignment. The calculated
  return stays on disk for recovery. Failed jobs leave the previous action active.
- Transfers, source snapshots, logs and backups live in **Animation Transfers**
  beside the creative `.blend`, in private Drive. Keep that entire folder with
  the project. Git ignores transfer folders. Backups are retained, not auto-pruned.

The current qualified input is a local project Mixamo FK character. Constraints,
drivers, active NLA tracks, curve modifiers and other skeletons are rejected
instead of silently baking an unsupported live rig. Geometry/material editing,
camera transfer, arbitrary rig retargeting, stretching clips to fit, and merging
simultaneous edits are outside this workflow. These tests do not diagnose the
earlier Cascadeur playback complaint or validate AutoPhysics behavior itself.

## Music from `00_EDIT`

**Send to Cascadeur** also extracts a separate MP3 for the selected scene's
visible Scene strip in `00_EDIT` and adds it to the managed Cascadeur project.
Use the same two buttons. **Import Back returns animation only**; Blender's
existing sequencer audio remains the source.

The master is `Test Render/demo edit/Rearranged Shortened Rachmaninoff Music.mp3`
under the creative project's `Main` folder. Music time zero is **edit frame 0**,
as requested, independently of the sequencer's SOUND strip. Scene-strip trims
and source animation offsets determine the excerpt and its source-local start
frame. The export uses the whole scene animation range, so music can begin later
than native frame 0 when the edit uses only a trimmed portion of that scene.

Cascadeur uses **`00_EDIT`'s 12 fps**, including for `SH030_Exit`, whose Blender
scene remains at 30 fps. Frame numbers stay aligned with the edit and the MP3
plays at normal speed. Export and return calculations change frame rates only
inside disposable Blender copies; Import Back preserves the artist scene's fps.

The current full-range placements were verified against the real edit:

| Scene | Master interval (seconds, end exclusive) | Duration | Native audio start |
| --- | --- | --- | --- |
| Opening | 4.333333–40.583333 | 36.25 s | frame 45 |
| Running | 40.583333–93.083333 | 52.5 s | frame 0 |
| Exit | 93.083333–274.75 | 181.666667 s | frame 0 |

Dance currently has no Scene strip in `00_EDIT`, so it sends without music and
reports that status. Adding it to the edit enables automatic music transfer.
Reversed/retimed strips, fractional source frames and nested meta strips fail
with a clear error instead of guessing. If the scene occurs more than once, set
the source scene's custom property `animation_roundtrip_audio_strip` to the
intended Scene strip name. Optional custom properties:

- On `00_EDIT`, `animation_roundtrip_audio_master`: explicit master MP3 path.
- On a source scene, `animation_roundtrip_audio_enabled`: `False` disables music.
- On a source scene, `animation_roundtrip_audio_fps`: default `edit`; `scene`
  retains source fps and time-stretches the excerpt. The qualified project
  workflow uses `edit`.

Each private transfer revision retains `Audio/music-<hash>.mp3`, a receipt with
master/output hashes, frame mapping and decoded sample count, and its FFmpeg log.
Keep the Audio folder with `Animation.casc`. Unchanged Send reuses its verified
file and track. Changed edit/music timing updates the companion-owned track,
retaining previous files and native backups; manually added audio is preserved.
Existing native projects are backed up before changing fps. Their scene-settings
ZIP member is patched without rewriting the animation members; an open managed
project saves its current edits before reopening. Backups are never pruned.

The Windows installation uses private `ffmpeg.exe` and Node 24 `node.exe` under
Blender's config directory, `animation-roundtrip-tools/`, plus the companion's
`native_settings.mjs`. No global PATH or Python environment changes are needed.
This PC uses FFmpeg 7.1 and Node 24.22.1; receipts in that directory record the
copied tool paths and SHA256 hashes. For another machine, supply an FFmpeg build
with `libmp3lame` and Node 24 with Zstandard/CRC32 support in that private folder.
Copy the actual Node executable, not a version-manager shim. An empty native
scene template is cached there; if missing, the companion creates one through
the configured Cascadeur and makes a per-revision copy at the required fps.
Music, templates, binaries and validation projects stay out of Git.

Real disposable-copy tests covered Opening's delayed audio and Exit's 30-to-12
fps send, unchanged reopen, and animation-only return across all 65 joints and
every exported frame. The original source scene fps and live artist scene were
preserved. Full-length excerpts were checked by decoded PCM sample count.

## Installation and recovery

Enable/configure upstream 1.2.0 first. Run
`tools/install_animation_roundtrip.py` **inside Blender** to install the separate
companion and native `scripts/animation_roundtrip.py` command. The installer backs
up preferences and previous companion files, saves preferences and leaves the
creative scene unsaved. For an update, finish any pending job and disable the
companion first. Restart the configured Cascadeur once after native installation.
Do not run the historical `install_cascadeur_bridge.py` installer.

The configured writable Cascadeur copy remains under
`%LOCALAPPDATA%/Programs/Cascadeur-Scene-Bridge-2026.2.3`. The companion uses local
port **53146**; upstream remains on **53145**. The worker starts the configured
GUI normally before issuing scripts: a cold `--run-script` invocation alone
creates an offscreen command process. CLI requests may be ignored during startup
or a busy interval, so the worker retries only until its first connection, before
delivering an operation. An answered operation is never retried automatically.

Cascadeur's `MaxRamUsage` undo/history budget was raised from 6000 to **24000 MB**
on this 64 GB PC after the earlier history-clearing loop. This is a budget, not
preallocated RAM. The prior tools settings were copied into the private validation
folder as `Cascadeur_tools-before-workflow.ini`; the active value is persisted in
`%LOCALAPPDATA%/Nekki Limited/Cascadeur/Cascadeur.ini`. The companion does not change
this preference on other machines. To undo the RAM-budget change, set Max Ram
Usage back to 6000 in Cascadeur's Application settings. Windows is the only
qualified host; source code pushed to GitHub does not install anything on the Mac
machines.

To restore an earlier animation, use the old action in Blender's Action Editor
or append its action from the revision snapshot. Open an earlier native revision
or `Backups/*.casc` as a separate file. Keep the current file before recovery.
Job logs and `result-*.json` beside the snapshot contain a failed operation's full
error; the sidebar shows its last error line. Original files remain the authority.

### Existing two-character projects with a detached mesh

The first **Send to Cascadeur** with 0.4.1 checks older group transfers and
repairs a missing skin from their original snapshot. It keeps the same native
project, rig controls, materials, audio and animation. It does not reimport
blocking animation or regenerate the rig. Correctly bound meshes are left alone.
The snapshot's corrected rest geometry and weights are staged under private
`Skin Repairs/`; a `skin-binding.json` receipt prevents repeating the repair.

The repair checks the original exported geometry and bind placement before
replacing only the broken mesh's geometry/dependency assets and joint links.
Native FBX import can reorder vertices when skinning is restored, so geometry
and its matching weights must move together. Unexpected skin or geometry changes
stop the repair for review. Existing disk data and current native edits are
retained separately in `Backups/before-skin-*.casc` before any replacement.
All joint transforms are compared across every frame, with a 0.1 mm bound on
global position recomputation; a larger change rolls back the repair.

Regression checks now include linked mesh/armature FBX deformation and native
mesh movement for independently edited Red/Black controls. A copied 1,300-frame
legacy project was repaired with identical keyframe/interpolation records and
less than 0.025 mm evaluated joint-position difference. Original artist files
are never used as test outputs.

## Armature placement after Send

You can move, rotate or scale the armature in Blender, add an Empty parent, move
that parent, or key the armature's object transforms after sending. **Import Back
keeps that placement and imports the bone motion relative to the armature.** You
do not need to resend just to import after a placement change. The bone-edit guard
still checks bone curves/defaults, skeleton rest data, scene range and frame rate.
Constraints, drivers and active NLA remain subject to the FK preflight above.

The imported action is merged into a copy of the live action: only bone curves
are replaced, while object transform curves and parent objects remain intact.
Placement can also change while an import is in flight. Previous actions are
retained, and both characters roll back together on a failed import.

Existing 0.1/0.2 links migrate on their first return. A background copy verifies
the original snapshot and the last applied action backup before accepting its
pose-only signature; it never guesses that edited bone animation is unchanged.
Keep the private snapshot, result libraries and receipt together. Verification
happens before any native save/export. **Import Back** accepts placement changes
on the existing link. Moving in Blender does not reposition an already-open
Cascadeur scene: its bone motion is interpreted in the original sent coordinate
frame, then applied within the armature's current Blender placement.

Verified with the real single-character 2,180-frame legacy transfer and a legacy
two-character transfer: translated/rotated/scaled Empty parents, keyed armature
placement, existing-link migration, repeated imports and placement changes during
return all passed with zero measured local-pose error. A shared native two-rig
round trip also passed after both armatures were moved and reparented after Send
(maximum unchanged world-position error 0.038 mm). Bone conflicts and atomic
rollback still pass. First-return failure tests also restore unkeyed pose defaults.
`tests/blender/animation_roundtrip_placement.py` runs against a private legacy
revision's `snapshot.blend` with `-- REPOSITORY`; native transport is replaced by
its saved export so artist Cascadeur projects remain untouched.

## Verification on this PC

The 2026-10-27 two-character validation uses the real Red/Black assets from a
new save-copy of current artist edits, in a separate Cascadeur installation.
It does not save or close the artist's open native project. Tests exercise the
registered Send/Import Back operators, FBX transport, native Quick Rig/AutoPosing,
and actual control edits. The fixture adds independent hip blocking to the real
Red rig because its original test interval is static; native motion is measured
independently of return calibration to detect lost or misrouted blocking.

Results: both 65-bone rigs completed a shared **2,180-frame** native setup and
return. Every joint/frame was compared: maximum unchanged position error was
**0.050 mm**, with no rotation error detected at the test's precision. Repeating
the import produced zero measured drift. The six-frame interaction test moved
each character's actual hand control independently; the other character stayed
within **0.06 mm** of its prior pose. Selection order/deduplication, unchanged
project reopen, source-conflict rejection, malformed-second-slot rejection and
rollback after an injected receipt-write failure all passed. Both test characters
had independent blocking visible in native joint samples, not merely a return
that cancels against its own calibration. Private reports are under
`Bridge Validation/group-20261027-080609`.
The schema-1 single-character send, control edit, repeated return and conflict
checks also passed after this update (maximum unchanged error **0.047 mm**).

The 0.2.1 duration repair was verified against Kiha's actual 207-frame edited
return and its original 2,180-frame baseline: all authored frames retain their
timing, the final pose holds for the remaining 1,973 frames with zero measured
tail drift, and the unselected character is unchanged. A separate FBX regression
checks held tails, strict baseline length, longer-clip rejection, frame-rate
mismatch and native/exported frame-count mismatch. Run it in an empty background
Blender with `tests/blender/animation_roundtrip_duration.py -- REPOSITORY`.

`tests/blender/animation_group_e2e.py` takes `-- REPOSITORY TEST_CASCADEUR_EXE
[FRAME_COUNT]`. The default six-frame case checks independent rig ownership,
selection deduplication/order, unchanged reopen, return fidelity, each hand
control separately, repeated returns, and all-or-nothing protection for source
conflicts, a malformed second action slot and receipt-write failure. A longer
case checks full-shot transport and repeated return over every joint/frame.
Install `animation_group_probe.py` as `scripts/animation_group_probe.py` only in
the disposable native installation for these tests, then archive/remove it.

### Original single-character validation

All numerical tests used private copies of real project characters, not generated
fixtures. Reports and creative data remain under the private project's
`Bridge Validation/official-1.2.0-20261026-082816` folder.

- **Full Black shot, frames 1–2180, 30 fps, 65 bones:** native rig setup and return
  passed; every bone/frame was compared. Maximum position error **0.0547 mm**,
  no rotation error detected at the test's precision. Red stayed unchanged.
- **Moving Black clip, frames 30–35:** automatic native rigging, cold GUI startup,
  saved-project reopen and calibrated return passed. Unchanged error below
  **0.04 mm**. Repeated imports had zero measured drift and no duplicate objects.
  The final check used scene frames 30–35 with playback preview frames 31–32;
  all six scene frames transferred, confirming that playback preview cannot
  truncate the transfer.
- Moved the real `mixamorig:LeftHand_MainPoint` control **10 cm** in Cascadeur,
  verified that its actual joint moved 10 cm, exported automatically and imported
  the resulting motion. The most affected fingertip moved about **134 mm** in
  Blender. The edited return was repeatable with zero measured drift; Red stayed
  unchanged.
- Unchanged Send preserved the native project's byte hash. Previous Blender
  actions were retained. In-flight and subsequent conflicting Blender curve
  edits were rejected without assignment.
- The installed live sidebar's Send button was clicked for Red. Installation
  preserved the artist file path, unsaved flag, frame, scene, object identities
  and action identities. Return tests used the same registered operator through
  `bpy.ops` in isolated Blender copies, rather than applying test edits live.
- `pnpm build` and all **46** `pnpm test` checks passed. Python compilation passed.

Reproduce with background Blender against the guarded private `snapshot.blend`:
`tests/blender/animation_roundtrip_smoke.py -- REPOSITORY` and
`tests/blender/animation_roundtrip_full_shot.py -- REPOSITORY`. The smoke test also
requires the disposable native diagnostic `cascadeur_official_probe.py`, installed
as `scripts/project_roundtrip_probe.py` for that test only. Remove/archive that
diagnostic afterward. Neither test saves over the input snapshot or artist file.
