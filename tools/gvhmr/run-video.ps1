param(
    [string]$Video,
    [switch]$Sample,
    [switch]$Authenticate,
    [switch]$Doctor,
    [string]$ResumeRun,
    [ValidateRange(0.1,1000)][Nullable[double]]$FocalMm,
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
    Invoke-Wsl @($python, "$workflow/auth_status.py")
    exit 0
}
if ($Doctor) {
    Invoke-Wsl @($python, "$workflow/gpu_check.py", '--output', '/home/kiha/.local/share/gvhmr/gpu-check.json')
    Invoke-Wsl @($cli, 'info')
    exit 0
}
if (-not $ResumeRun -and -not $Sample -and -not $Video) { throw 'Supply -Video <file.mov>, -Sample, or -ResumeRun <id>.' }
if (($Sample -and $Video) -or ($ResumeRun -and ($Sample -or $Video))) { throw 'Choose a sample, a video, or a recovered run.' }
if ($ResumeRun -and $ResumeRun -notmatch '^\d{8}-\d{6}-[a-f0-9]{8}$') { throw 'Use the exact completed Linux run ID.' }
if ($ResumeRun -and $null -ne $FocalMm) { throw 'Changing focal length requires a new recovery, not -ResumeRun.' }
if (-not (Test-Path -LiteralPath $config.blender)) { throw 'The configured Blender executable is unavailable.' }
$job = Join-Path $config.outputRoot ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $job | Out-Null
# Streamed Drive G: paths are not mounted by default in WSL. Large intermediate
# files stay in Linux ext4; only completed results are copied to private Drive.
$publicationId = Split-Path -Leaf $job
$runId = if ($ResumeRun) { $ResumeRun } else { $publicationId }
$workLinux = "/home/kiha/.local/share/gvhmr/runs/$runId"
if ($ResumeRun) {
    Invoke-Wsl @('test', '-s', "$workLinux/recovery.json")
} elseif ($Sample) {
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
if (-not $ResumeRun) {
    $arguments = @($python, "$workflow/recover.py", '--video', $videoLinux, '--output', $workLinux, '--camera', $Camera)
    if ($null -ne $FocalMm) { $arguments += @('--f-mm', $FocalMm.ToString([Globalization.CultureInfo]::InvariantCulture)) }
    if ($NoRender) { $arguments += '--no-render' }
    Invoke-Wsl $arguments
}
# The upstream input is a Linux absolute symlink. Dereference it inside Linux:
# copying the UNC tree directly leaves an unreadable link on Windows/Drive.
$bundleDir = Join-Path $env:LOCALAPPDATA "GVHMR-WSL/transfers/$publicationId"
New-Item -ItemType Directory -Path $bundleDir -Force | Out-Null
$bundle = Join-Path $bundleDir 'recovery.tar.gz'
$bundleLinux = (& wsl.exe @wslBase wslpath -a -u $bundle).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to map the local transfer archive.' }
Invoke-Wsl @('tar', '--dereference', '--hard-dereference', '--create', '--gzip', '--file', $bundleLinux, '--directory', $workLinux, '.')
$localRecovery = Join-Path $bundleDir 'recovery'
New-Item -ItemType Directory -Path $localRecovery | Out-Null
& tar.exe --extract --gzip --file $bundle --directory $localRecovery
if ($LASTEXITCODE -ne 0) { throw 'Recovered data is retained in Linux; extracting the Windows transfer archive failed.' }
# Windows tar's extended-path operations are not supported by streamed Drive.
# Extract on NTFS, then copy regular files through the Windows Drive provider.
Copy-Item -LiteralPath $localRecovery -Destination (Join-Path $job 'recovery') -Recurse
$exportDir = Join-Path $job 'recovery/exports'
& $config.blender --background --factory-startup --python-exit-code 1 --python (Join-Path $PSScriptRoot 'bvh-to-fbx.py') -- $exportDir
if ($LASTEXITCODE -ne 0) { throw 'The recovered motion is saved, but Blender conversion did not pass; see the output above.' }
$recovered = Get-Content -LiteralPath (Join-Path $job 'recovery/recovery.json') -Raw | ConvertFrom-Json
$completion = [ordered]@{ status = 'completed'; camera = $recovered.camera; requestedSample = [bool]$Sample; directory = $job
    focalMm35Equivalent = $recovered.focalMm35Equivalent
    sourceRun = $runId; resumed = [bool]$ResumeRun; sourceVideo = $recovered.sourceVideo
    sourcePreserved = $true; fbx = (Join-Path $exportDir 'motion.fbx'); blender = (Join-Path $exportDir 'motion.blend')
    nativeCascadeurSceneModified = $false }
$completion | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $job 'completed.json') -Encoding UTF8
Write-Host "Completed: $exportDir"
$libraryConfig = Join-Path $repo 'local/mocap-config.json'
if (Test-Path -LiteralPath $libraryConfig) {
    # Use the same Red preview/range/native clipboard path as DanceDB/Mixamo.
    # Registration failure must not discard the completed source recovery.
    try {
        $registrationText = & node (Join-Path $repo 'tools/import-gvhmr.mjs') --run $job
        if ($LASTEXITCODE -ne 0) { throw 'Motion Library registration failed; see the error above.' }
        $registration = $registrationText -join "`n" | ConvertFrom-Json
        $completion['libraryId'] = $registration.id
        $completion['libraryUrl'] = $registration.url
        $completion | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $job 'completed.json') -Encoding UTF8
        Write-Host "Added to Motion Library: $($registration.url)"
        Write-Host 'Refresh the library, choose GVHMR under All sources, mark a range, and use Copy to Cascadeur.'
    } catch {
        Write-Warning "Motion is saved, but library registration is pending: $_"
        Write-Host "Retry: node tools/import-gvhmr.mjs --run `"$job`""
    }
} else {
    Write-Host 'Open motion.blend in Blender, or import motion.fbx into a new Cascadeur scene. Configure Motion Library to enable Red preview and Copy to Cascadeur.'
}
