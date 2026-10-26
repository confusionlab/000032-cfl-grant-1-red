# Official bridge character validation — Windows, 2026-10-26

This records the initial **manual upstream-only** test. Later work qualified the
separate [two-button companion](animation-roundtrip.md), including calibrated
native rigging, a full-shot return and an actual AutoPosing control edit. Its
results supersede the initial rigging blocker below; upstream itself remains
unmodified.

The direct FBX/Import Action path passes for this project's real Red/Black
skeletons. The complete Quick Rig/AutoPosing workflow is **not yet qualified**:
the additional native rigging test hit a Cascadeur memory/history problem.

Versions: unmodified upstream `nemethar/cascadeur-bridge` 1.2.0, Blender 5.2.2
LTS, Cascadeur 2026.2.3. No custom scene-bridge or baseline-offset code was used.

## Source protection

The open Blender file had unsaved artist edits. A save-copy snapshot captured
those edits into the private Drive project's `Main/Simple Blender/Bridge
Validation/official-1.2.0-20261026-082816/snapshot.blend`. Saving the copy left the
live file path, unsaved flag, scene, frame, object identities and action
identities unchanged. All exports/imports and pose edits ran against disposable
copies and native test documents. No artist `.blend` or `.casc` was overwritten.

The native test process was separate from the artist's Program Files Cascadeur
window. After it stopped responding, only that disposable process and its
failed restart stub were stopped. The diagnostic script was archived beside the
private reports and removed from Cascadeur's active scripts directory.

## Results

Each successful case sampled every joint on every frame from 30 through 35 at
30 fps. Red has 65 bones, Black has 65. The world-position tolerance was 1 mm
and the world-rotation tolerance was 0.001 radians.

| Case | Maximum unchanged position error | Rotation error | Second-import drift |
| --- | ---: | ---: | ---: |
| Red alone | 0.074 mm | 0 detected | 0 detected |
| Black alone, moving source clip | 0.036 mm | 0 detected | 0 detected |
| Both characters in one transfer | 0.074 mm | 0 detected | 0 detected |

Black's source joint movement over the tested clip exceeded 1 m, so this is not
only a static-pose check. Red was stationary in the source clip. For an edited
return, Red's native left-hand joint was rotated by 0.25 radians in the
disposable Cascadeur document. That rotation returned correctly (about 0.250001
radians), moving the most affected fingertip by about 45.75 mm. Importing the
edited return twice produced zero additional drift. Black stayed unchanged.

The upstream action-assignment and cleanup functions were exercised directly
in background Blender. They left no duplicate objects and preserved the source
armatures' rest matrices. The prior source actions were explicitly protected
with Fake User in the fixture, as a user should do before replacing animation.
In a two-character return the upstream code merges the imported animation into
one slotted action; this is expected upstream behavior.

The test suppresses only the upstream final `wm.redraw_timer` poll error in
background Blender, after object removal. It independently verifies that object
cleanup completed. Installed upstream code was not changed. This is not a UI
button automation test.

## Settings that mattered

- FBX, selected character rigs, their parent hierarchy and skinned meshes.
- Baked animation on, one sample per frame, Simplify 0, All Actions off and NLA
  Strips off. Do not normalize or replace the source skeleton for the test.
- Automatic Bone Orientation off on Blender import.
- **Animation Offset 0** for the tested direct Scene-transfer path. Native FBX
  retained absolute frames 30–35. Blender import with offset 1 yielded 31–36;
  offset 30 yielded 60–65. Zero retained 30–35. Check the actual returned range
  whenever using a different export preset or a separately built rig.
- Explicitly select the intended native document; avoid firing requests back
  to back. The diagnostic allowed four seconds between native requests.

Initial failed attempts were used to correct the headless test harness and
timing configuration. A translation-only hand edit was replaced by a rotation
edit, since the pose-edit test must exercise exported rotation channels.

## Quick Rig limitation

An additional isolated Black test imported a rest model, invoked Cascadeur's
shipped Mixamo Quick Rig template, enabled AutoPosing and attempted to import
the moving clip onto the generated controls. RigInfo creation succeeded, but
the following native transfer timed out and the process stopped responding.
The log repeatedly reported:

    History was cleared because of:
    * Memory usage of current process = 6283 Megabytes (limit = 6000 Megabytes)

The disposable process subsequently reached about 17.8 GB private memory.
Its saved generated rig and failure report remain in the private validation
folder. A fresh-session recovery did not reach a usable test window and was
cleaned up. No full rigged return is claimed. This also does not establish that
memory pressure caused the earlier artist-session playback slowdown.

Before recommending the complete workflow for production, repeat the generated
rig/animation-import test in a fresh native session with one character open,
diagnose its memory behavior, and then verify a control/AutoPosing edit and
return. Do not solve that by silently reinstalling our custom bridge.

## Reproducing

`tests/blender/cascadeur_official_roundtrip.py` takes `--output`, `--cascadeur`,
`--case red|black|both` and `--start`. Its input must be `snapshot.blend` in the
specified output directory. It refuses to save or alter production files.
Install the separate diagnostic `tests/blender/cascadeur_official_probe.py` as
`project_roundtrip_probe.py` in the test Cascadeur installation's
`resources/scripts/python/scripts` directory for the test only, then remove it
afterward. `--rigged` exercises native rig generation; `--resume-scene` accepts
only a guarded disposable `OfficialRoundtrip-*.casc` beside the snapshot.
All private snapshots, FBXs, native projects and numeric reports stay out of Git.
