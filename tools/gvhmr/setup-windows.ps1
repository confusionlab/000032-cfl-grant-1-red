param(
    [switch]$EnableWindowsFeatures,
    [switch]$CheckOnly,
    [string]$StageRoot = (Join-Path $env:LOCALAPPDATA 'GVHMR-WSL/staging')
)
$ErrorActionPreference = 'Stop'
$versions = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'versions.json') -Raw | ConvertFrom-Json
$StageRoot = [IO.Path]::GetFullPath($StageRoot)
$stateRoot = Split-Path -Parent $StageRoot
$featureReceipt = Join-Path $stateRoot 'windows-features.json'
$ownerReceipt = Join-Path $stateRoot 'distro-owner.json'
$distro = $versions.distro
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
$elevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString('o')
$features = @(Get-CimInstance Win32_OptionalFeature | Where-Object {
    $_.Name -in @('VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux')
})
$missing = @($features | Where-Object InstallState -ne 1)

function Assert-Download($entry) {
    $file = Join-Path $StageRoot $entry.path
    if (-not (Test-Path -LiteralPath $file)) { throw "Missing staged download: $file. See docs/gvhmr-windows-wsl.md." }
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.sha256) {
        throw "Invalid SHA256: $file"
    }
    return $file
}
function Invoke-Wsl([string[]]$Arguments) {
    & wsl.exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "WSL operation failed (exit $LASTEXITCODE)." }
}
if ($CheckOnly) {
    [ordered]@{
        machine = $env:COMPUTERNAME; elevated = $elevated; lastBoot = $boot
        requiredWindowsFeatures = @($features | Select-Object Name, InstallState)
        staging = $StageRoot; stagedReceipts = (Test-Path -LiteralPath (Join-Path $StageRoot 'download-receipts.json'))
        distro = $distro; registeredByThisSetup = (Test-Path -LiteralPath $ownerReceipt)
        pending = @('Administrator consent to install WSL/enable features if disabled',
            'User-controlled restart if Windows requests it', 'SMPL-X registration and interactive authentication',
            'Run GPU check and the sample after those prerequisites')
    } | ConvertTo-Json -Depth 5
    exit 0
}
if ($EnableWindowsFeatures) {
    if (-not $elevated) { throw 'This stage needs Windows administrator consent.' }
    Start-Transcript -Path (Join-Path $stateRoot 'windows-prerequisites.log') -Append | Out-Null
    $restartNeeded = $false
    $msi = Assert-Download ($versions.downloads | Where-Object path -like '*.msi')
    $signature = Get-AuthenticodeSignature -LiteralPath $msi
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation,') {
        throw 'WSL installer must have a valid Microsoft signature.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $env:ProgramFiles 'WSL/wsl.exe'))) {
        $process = Start-Process -FilePath msiexec.exe -ArgumentList @('/i', ('"{0}"' -f $msi), '/qn', '/norestart',
            '/l*v', ('"{0}"' -f (Join-Path $stateRoot 'wsl-msi.log'))) -WindowStyle Hidden -Wait -PassThru
        if ($process.ExitCode -notin @(0, 3010)) { throw "WSL installer exited $($process.ExitCode); see wsl-msi.log." }
        $restartNeeded = $process.ExitCode -eq 3010
    }
    foreach ($feature in $missing) {
        $result = Enable-WindowsOptionalFeature -Online -FeatureName $feature.Name -All -NoRestart
        $result | Out-Host
        $restartNeeded = $restartNeeded -or [bool]$result.RestartNeeded
    }
    [ordered]@{ lastBoot = $boot; restartRequired = $restartNeeded; automaticRestart = $false } |
        ConvertTo-Json | Set-Content -LiteralPath $featureReceipt -Encoding UTF8
    if ($restartNeeded) { Write-Host 'Windows requires a restart. Save your work and restart yourself, then run Setup-GVHMR.cmd again.' }
    else { Write-Host 'Windows prerequisites prepared without a requested restart. Run Setup-GVHMR.cmd normally to configure Ubuntu.' }
    Stop-Transcript | Out-Null
    exit 0
}
if (Test-Path -LiteralPath $featureReceipt) {
    $receipt = Get-Content -LiteralPath $featureReceipt -Raw | ConvertFrom-Json
    if ($receipt.restartRequired -and $receipt.lastBoot -eq $boot) {
        Write-Host 'Windows must restart before Ubuntu setup. Save your work, restart, then run Setup-GVHMR.cmd again.'
        exit 2
    }
}
$wslInstalled = Test-Path -LiteralPath (Join-Path $env:ProgramFiles 'WSL/wsl.exe')
if ($missing.Count -or -not $wslInstalled) {
    if ($elevated) { throw 'Run this launcher normally so Ubuntu is registered to your everyday Windows account.' }
    Write-Host 'Windows will ask for administrator consent for WSL and its two required features. No automatic restart.'
    $process = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $PSCommandPath),
        '-EnableWindowsFeatures', '-StageRoot', ('"{0}"' -f $StageRoot)
    )
    if ($process.ExitCode -ne 0) { throw 'The administrator stage did not complete; see the Windows consent prompt or private log.' }
    $receipt = Get-Content -LiteralPath $featureReceipt -Raw | ConvertFrom-Json
    if ($receipt.restartRequired) {
        Write-Host 'Save your work, restart Windows, then run Setup-GVHMR.cmd again. This script will not restart the PC.'
        exit 2
    }
}
if ($elevated) { throw 'Run this launcher normally. Ubuntu must belong to your everyday Windows account.' }
# Never adopt an existing unrelated distribution or change another distro's settings.
$names = ((& wsl.exe --list --quiet) -join "`n").Replace("`0", '') -split "`n" | ForEach-Object Trim
if ($names -contains $distro) {
    if (-not (Test-Path -LiteralPath $ownerReceipt)) { throw 'A distribution with this name already exists without our ownership receipt. Stopping.' }
    $owner = Get-Content -LiteralPath $ownerReceipt -Raw | ConvertFrom-Json
} else {
    $image = Assert-Download ($versions.downloads | Where-Object path -like '*.wsl')
    $destination = Join-Path $stateRoot 'ubuntu-24.04'
    if (Test-Path -LiteralPath $destination) { throw "Preserving existing data at $destination; review it before importing." }
    Invoke-Wsl @('--import', $distro, $destination, $image, '--version', '2')
    $owner = [ordered]@{ id = [guid]::NewGuid().ToString(); distro = $distro; directory = $destination; windowsUser = $identity.Name }
    $owner | ConvertTo-Json | Set-Content -LiteralPath $ownerReceipt -Encoding UTF8
}
$sourceLinux = (& wsl.exe --distribution $distro --user root --exec wslpath -a -u $PSScriptRoot).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to map workflow source into Ubuntu.' }
$stageLinux = (& wsl.exe --distribution $distro --user root --exec wslpath -a -u $StageRoot).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to map staged downloads into Ubuntu.' }
Invoke-Wsl @('--distribution', $distro, '--user', 'root', '--exec', 'bash',
    "$sourceLinux/bootstrap-root.sh", $sourceLinux, $stageLinux, $owner.id)
Write-Host 'Ubuntu environment setup completed. Authenticate-GVHMR.cmd supplies your own SMPL-X login; GVHMR.cmd then runs the sample.'
