param(
  [ValidateRange(1024,65535)][int]$Port = 5173,
  [switch]$Preview,
  [switch]$Check
)
$ErrorActionPreference = 'Stop'
$rawStatus = & tailscale status --json
if ($LASTEXITCODE -ne 0) { throw 'Tailscale status failed.' }
$status = $rawStatus | ConvertFrom-Json
if ($status.BackendState -ne 'Running') { throw 'Connect Tailscale first.' }
$tailAddress = @($status.Self.TailscaleIPs | Where-Object { $_ -notmatch ':' })[0]
$tailHostname = ([string]$status.Self.DNSName).TrimEnd('.')
if (!$tailAddress -or !$tailHostname) { throw 'Missing Tailscale IPv4 address or hostname.' }
$url = "http://${tailHostname}:$Port/"
Write-Output "Phone / PC: $url"
Write-Output "IP fallback: http://${tailAddress}:$Port/"
Write-Output 'Listening on Tailscale only. Keep this process running while reviewing.'
if ($Check) { return }
if (!(Test-Path -LiteralPath 'package.json')) { throw 'Run this launcher from the Vite project directory.' }
$previousAllowedHosts = $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS
try {
  $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = if ($previousAllowedHosts) { "$previousAllowedHosts,$tailHostname" } else { $tailHostname }
  if ($Preview) { & pnpm exec vite preview --host $tailAddress --port $Port --strictPort }
  else { & pnpm exec vite --host $tailAddress --port $Port --strictPort }
  if ($LASTEXITCODE -ne 0) { throw "Vite exited with code $LASTEXITCODE" }
} finally {
  $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = $previousAllowedHosts
}
