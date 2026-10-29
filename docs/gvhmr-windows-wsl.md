# GVHMR on the Windows RTX 5090 workstation

**Status on 2026-10-28: installed and verified on Windows host Kiha.**
The dedicated Ubuntu environment runs GVHMR on the RTX 5090, including hardware
overlay rendering. The bundled tennis video completed recovery and rendering
in about 31 seconds, producing 312 frames at 30 fps. Blender's FBX round trip
and a native Cascadeur import both passed across all 22 joints and every frame.
A separate 10-bit HEVC MOV at 60 fps also completed the entire launcher flow,
including calibration-sidecar preservation and normalization to 30 fps.
That MOV was a codec fixture made from the sample, not an actual iPhone recording.
The first real iPhone 14 Pro recording has now also passed: 1920x1080 H.264 MOV,
about 47 seconds, 1,401 recovered frames. Kiha confirmed the 0.5x / 13 mm lens;
the second run uses that explicit focal setting and is registered in the library
as **GVHMR demo 1 (13 mm)**. The earlier heuristic run is retained separately.

All seven public downloads and the installed checkpoints are SHA256 verified.
The user's official SMPL-X v1.1 archive and neutral model are installed, with
original bytes and hashes retained privately. Existing Windows Python/Node
environments, the NVIDIA display driver, artist scenes, installed Blender
add-ons, upstream Cascadeur bridge 1.2.0 and `animation_roundtrip` were preserved.
The native import test created a separate sample scene; its temporary diagnostic
module was removed from Cascadeur's script directory after verification.

## Use it now

1. Drag an original iPhone `.MOV`/`.MP4` onto **GVHMR.cmd** in the project folder.
   Double-click it without a video to repeat the bundled tennis sample.
2. Wait for `Added to Motion Library:`, then open the printed URL or double-click
   **Start-MotionLibrary.cmd**. Refresh an already open library page and select
   **GVHMR** under **All sources**. The motion previews on Red automatically.
3. Mark **I/O** for the passage, click **Copy to Cascadeur**, then select a Red
   AutoPosing controller and the same-length destination interval in your
   Cascadeur scene. Use **Edit > Retargeting paste**. This is the existing
   [Motion Library workflow](motion-library.md), including its native rig
   conversion limitations.

The raw `motion.blend`, source-skeleton `motion.fbx`, parameters and preview
videos are also saved under the run's `recovery/` folder in private Drive
`Main/Motion Capture/GVHMR`. Each run gets a separate folder. For the raw
skeleton in Cascadeur, **View > Switch Edit Modes** displays joints if the
viewport initially looks empty. These raw files differ from the library's
retargeted Red selection.

If recovery succeeds but library registration fails, the launcher retains the
completed motion and prints a retry command. For an existing run:

```powershell
node tools/import-gvhmr.mjs --run 'PRIVATE_COMPLETED_RUN_FOLDER' --title 'My dance'
```

No further restart or account step is needed on this PC. Start with one fully
visible person and a fixed phone/tripod; the default camera setting is `static`.

## Recreate or repair the installation

Run **Setup-GVHMR.cmd normally**, without choosing "Run as administrator", so
the dedicated Ubuntu distribution belongs to your everyday Windows account.
On a fresh PC the launcher requests administrator consent for Windows/WSL
prerequisites and waits for a user-controlled restart before Linux setup.
SMPL-X registration and review of its terms belong to the account holder.
**Authenticate-GVHMR.cmd** uses upstream's private terminal prompt; skip the
optional separate SMPL account, since this workflow renders native SMPL-X.
Do not enter passwords in chat or command arguments. Upstream stores them
inside Linux with mode 0600.

The official automated SMPL-X download returned HTTP 401 despite saved login.
The signed-in browser download worked. If this happens during a future setup,
download **SMPL-X v1.1 (NPZ+PKL)** from the
[official download page](https://smpl-x.is.tue.mpg.de/download.php), then run:

```powershell
wsl -d GVHMR-Ubuntu-24.04 -u kiha --exec /home/kiha/apps/gvhmr/.venv/bin/python /home/kiha/.local/lib/gvhmr-workflow/install_body_model.py --source '/mnt/c/Users/Kiha Ahn/Downloads/models_smplx_v1_1.zip'
```

The importer validates the neutral model, keeps the original archive and SHA256,
and refuses to replace different existing weights. `Authenticate-GVHMR.cmd`
checks whether the required model actually exists; upstream's zero exit code
alone does not prove that its download succeeded.

Setup can be re-run after the administrator/restart boundary. It preserves
existing distributions and refuses to adopt a same-named distro without its own
ownership receipt. It does not install Linux NVIDIA display drivers, change
Windows PATH, alter a global execution policy, or edit `.wslconfig`. Python and
CUDA packages live in the dedicated Linux environment. PowerShell's execution
policy bypass applies only to each launcher process.

The Linux account is `kiha`, initially password-locked. The Windows launchers use
WSL's authenticated Windows access to start it, so no Linux password is needed
for the workflow. To use `sudo` interactively later, set your own password with
`wsl -d GVHMR-Ubuntu-24.04 -u root -- passwd kiha`. No passwordless sudo rule is
installed.

## Pinned installation

The reviewed source is [ryanrudes/gvhmr](https://github.com/ryanrudes/gvhmr),
commit `e3876097a9c4d9c1758d058d9e70c64f0cdba4c4` (version 1.6.1).
[Its install guide](https://github.com/ryanrudes/gvhmr/blob/e3876097a9c4d9c1758d058d9e70c64f0cdba4c4/docs/INSTALL.md)
is the basis for the explicit backend and recorded environment.

| Component             | Selection                                                      |
| --------------------- | -------------------------------------------------------------- |
| Windows               | Windows 11 Pro, build 26200; Ryzen 9950X; ~64 GB RAM           |
| GPU / existing driver | RTX 5090, 32607 MiB; driver 610.88; reports CUDA UMD 13.3      |
| WSL / Ubuntu images   | Microsoft WSL 3.0.3; Ubuntu 24.04.5 LTS amd64                  |
| Python / uv           | Linux Python 3.12.12; uv 0.13.6                                |
| PyTorch               | locked `2.7.1+cu128` with torchvision `0.22.1+cu128`           |
| Extras                | `preproc`, `cu128`; frozen upstream uv.lock                    |
| Camera                | fixed camera by default; optional SimpleVO for camera rotation |
| System dependencies   | ffmpeg, ExifTool, compiler tools, EGL/OpenGL/Mesa libraries    |

PyTorch 2.7's CUDA 12.8 wheels support Blackwell; the selected upstream backend
uses these instead of its default PyPI torch. See
[PyTorch's release documentation](https://pytorch.org/blog/pytorch-2-7/).
The Windows display driver supplies WSL's CUDA driver mapping;
[NVIDIA explicitly says not to install a Linux display driver in WSL](https://docs.nvidia.com/cuda/wsl-user-guide/index.html).
The PyTorch wheel supplies the CUDA runtime libraries. A standalone `nvcc`
toolkit and CUDA-extension-based DPVO are not needed for the basic workflow.

Setup uses the documented manual install equivalent:

```bash
uv sync --frozen --inexact --python 3.12.12 --extra preproc --extra cu128
bin/gvhmr env record --torch cu128 --extras preproc
```

Use `bin/gvhmr` or the installed venv executable for daily use. A bare `uv run`
or `uv sync` can reset the selected CUDA backend; use `bin/gvhmr env sync` for
repair. The installer verifies the canonical Git blob's LF lock hash, independent
of Windows checkout CRLF conversion, keeps upstream source unmodified, and
records installed Python/Ubuntu packages, the source commit,
uv version and measured GPU results under Linux `~/.local/share/gvhmr/`.

## GPU and sample verification

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/gvhmr/run-video.ps1 -Doctor
GVHMR.cmd
```

The GPU check requires CUDA availability, actual `sm_120` device capability and
compiled architecture support, then runs fp32 matrix multiplication against a
CPU result, a cuDNN convolution and torchvision CUDA NMS. It records the EGL
renderer separately, including a rendering error if EGL is unavailable.
Device discovery alone is not considered GPU verification. GVHMR's defaults
use the GPU for its expensive preprocessing and may use CPU for the smaller
latency-bound prediction stage, as documented by the fork.

On this WSL image Mesa otherwise selected llvmpipe. `wsl_render.py` selects
D3D12/NVIDIA in the worker process and adapts the pinned renderer's context
factory to explicit EGL. A GLX-first attempt after the diagnostic EGL context
aborted inside Xlib, so a Python exception fallback alone was insufficient.
The verified renderer is `D3D12 (NVIDIA GeForce RTX 5090)`. This adapter changes
neither upstream source nor inference math nor global shell/display settings.

Each successful recovery saves original parameters and compares the BVH's
22-body-joint forward kinematics against a separate official SMPL-X forward
pass across **every frame**. A background factory-empty Blender then imports
the BVH, exports an FBX, reimports it, checks the frame count and compares every
joint/frame again. More than 1 mm difference stops the conversion. A failed
render leaves motion data intact and records the rendering problem.

Only a completed recovery and passed FBX checks create `completed.json`.
Verified private runs on this PC:

| Run                        | Evidence                                                                                                                                                                                                           |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `20261028-001938-c8f7c3a0` | Full `-Sample` launcher: 312 frames at 30 fps; recovery plus rendering 30.97 s; Blender 5.2.2 FBX error at most 0.0012 mm                                                                                          |
| `20261028-001820-16842c2c` | Publication resumed from Linux run `20261028-001550-cb64d7ab`; native Cascadeur 2026.2.3 import checked all 312 frames/22 joints, maximum error 0.0032 mm; separate `exports/native-check/GVHMR-Sample.casc` saved |
| `20261028-002614-027d888f` | 2-second, 60 fps, 10-bit `hvc1` MOV fixture; 60 output frames at 30 fps; calibration sidecar and original video preserved; rendered output and Blender FBX check passed                                            |

Real iPhone run `20261028-011140-e3217022` completed recovery/rendering in
213.63 seconds: 1,401 frames at 30 fps, every source joint/frame verified,
Blender FBX error at most 0.0016 mm, and the original video hash unchanged.
The browser's frames 180–270 (6–9 seconds, 91 inclusive frames) were copied
into Cascadeur on Red. All 65 Red joints/frames agree with the browser through
the FBX/native reference route within 0.0029 mm. Native Quick Rig conversion
adjusted that passage by up to 4.07 cm; the exact preview motion remains in
`selection.fbx` and `Reference.casc`. The private selection is
`Selections/07c492de-f72f-45ce-9168-927b6534cace`.

The sample's side-by-side preview is
`recovery/upstream/tennis_3_incam_global_horiz_smplx.mp4`.
`cascadeur_probe.py` contains the optional native diagnostic used for this check;
it imports into a new scene and compares the native centimeter coordinates to
the source meters. It is not installed by the launchers and is not a bridge
replacement. Its request includes the intended process ID and a new private
output path. The native check verifies skeleton transfer, not character
retargeting, AutoPhysics quality, or video-to-motion ground-truth accuracy.

### Scene 03 exit captures

On 2026-10-29, both original 1920x1080 iPhone clips were recovered with the
user's explicit **0.5x / 13 mm equivalent** setting and the static-camera mode:

| Clip | Private run | Frames at 30 fps |
| ---- | ----------- | ---------------- |
| `MOCAP_03_EXIT_Hello.MOV` | `20261029-115212-4cd44f5d` | 1,268 |
| `MOCAP_03_EXIT_Scared-but-come-here.MOV` | `20261029-115508-78ce58f9` | 1,412 |

Both completed recovery, overlay rendering, source-joint verification and the
source-skeleton FBX round trip. Original video hashes were preserved, and every
saved intrinsics matrix was checked against the requested nominal 13 mm
conversion. Both entries are registered under **GVHMR** in the private Motion
Library, with their original clip names and `(13 mm)` in the titles. This is
22-joint body recovery; finger articulation is not recovered. Export agreement
checks do not establish video-to-motion ground-truth accuracy.

Both complete Red previews and FBX exports were checked across all 65 joints
and all frames, with maximum transport differences of 0.0034 mm for Hello and
0.0027 mm for Scared-but-come-here. Build and all 70 tests passed. Native
clipboard transfer was not repeated in the artist scene: the library remains
configured for the separate writable Cascadeur installation, while the open
Program Files installation lacks its Motion Library command and upstream
bridge. Use the configured installation for native copy; these FBX checks do
not qualify the other installation. No artist scene or installed bridge was
changed during recovery.

## iPhone workflow

Record one person, with the full body visible, using the main 1x camera and a
fixed phone/tripod for the simplest starting point. Transfer the **original MOV**
via Drive, USB or AirDrop through the Mac; retaining its metadata lets ExifTool
read focal information. The fork normalizes orientation/frame rate to its
30 fps inference timeline. Optional calibration sidecars named
`<video>.intrinsics.json` or `.intrinsics.npz` are copied alongside it. See the
[camera metadata guide](https://github.com/ryanrudes/gvhmr/blob/e3876097a9c4d9c1758d058d9e70c64f0cdba4c4/docs/CAMERA_METADATA.md).

If the MOV lacks focal metadata and you know its **35mm-equivalent** lens
setting, supply it explicitly. For Kiha's confirmed 0.5x / 13 mm ultrawide:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/gvhmr/run-video.ps1 -Video 'C:\Videos\dance.mov' -FocalMm 13
```

This calls upstream's `f_mm` input, records the choice in recovery/selection
receipts, and labels the library entry with the focal setting. Aperture is not
an intrinsics input. A nominal lens setting remains an approximation of the
effective video field of view; measured intrinsics/distortion require a real
calibration sidecar. Changing focal length starts a new recovery, preserving
the earlier run; `-ResumeRun` only republishes existing motion.

Drag the original file onto `GVHMR.cmd`. For a rotating/moving phone, explicitly
select SimpleVO instead:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/gvhmr/run-video.ps1 -Video 'C:\Videos\dance.mov' -Camera simplevo
```

SimpleVO estimates rotation, not a metric moving-camera translation. The fork's
VGGT/DUSt3R camera packages are separate optional installs; they are not part of
this initial setup. This is single-person recovery, not automatic synchronized
two-person duet capture. Finger and facial animation are not recovered by the
22-joint body export.

The supplied tennis video has no focal metadata, so upstream used its focal
heuristic. The MOV codec fixture's calibration numbers were explicitly synthetic.
The real iPhone MOV also omitted focal metadata; its qualified run instead uses
the user's confirmed 13 mm equivalent lens. All 1,401 saved intrinsics matrices
were checked against upstream's nominal lens conversion: approximately
661.891 pixels at 1920x1080, centered at (960, 540). This verifies the requested
focal setting was applied, not physical motion accuracy or a measured lens crop/
distortion calibration. Rendering, original-video preservation and automatic
registration into the Red library all passed.

Every run has a unique directory and preserves original input and earlier runs:

```text
<private output>/<timestamp-id>/
  completed.json
  recovery/
    source/                    # original video bytes + calibration sidecars
    hmr4d_results.pt            # original upstream tensor result
    motion.npz                 # portable world/camera params + intrinsics, fps
    recovery.json              # source hash, source commit, GPU, conversion evidence
    gpu-check.json
    upstream/                  # staged 30fps video, preprocessing and rendered overlays
    exports/
      motion.bvh               # Y-up meters, shared source timing, body skeleton
      motion.fbx               # animated skeleton, no character skin
      motion.blend             # new source-skeleton Blender file
      motion-joints.npz
      conversion.json
      fbx-verification.json
```

For raw source motion, open `motion.blend` directly in Blender or import
`motion.fbx` into a **new** Cascadeur scene. For a retargeted Red passage, use
the Motion Library's **Copy to Cascadeur** action instead. These launchers
never automatically paste into an artist scene or replace an existing character action
or open/save over a live native project. Their generated files start at Blender
frame 1 with original sample timing; no independent temporal scaling is applied.

## Storage and recovery

- Private Windows staging: `%LOCALAPPDATA%/GVHMR-WSL/staging` (~6.3 GB).
- Imported distro: `%LOCALAPPDATA%/GVHMR-WSL/ubuntu-24.04` after setup.
- Linux source/venv: `/home/kiha/apps/gvhmr`.
- Linux weights, body models and intermediate runs: `/home/kiha/.local/share/gvhmr`.
- Linux helper scripts: `/home/kiha/.local/lib/gvhmr-workflow`.
- Private local config: `local/gvhmr-config.json` with `outputRoot` and `blender`.
- This PC's output: private Drive project `Main/Motion Capture/GVHMR`.

The input is copied through a verified local Windows transfer cache, then Linux
ext4. Completed results are archived in Linux with input symlinks dereferenced,
extracted on the local NTFS transfer cache, then copied as ordinary files to
Drive. Streamed Drive does not support Windows tar's extended-path operations;
G: need not be mounted inside WSL. Heavy preprocessing stays on ext4.
Intermediate/transfer caches and failed runs are retained for recovery.

If inference completed but publication was interrupted, republish its Linux
run into a new output directory without repeating recovery:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/gvhmr/run-video.ps1 -ResumeRun 20261028-001550-cb64d7ab
```

Use the exact Linux run ID that has a `recovery.json`. Blender conversion and
verification run again; previous results are preserved.

This PC's ignored `local/gvhmr-config.json` is already prepared. On another
Windows checkout, create the same two-field file with that machine's paths:

```json
{
  "outputRoot": "G:/My Drive/Projects/000032-cfl-grant-1-red/Main/Motion Capture/GVHMR",
  "blender": "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"
}
```

`tools/gvhmr/versions.json` records official URLs, commits, sizes and SHA256s.
`stage.py --root <private-folder>` resumes public downloads and rejects bad
retained files. It needs Python 3.11+ and curl on the staging machine; that is a
preparation tool, not a new Windows Python installation. To recreate the source
bundle, clone the pinned upstream and run `git bundle create <stage>/gvhmr.bundle HEAD`.
The WSL MSI signature is checked again immediately before privileged use.

The Windows launchers and scripts are shared through Git. Installers, models,
account data, video, generated motion, native scenes and machine-local reports
remain private. The official model was downloaded from the user's signed-in
session after their registration/license step; no public substitute was used.
