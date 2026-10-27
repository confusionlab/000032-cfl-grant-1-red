# Curated Mixamo additions

Mixamo imports use the existing private Motion Library and Red viewer. They do
not replace or modify the DanceDB catalog, originals, previews or license.
No Mixamo assets are committed to GitHub.

Review the animation itself, rather than accepting all search results tagged
with dance. The initial ballet search showed two actual ballet motions among
57 results: **Ballet Dance Variation One** and **Ballet Dance Variation Two**,
both displayed as “Dancing.” Their thumbnail reference IDs are `108970901` and
`108980901`. The remaining results include static poses, jazz, breakdance and
Northern Soul. The two ballet variations are short turning phrases; they are
not a long slow adagio. Review their full downloaded animation on Red before
making a final aesthetic selection. Do not import the unrelated results.

Download through the signed-in official Mixamo interface. Use FBX, 30 fps and
no keyframe reduction. Without Skin is sufficient; the source skeleton is
retargeted onto the existing Red model locally. No Red model upload is needed.
Preserve the original download and its source description. Adobe account setup
or sign-in must be completed by the account owner if information or agreement
is requested.

Create a private JSON array describing only reviewed downloads, for example:

```json
[
  {
    "id": "Mixamo_108970901_Ballet_Variation_One",
    "motionId": "108970901",
    "title": "Ballet Variation One",
    "description": "Ballet Dance Variation One",
    "file": "ABSOLUTE_DOWNLOADED_FBX_PATH",
    "sourceUrl": "https://www.mixamo.com/#/?page=1&query=ballet&type=Motion%2CMotionPack",
    "settings": { "fps": 30, "keyframeReduction": "none", "skin": "without" },
    "curation": { "reason": "YOUR NOTES AFTER REVIEWING THIS MOTION" }
  }
]
```

Run from the repository root using the existing private local configuration:

```powershell
node tools/import-mixamo.mjs --manifest 'PRIVATE_REVIEWED_DOWNLOADS.json'
```

The importer copies each FBX without changing its bytes, computes SHA-256, and
uses background Blender to sample a Y-up BVH. It compares every source joint
and frame against the Three.js decoder used by the viewer, requiring less than
1 mm error and identical duration. Names are normalized for Three.js animation
binding. The catalog entry is written only after verification passes. Repeating
an identical import is harmless; replacing an existing ID with different
source bytes is rejected.

Files live under `imports/mixamo/` inside the configured private collection:

- `originals/`: untouched FBX copies with unique library filenames; original
  download filenames and checksums remain in the receipts.
- `derived/`: generated BVH, timing metadata and independently measured source
  samples used for verification.
- `provenance/`: source IDs/URLs, review notes, settings and conversion logs.
- `catalog.json`: verified entries merged into the viewer at runtime.
- `ATTRIBUTION.txt`: source credit and Adobe's official usage information.

Restart the library service after upgrading its source code. Once the upgraded
service is running, newly imported entries are read on page refresh. Select
Mixamo in **All sources**, preview on Red, and mark/export a range exactly as
with DanceDB. Playback speed remains an audition setting; exports retain timing.
Selection receipts identify the original FBX separately from the derived BVH.
The existing Cascadeur rig-conversion limitations still apply.

The conversion path was qualified on an existing Red FBX fixture: 65 joints,
61 frames, maximum decoded position error 0.00055 mm. This fixture is not a
Mixamo download and was kept outside the user's catalog. Full Mixamo asset
review requires the authenticated downloads; thumbnail references are not
substitutes for skeletal animation.

Source and usage information: [Adobe Mixamo](https://www.mixamo.com/),
[official Adobe FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html).
