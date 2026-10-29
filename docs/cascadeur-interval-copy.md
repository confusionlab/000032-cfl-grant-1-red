# Cleaned Dance to an existing character

**Kiha resolved the reported transfer problem by unlocking Center of Mass on
2026-10-29.** Check the destination character's Center of Mass lock before
investigating retargeting or rebuilding controller mappings. A locked Center
of Mass can constrain the transferred motion. This is Kiha's confirmed fix;
the diagnostic trials below did not quantitatively qualify the unlocked state.

Do not treat a controller-name repair as proof that the animation transfers
without changes. Preserve the artist's cleaned, unbaked native Dance file.

## What was checked on this PC

These trials preceded the Center of Mass lock diagnosis. Their failures do
not establish that transferring onto the existing Black rig is impossible.

On 2026-10-29, the artist saved a separate snapshot of the cleaned Dance tab.
All native paste checks used disposable source and main-scene copies. The
original open main scene was neither pasted into nor saved by these checks.

The source uses `mixamorig:…` names. Animation Roundtrip namespaces destination
characters with their own `ART_…__mixamorig_…` names. This explains the native
"Names or guids … don't match" rejection when copying boxes without a mapping.
AutoPosing tool points are not the full native controller selection.

Changing controller names in a separate source copy passed byte-for-byte
animation-buffer verification. Keys, interpolation, fixation settings, object
identities, rig graph connections, and opaque archive members were retained.
Native paste then affected the full selected controller set instead of only
the pelvis, but the resulting motion was not faithful:

- 55 mapped boxes alone did not preserve global placement.
- Adding Center of Mass still changed the root trajectory and pose.
- A staged copy/paste of all 124 native controls (55 boxes, 43 points, four limb
  directions, 21 rigid bodies, and Center of Mass) also failed. Across a
  61-frame sample, the hip trajectory differed by about **28.6 cm** even after
  removing the initial placement offset. This was measured after returning to
  the UI between copy, paste, and comparison. It is not a verified fix.

The native probe compared the other character as well. The final trial's
maximum change there was about 0.031 mm. These are short diagnostic trials,
not full-shot or timing qualifications. Source and destination files use
30 fps and 12 fps respectively; matching frame counts alone does not establish
matching playback duration.

## Diagnostic preparation helper

Requires Node 24 or later. Choose the destination character's actual prefix
from its Animation Roundtrip manifest; do not guess which character it belongs
to. Both input files must already be saved. Use a new private output directory:

```powershell
node tools/prepare-cascadeur-interval-copy.mjs 'CLEANED_DANCE.casc' 'MAIN_SCENE.casc' 'ART_12345678__' 'NEW_PRIVATE_OUTPUT_DIRECTORY'
```

The helper only prepares `Dance-matched.casc` and a mapping receipt. It changes
native controller display names in that new copy, verifies the animation
buffer and timeline against the input, and preserves every other native ZIP
member. Existing output directories are refused. Source files, destination
files, Blender scenes, installed bridge scripts, and the browser's current
retargeting workflow are not modified by this helper. A prepared copy still
needs a separate native transfer qualification before production use.

Center of Mass ownership is resolved through its rigid-body behaviour IDs,
because multiple characters can use the same display name. Partial,
ambiguous, differently typed, or incomplete controller sets are rejected.

`tests/blender/cascadeur_interval_copy_probe.py` accepts only an explicitly
marked directory containing `Source-matched.casc`, `Target-copy.casc`, and
`probe.json` (`schema: disposable-interval-probe-1`). Its configuration pins
the expected executable and exact source/target controller IDs. It writes
only a new `PasteValidation.casc` and a diagnostic report inside that directory.
Use its `probe_steps` generator from the native console and yield to the UI
between stages; it never needs an installed add-on or a bridge patch.

Creative files and diagnostic outputs belong in private storage or ignored
local scratch space. Only this helper, probe, tests, and documentation belong
in Git.
