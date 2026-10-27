param(
    [string]$Video,
    [switch]$Sample,
    [switch]$Authenticate,
    [switch]$Doctor,
    [ValidateSet('static', 'simplevo')][string]$Camera = 'static',
    [switch]$NoRender
)
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$configFile = Join-Path $repo 'local/gvhmr-config.json'
if (-not (Test-Path -LiteralPath $configFile)) { throw 'Missing local/gvhmr-config.json; see docs/gvhmr-windows-wsl.md.' }
$config = Get-Content -LiteralPath $configFile -Raw | ConvertFrom-Json
$versions = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'versions.json') -Raw | ConvertFrom-Json
$distro = $versions.distro
$ownerFile = Join-Path $env:LOCALAPPDATA 'GVHMR-WSL/distro-owner.json'
if (-not (Test-Path -LiteralPath $ownerFile)) { throw 'Run Setup-GVHMR.cmd first. WSL/Ubuntu is not yet configured by this workflow.' }
$python = '/home/kiha/apps/gvhmr/.venv/bin/python'
$cli = '/home/kiha/apps/gvhmr/.venv/bin/gvhmr'
$workflow = '/home/kiha/.local/lib/gvhmr-workflow'
$wslBase = @('--distribution', $distro, '--user', 'kiha', '--cd', '/home/kiha/apps/gvhmr', '--exec')
function Invoke-Wsl([string[]]$Arguments) {
    & wsl.exe @wslBase @Arguments
    if ($LASTEXITCODE -ne 0) { throw "GVHMR Ubuntu operation failed (exit $LASTEXITCODE). See the error above." }
}
if ($Authenticate) {
    # Interactive upstream prompt; no passwords in command arguments, chat, or Windows logs.
    Invoke-Wsl @($cli, 'auth', 'smpl')
    exit 0
}
if ($Doctor) {
    Invoke-Wsl @($python, "$workflow/gpu_check.py", '--output', '/home/kiha/.local/share/gvhmr/gpu-check.json')
    Invoke-Wsl @($cli, 'info')
    exit 0
}
if (-not $Sample -and -not $Video) { throw 'Supply -Video <file.mov>, or -Sample for the bundled tennis clip.' }
if ($Sample -and $Video) { throw 'Choose a sample or your own video, not both.' }
if (-not (Test-Path -LiteralPath $config.blender)) { throw 'The configured Blender executable is unavailable.' }
$job = Join-Path $config.outputRoot ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $job | Out-Null
# Streamed Drive G: paths are not mounted by default in WSL. Large intermediate
# files stay in Linux ext4; only completed results are copied to private Drive.
$runId = Split-Path -Leaf $job
$workLinux = "/home/kiha/.local/share/gvhmr/runs/$runId"
if ($Sample) {
    $videoLinux = '/home/kiha/apps/gvhmr/docs/example_video/tennis.mp4'
} else {
    $Video = (Resolve-Path -LiteralPath $Video).Path
    if ([IO.Path]::GetExtension($Video).ToLowerInvariant() -notin @('.mov', '.mp4', '.m4v')) { throw 'Use an iPhone MOV/MP4 or another supported video file.' }
    # Transfer via the Windows filesystem, which also works for streamed Drive files.
    $transfer = Join-Path $env:LOCALAPPDATA "GVHMR-WSL/transfers/$runId"
    New-Item -ItemType Directory -Path $transfer -Force | Out-Null
    $copy = Join-Path $transfer ([IO.Path]::GetFileName($Video))
    Copy-Item -LiteralPath $Video -Destination $copy
    $sourceHash = (Get-FileHash -LiteralPath $Video -Algorithm SHA256).Hash
    if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash -ne $sourceHash) { throw 'Video copy verification failed.' }
    foreach ($suffix in @('.intrinsics.json', '.intrinsics.npz')) {
        $sidecar = [IO.Path]::ChangeExtension($Video, $suffix)
        if (Test-Path -LiteralPath $sidecar) { Copy-Item -LiteralPath $sidecar -Destination ([IO.Path]::ChangeExtension($copy, $suffix)) }
    }
    $videoLinux = (& wsl.exe @wslBase wslpath -a -u $copy).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Unable to map the staged input video.' }
}
$arguments = @($python, "$workflow/recover.py", '--video', $videoLinux, '--output', $workLinux, '--camera', $Camera)
if ($NoRender) { $arguments += '--no-render' }
Invoke-Wsl $arguments
# WSL's Linux UNC share is reachable by Windows even when the Drive letter is
# unavailable in Linux. No drvfs remounts or global WSL settings are introduced.
$linuxShare = "\\wsl.localhost\$distro\home\kiha\.local\share\gvhmr\runs\$runId"
Copy-Item -LiteralPath $linuxShare -Destination (Join-Path $job 'recovery') -Recurse
$exportDir = Join-Path $job 'recovery/exports'
& $config.blender --background --factory-startup --python-exit-code 1 --python (Join-Path $PSScriptRoot 'bvh-to-fbx.py') -- $exportDir
if ($LASTEXITCODE -ne 0) { throw 'The recovered motion is saved, but Blender conversion did not pass; see the output above.' }
$completion = [ordered]@{ status = 'completed'; camera = $Camera; sample = [bool]$Sample; directory = $job
    sourcePreserved = $true; fbx = (Join-Path $exportDir 'motion.fbx'); blender = (Join-Path $exportDir 'motion.blend')
    nativeCascadeurSceneModified = $false }
$completion | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $job 'completed.json') -Encoding UTF8
Write-Host "Completed: $exportDir"
Write-Host 'Open motion.blend in Blender, or import motion.fbx into a new Cascadeur scene. Original videos and previous projects are preserved.'
