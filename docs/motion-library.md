# Red Motion Library

Double-click `Start-MotionLibrary.cmd`, or run `pnpm mocap:open`, then open
<http://127.0.0.1:5180/mocap.html> on the Windows PC. This is a local application
with a private file service and native Cascadeur export, not a hosted website.
The launcher starts the local service in the background and reuses it on later
launches; `pnpm mocap` runs it in the foreground. It does not require changing
Windows PowerShell execution policy.
The existing paint studio still runs separately on port 5173.

The collection is in private Drive under the project's
`Main/Motion Library/DanceDB` folder. It contains the Contemporary Dances table:
134 listed performances, **133 unique captures**, **514 original files**. The
duplicate Piano ballet listing is retained as two source IDs for one capture.
Every available BVH, FBX, C3D and original reference video is downloaded. AMASS
SMPL derivatives require a separate account/license and are not part of this
download. No creative assets, capture data, previews or native projects go to
GitHub; source code and setup instructions do.

Reviewed Mixamo FBX downloads can also be added to the same private library.
Use the source filter to switch collections. Mixamo entries retain their own
credits, review notes and usage link; their preview BVHs are explicitly marked
as local derivatives. See [Mixamo import](mixamo-motion-import.md). A shortlist
does not create an entry until the original FBX is downloaded and verified.

Completed **GVHMR** recoveries also use this same Red preview, range selection
and native clipboard workflow. `GVHMR.cmd` registers new completed runs when
`local/mocap-config.json` exists. Refresh the library, select **GVHMR** under
**All sources**, choose a motion, mark **I/O**, and click **Copy to Cascadeur**.
The recovered 22-joint body is retargeted onto the library's real Red rig;
no separate manual FBX import or character setup is needed for this route.
The original source skeleton and video remain available privately. Older runs
can be added without repeating video inference:

```powershell
node tools/import-gvhmr.mjs --run 'PRIVATE_COMPLETED_GVHMR_RUN' --title 'My dance'
```

The importer requires `completed.json`, passed source/FBX checks and unchanged
source video/FBX hashes. It independently decodes every BVH joint/frame against
the saved recovery joints before publishing the entry. Repeating the same
import preserves its ID and title; different source bytes are rejected.
Files and receipts live under private `imports/gvhmr/`, separately from DanceDB
and Mixamo. Source-video rights and GVHMR/SMPL-X terms remain applicable.
No body-model weights are copied into the library or Git.

**Duet samples** opens a separate synchronized two-person collection: two ballet
captures and a waltz, with exact source-skeleton previews and paired FBX/BVH
downloads. See [duet motion samples](duet-motion-samples.md). These are not yet
retargeted onto Red and do not use the solo Copy to Cascadeur action.

## Browse and choose a passage

Search names, performers and moods, or use the two filters. Select a motion to
preview it on the real Red character. Orbit with the mouse; zoom with the wheel.
Playback speed changes audition speed only. Exports retain the original timing.
The source videos are available separately under Original performance video.

Move the playhead, press **I** to mark the start and **O** for the end. The
number fields and range handles also select frames. **Watch selection** loops
the passage. Space plays/pauses; arrow keys step by a frame. Favorites and saved
ranges persist in this browser's local storage. They are not shared across
browsers or machines.

Frame numbers are zero-based **30 fps audition/export frames**, with inclusive
endpoints. For example 900–960 is 61 samples covering two seconds. Original
120 fps BVH/FBX/C3D files are retained unchanged. The viewer samples source motion
at 30 fps without stretching it. Source frame rate and sample count are retained
in each motion cache. **In place** removes horizontal root travel while retaining
height and articulation; normal selections retain root travel and start at the
origin horizontally. Camera orbit is not part of the animation.

**Download selected FBX** exports the marked passage on the original Mixamo Red
rig. **Copy to Cascadeur** prepares the passage in its own native project and
fills Cascadeur's interval clipboard. Switch to the destination scene, select
one of Red's AutoPosing controllers and the destination interval, then use
**Edit → Retargeting paste**. This selects Red's rig when other characters
are in the scene. Use the same interval length to retain timing. Review a pasted
passage before saving your artist project. Source ranges can be saved for later
without exporting.

Before pasting onto an existing character, check that its **Center of Mass is
unlocked**. Kiha resolved the cleaned Dance transfer problem this way on
2026-10-29; changing controller names alone did not solve it. The character's
Center of Mass lock is separate from the retargeting options.

## Files and preservation

- `originals/`: byte-preserved downloads, named exactly as in the source archive.
- `catalog.json`: performer credits, tags, original URLs, sizes and SHA-256 hashes.
- `provenance/`: original catalog response and the complete license page.
- `LICENSE-DanceDB.txt`, `ATTRIBUTION.txt`: the retained license and attribution.
- `model/`: actual Red rest mesh/rig exported from a background Blender process,
  plus source path/hash. No source `.blend` is saved over.
- `preview-v1/`: cached retargeted previews; generated locally, never committed.
- `Selections/<unique-id>/`: the exact selected GLB, Red FBX, rest FBX, native
  `Dance.casc`, exact-animation `Reference.casc`, selection receipt, result and
  logs. Each export gets a new folder.
- `validation/`: collection and integration verification reports.

Only the separate `scripts/dance_library.py` command is installed alongside
Cascadeur's existing scripts. It uses loopback port 53147. Upstream bridge 1.2.0
(53145) and Animation Roundtrip (53146) are not patched or replaced. The command
opens a new selection project and never saves or closes an existing artist
project. Its clipboard is native animation data; copying text in the browser is
not a substitute for the Cascadeur interval clipboard.

Retargeting matches major joints and their rest directions, keeps Red's bone
lengths, and scales source travel to its leg proportions. The capture skeleton
does not provide Red's full finger articulation, so fingers retain Red's rest
shape. Foot cleanup, collision correction, AutoPhysics and artistic refinement
remain editing operations in Cascadeur. Creating the native control rig can
adjust bent limbs; use the retained FBX/Reference.casc to compare the exact
preview motion. The original captured motion and the
retargeted Red motion are both retained.

## Setup and recovery

Requires Node 24, `pnpm install`, Blender 5.2 and Cascadeur 2026.2 with unmodified
upstream bridge 1.2.0 installed. Run commands from the repository root. Supply
your actual private paths; the examples deliberately use placeholders.

```powershell
node tools/dancedb-download.mjs 'PRIVATE_COLLECTION_FOLDER'
& 'BLENDER_EXE' --background --factory-startup --python-exit-code 1 --python tools/export_mocap_red.py -- --source 'SOURCE_BLEND' --output 'PRIVATE_COLLECTION_FOLDER/model'
node tools/setup-mocap.mjs --library 'PRIVATE_COLLECTION_FOLDER' --blender 'BLENDER_EXE' --cascadeur 'CASCADEUR_EXE'
pnpm mocap
```

The downloader resumes by checking existing originals, uses three simultaneous
requests, and reports failures. The private local configuration is
`local/mocap-config.json`; setup backs up an existing configuration. Other
machines need their own paths and installed applications. Windows is the
qualified host for native export. A Git push does not install this workflow or
copy private assets onto the Mac machines. For moving an entire Blender/native
project, continue using the repository's metadata relocation workflow.

The local server listens only on loopback. Native export requests require a
same-origin token. This setup does not expose the restricted dataset publicly.
For remote device access, use the separate reusable tailnet development setup
and verify the destination device; a local PC URL is not an iPhone URL.

If export fails, its selection folder contains `export.log` and `result.json`.
Completed FBX files remain downloadable even if a later native operation fails.
No request automatically pastes over artist animation. Do not retry a pending
native operation until its result is known. The transport queues one native
command and rejects an already unresponsive session instead of adding callbacks.

## Verification

Run `pnpm build` and `pnpm test`. To verify all original hashes and prepare/check
every preview while the library server is running:

```powershell
node tools/verify_mocap_library.mjs 'PRIVATE_COLLECTION_FOLDER'
```

`tests/blender/mocap_export_roundtrip.py` compares every joint/frame of a selected
GLB, its FBX, and Cascadeur's reference and editing-rig FBXs in a fresh Blender
process. Exact FBX/reference transport must stay within 1 mm. Editing-rig pose
adjustments are measured separately rather than asserted to be lossless. Run it
with `--python-exit-code 1` and `-- 'SELECTION_FOLDER'`. Native clipboard testing
uses the guarded disposable probe in `tests/blender/dance_library_probe.py`;
it must never target the artist's original project.

Verified on this Windows PC on 2026-10-27:

- All 514 original files passed SHA-256 checks: 10,873,217,462 bytes.
- All 133 cached previews have finite, moving animation and correct sample counts.
- `pnpm build` passed; `pnpm test` passed all 51 tests.
- A 61-frame contemporary selection matched the browser within 0.0033 mm through
  the FBX/native reference route. Its editable rig shifted an elbow by up to
  31.7 cm during native rig conversion; compare the reference and refine the rig
  when fidelity matters.
- Retargeting paste into an independent AutoPosing Red test rig restored a
  deliberately changed hand/arm within 6.1 mm over all 65 joints and 61 frames,
  measured against the native editing rig. This does not remove the preceding
  rig-conversion differences. Reports are kept privately with the selections.
- Reference video byte-range streaming returned HTTP 206, untrusted native
  export requests were rejected, and the CMD launcher reused the running server.
- A simulated unavailable native installation still returned the completed FBX
  through the browser download route.

During verification, a native session with accumulated test tabs became
unresponsive and exited. All 24 existing Cascadeur autosaves (110 MB) were copied
to `validation/cascadeur-autosaves-before-relaunch-20261027-1342/` before relaunch.
The original artist `.blend` and `Animation.casc` hashes remained unchanged.
The saved 61-frame contemporary selection was then reopened and copied in a
fresh, responsive production Cascadeur session. Keep the autosave snapshot for
recovery; no artist animation was pasted over or saved by these checks.

GVHMR integration verified on this Windows PC on 2026-10-28:

- Bundled tennis recovery imported as `GVHMR_20261028_001938_c8f7c3a0`:
  312 frames at 30 fps, 22 joints mapped onto Red. Browser BVH decoding agrees
  with the saved recovery joints within 0.0024 mm.
- Browser selection **60–120** created a 61-frame Red passage, its own
  `Dance.casc`, and the native interval clipboard. Selection folder:
  `Selections/9c9f72eb-ce91-4d80-819d-b94272fa5ec3`.
- All 65 Red joints across those 61 frames matched the preview through the
  FBX/native reference route within 0.0033 mm. Native Quick Rig conversion
  adjusted this sample by up to 4.65 cm; the exact motion remains in the FBX
  and `Reference.casc`. These results are measured separately in
  `roundtrip-verification.json`.
- Retargeting paste into a separately created AutoPosing Red test rig restored
  a deliberately altered controller: maximum error 6.1 mm across all 65 joints
  and 61 frames, compared to the native editing rig. It left the source passage
  copied for ordinary paste. No artist project was used as the destination.
- Build and all 59 browser/server tests passed, including import provenance,
  repeat imports, and changed-source rejection. Test scripts and native
  diagnostics use private disposable files; the temporary probe was removed.

DanceDB credits and license: <https://dancedb.cs.ucy.ac.cy/main/performances>.
Native retargeting: <https://cascadeur.com/help/category/219>.
