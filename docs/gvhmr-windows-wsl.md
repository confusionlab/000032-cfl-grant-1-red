# GVHMR on the Windows RTX 5090 workstation

**Status on 2026-10-27: Windows prerequisites installed; restart required.**
The Windows PC is reachable and its NVIDIA RTX 5090 driver works. WSL 3.0.3
(kernel 6.18.54.1-1, WSLg 1.0.79) is installed, and both VirtualMachinePlatform
and Microsoft-Windows-Subsystem-Linux are enabled. The agent used the existing
authenticated administrator SSH route through the Mac mini; the local agent
token itself was not elevated. The Microsoft MSI returned success, and Windows
reported a restart is required. No Windows restart was performed. Ubuntu and
the Linux Python environment await that restart. Consequently Linux GPU
acceleration and a real GVHMR sample video have **not** been verified.

All seven public downloads are complete and SHA256 verified: the WSL installer,
Ubuntu image, uv, and four inference checkpoints. The WSL MSI has a valid
Microsoft Corporation signature. A pinned upstream checkout and Git bundle are
also retained privately. PowerShell/Bash syntax checks, four converter tests,
independent Three.js BVH decoding and background Blender FBX round-trip checks
passed on a **synthetic format fixture**. The fixture is not video inference or
an SMPL-X body model. No live Blender scene, installed add-on, Cascadeur bridge
or artist animation was changed. Existing Windows Python/Node environments and
the NVIDIA display driver were preserved.

## When back at the PC

1. **Save your work and restart Windows.** The WSL/Windows feature installation
   is already complete on this PC. Then double-click **Setup-GVHMR.cmd normally**,
   without choosing "Run as administrator": Ubuntu must belong to your everyday Windows account.
   It imports a separate `GVHMR-Ubuntu-24.04` distro and installs the Linux stack.
   On a fresh PC, the same launcher first asks for administrator consent to
   install the staged WSL package/features and waits for a user-controlled restart.
2. Register/login at [SMPL-X](https://smpl-x.is.tue.mpg.de/), review its terms,
   then double-click **Authenticate-GVHMR.cmd**. Use the upstream terminal prompt
   for your own account; do not put the password in chat or command arguments.
   SMPL-X is required. The separate [SMPL](https://smpl.is.tue.mpg.de/) account is
   optional for this workflow: it renders the native SMPL-X surface instead.
   Skip SMPL when asked if you only have SMPL-X. Upstream stores credentials
   privately inside Linux with mode 0600. No account was created or terms accepted
   on your behalf.
3. Double-click **GVHMR.cmd** to run the bundled tennis sample, or drag an iPhone
   `.MOV`/`.MP4` onto **GVHMR.cmd** to process that video. The default assumes a
   fixed camera. Results go to the private output folder in the local config.

The setup can be re-run after the administrator/restart boundary. It preserves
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
repair. The installer verifies the upstream lock hash, keeps upstream source
unmodified, and records installed Python/Ubuntu packages, the source commit,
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

Each successful recovery saves original parameters and compares the BVH's
22-body-joint forward kinematics against a separate official SMPL-X forward
pass across **every frame**. A background factory-empty Blender then imports
the BVH, exports an FBX, reimports it, checks the frame count and compares every
joint/frame again. More than 1 mm difference stops the conversion. A failed
render leaves motion data intact and records the rendering problem.

Only a completed recovery and passed FBX checks create `completed.json`.
The current synthetic fixture passed with under `0.0005 mm` FBX position
difference, but that is not evidence that the gated real inference works.
Native Cascadeur import and character retargeting have not been tested for
GVHMR output yet.

## iPhone workflow

Record one person, with the full body visible, using the main 1x camera and a
fixed phone/tripod for the simplest starting point. Transfer the **original MOV**
via Drive, USB or AirDrop through the Mac; retaining its metadata lets ExifTool
read focal information. The fork normalizes orientation/frame rate to its
30 fps inference timeline. Optional calibration sidecars named
`<video>.intrinsics.json` or `.intrinsics.npz` are copied alongside it. See the
[camera metadata guide](https://github.com/ryanrudes/gvhmr/blob/e3876097a9c4d9c1758d058d9e70c64f0cdba4c4/docs/CAMERA_METADATA.md).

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

Open `motion.blend` directly in Blender, or import `motion.fbx` into a **new**
Cascadeur scene. The source skeleton is separate from the project's Red/Black
rigs; retarget to the desired character before using its existing scene's
animation workflow. These launchers never replace an existing character action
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
ext4. Completed results copy back through `\\wsl.localhost\GVHMR-Ubuntu-24.04\...`
to Windows Drive. This avoids assuming streamed Drive's G: is mounted inside
WSL, and keeps heavy preprocessing on ext4. Intermediate/transfer caches are
retained for recovery, not silently deleted.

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
remain private. SMPL-X registration/download is deliberately left to the user;
no public copy or substitute body model is used to bypass that requirement.
