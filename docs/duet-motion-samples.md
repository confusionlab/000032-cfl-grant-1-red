# Paired dance samples

Open **Duet samples** in the Motion Library, or visit
<http://127.0.0.1:5180/duets.html> on the Windows PC after running
`pnpm mocap:open`. The separate paired-capture viewer preserves both dancers'
shared coordinates and timing. It does not mix duets into the solo list.

Three samples from the **recorded DD100 dataset** accompanying
[Duolando (ICLR 2024)](https://github.com/lisiyao21/Duolando) are installed:

| Capture        | Duration at 30 fps     | Character                                        |
| -------------- | ---------------------- | ------------------------------------------------ |
| Ballet_001_001 | 76.40 s / 2293 samples | Supported balances and soft ballet lines         |
| Ballet_002_001 | 83.97 s / 2520 samples | Open spacing, reaching gestures and shared turns |
| Waltz_001_004  | 68.47 s / 2055 samples | A flowing, partnered ballroom alternative        |

These are the dataset's captured performances, not its generated follower
results. Gallery videos were used to review the choreography/style; a gallery
take is not guaranteed to be the exact downloaded take. In particular the Waltz
download is take 004. Preview the installed data to choose the actual passage.

The viewer defaults to Ballet II at half speed, and supports scrubbing, stepping,
orbiting, and 0.25/0.5/1x playback. Download **paired FBX** for both skeletons in
one file, or **two BVHs + source notice** for separate synchronized files. Speed
changes affect audition only. The duet viewer currently previews the captured
skeletons, not Red or Black. It does not provide duet range trimming, character
retargeting, or the solo viewer's native Cascadeur clipboard operation.

## Private storage and attribution

Under the configured Motion Library root (`Main/Motion Library/DanceDB`):

```text
imports/dd100/
  catalog.json                 # sources, original/derived hashes, conversion receipts
  LICENSE-DD100.txt             # complete S-Lab License 1.0
  README.md                    # local provenance and use notes
  verification.json            # independent browser-decoder checks
  originals/<capture>/          # byte-preserved SMPL-X, pos3d and rotmat arrays
  derived/<capture>/            # two BVHs, paired FBX, notice ZIP and preview binary
```

The full original `data.zip` is retained separately at
`Main/Motion Library/DD100/source/data.zip`. Its byte count and SHA256 are in
`catalog.json`. Only the selected position/rotation members were transferred
from the much larger processed archive using checked HTTP byte ranges. Source
arrays, preview data and native files stay in private Drive, outside Git.

Credit **Li Siyao and collaborators, Duolando: Follower GPT with Off-Policy
Reinforcement Learning for Dance Accompaniment, ICLR 2024**, and retain the
[DD100 notice/license linked by the authors](https://github.com/lisiyao21/Bailando/blob/main/LICENSE).
The data license permits non-commercial use, with its notice retained. This is
separate from the browser app's source-code license. Original SMPL-X meshes/model
weights are not downloaded or distributed by this workflow. The raw parameter
arrays and the publisher's processed joint data are retained.

## Reproduction

Use Python with NumPy and Blender's background CLI. Download the official raw
archive and obtain the processed public download URL from the Drive download
form linked by the official README. Keep the temporary URL in an ignored local
file. The importer accepts only the selected capture names and checks ZIP CRCs,
paired frame counts, numeric arrays and original/processed translations. The
source's object-wrapped NumPy containers use a restricted unpickler; arbitrary
pickle globals are rejected.

```powershell
python tools/download-duet-samples.py --raw-archive '<private>/data.zip' --processed-url-file local/processed-url.txt --output '<library>/imports/dd100'
python tools/prepare-duet-samples.py --library '<library>/imports/dd100' --license-file '<private>/LICENSE-DD100.txt' --raw-archive '<private>/data.zip'
blender --background --factory-startup --python-exit-code 1 --python tools/duet-samples-fbx.py -- '<library>/imports/dd100'
node tools/verify-duet-samples.mjs '<library>/imports/dd100'
```

The tools preserve original files and refuse to replace mismatching retained
outputs. The FBX tool intentionally refuses to overwrite an existing FBX; use a
new private derivative folder if changing the conversion. These scripts never
open or save an artist's source blend or a live Cascadeur project.

## Conversion and verification

Original captures are Z-up meters. Preview/BVH derivatives are Y-up meters at
30 fps, with the same frame zero and shared translation for both actors. BVH
rest offsets are inferred from the publisher's positions and rotations and
validated by forward kinematics across all frames. Both body and finger motion
are retained. Three facial joints are omitted from transfer skeletons; leaf end
sites are inferred display tips, not additional measured markers.

Blender imports each paired BVH, compares all 52 body/finger joint positions
against the publisher's original positions at every frame, exports a two-rig FBX,
then reimports and compares again. The installed files' maximum FBX round-trip
position difference is **0.012 mm**. An independent Three.js BVH decode checks
every frame/joint against the exact preview binary, with maximum difference
**0.032 mm**. These checks verify skeleton timing and placement, not contact
fidelity after retargeting to characters with different proportions. FBX files
are skeleton-only and have not been tested in a live Cascadeur scene.
