param([switch]$Install, [switch]$Remove, [switch]$LauncherOnly)
$ErrorActionPreference = 'Stop'
if ($Install -and $Remove) { throw 'Choose Install or Remove.' }
if ($LauncherOnly -and !$Install) { throw 'LauncherOnly requires Install.' }
$ruleName = 'Kiha-Tailnet-Development-TCP'
$helperPath = Join-Path $env:USERPROFILE '.local\bin\tailnet-dev.ps1'
if (!$Install -and !$Remove) {
  $rule = Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue
  [pscustomobject]@{ FirewallInstalled = [bool]($rule -and $rule.Enabled -eq 'True'); LauncherInstalled = (Test-Path -LiteralPath $helperPath) }
  return
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (!$LauncherOnly -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw 'Run this script once in PowerShell as Administrator. The firewall rule persists across restarts.'
}
if ($Remove) {
  Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  Write-Output 'Removed the tailnet development firewall rule. The launcher was retained.'
  return
}
if (!$LauncherOnly) {
$tailscale = Get-Command tailscale -ErrorAction Stop
$rawStatus = & $tailscale.Source status --json
if ($LASTEXITCODE -ne 0) { throw 'Tailscale status failed.' }
$status = $rawStatus | ConvertFrom-Json
if ($status.BackendState -ne 'Running') { throw 'Connect Tailscale first.' }
$tailAddresses = @($status.Self.TailscaleIPs)
$adapters = @(Get-NetIPAddress | Where-Object { $_.IPAddress -in $tailAddresses } | Select-Object -ExpandProperty InterfaceAlias -Unique)
if ($adapters.Count -ne 1) { throw 'Could not uniquely identify the connected Tailscale adapter.' }
# Only the Tailscale interface and Tailscale source ranges; no LAN/public rule.
# Unprivileged TCP ports cover development servers across projects and runtimes.
$parameters = @{
  DisplayName = 'Kiha: development servers from tailnet devices'
  Direction = 'Inbound'; Action = 'Allow'; Enabled = 'True'; Profile = 'Any'
  Protocol = 'TCP'; LocalPort = '1024-65535'; InterfaceAlias = $adapters[0]
  RemoteAddress = @('100.64.0.0/10', 'fd7a:115c:a1e0::/48')
}
if (Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue) {
  $displayName = $parameters.DisplayName
  $parameters.Remove('DisplayName')
  Set-NetFirewallRule -Name $ruleName -NewDisplayName $displayName @parameters | Out-Null
} else {
  New-NetFirewallRule -Name $ruleName @parameters | Out-Null
}
}
New-Item -ItemType Directory -Path (Split-Path $helperPath) -Force | Out-Null
$sourceHelper = Join-Path $PSScriptRoot 'Start-TailnetDev.ps1'
if (Test-Path -LiteralPath $helperPath) {
  $same = (Get-FileHash -LiteralPath $sourceHelper).Hash -eq (Get-FileHash -LiteralPath $helperPath).Hash
  if (!$same) { Copy-Item -LiteralPath $helperPath -Destination ($helperPath + '.' + (Get-Date -Format 'yyyyMMddHHmmss') + '.bak') }
}
Copy-Item -LiteralPath $sourceHelper -Destination $helperPath -Force
if (!$LauncherOnly) { Write-Output 'Installed the persistent tailnet development firewall rule.' }
Write-Output "Installed $helperPath"
Write-Output 'Run tailnet-dev.ps1 -Https from a Vite project for private HTTPS; the default HTTP mode listens directly on Tailscale.'
