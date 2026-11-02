param(
  [ValidateRange(1024,65535)][int]$Port = 5173,
  [switch]$Preview,
  [switch]$Check,
  [switch]$Https,
  [ValidateRange(1024,65535)][int]$HttpsPort = 8443,
  [switch]$Attach
)
$ErrorActionPreference = 'Stop'
if ($Attach -and !$Https) { throw 'Attach requires Https.' }
$rawStatus = & tailscale status --json
if ($LASTEXITCODE -ne 0) { throw 'Tailscale status failed.' }
$status = $rawStatus | ConvertFrom-Json
if ($status.BackendState -ne 'Running') { throw 'Connect Tailscale first.' }
$tailAddress = @($status.Self.TailscaleIPs | Where-Object { $_ -notmatch ':' })[0]
$tailHostname = ([string]$status.Self.DNSName).TrimEnd('.')
if (!$tailAddress -or !$tailHostname) { throw 'Missing Tailscale IPv4 address or hostname.' }
if ($Https) {
  if ($Port -eq $HttpsPort) { throw 'Use different backend and HTTPS ports.' }
  $url = "https://${tailHostname}:$HttpsPort/"
  Write-Output "Private Tailscale HTTPS: $url"
  Write-Output "PC localhost: http://127.0.0.1:$Port/"
  if ($Check) { return }
  if (!(Test-Path -LiteralPath 'package.json')) { throw 'Run this launcher from the Vite project directory.' }
  $target = "http://127.0.0.1:$Port"
  $rawServe = & tailscale serve status --json
  if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing Tailscale Serve configuration.' }
  $serve = $rawServe | ConvertFrom-Json
  $endpoint = "${tailHostname}:$HttpsPort"
  $web = if ($serve.Web) { $serve.Web.PSObject.Properties[$endpoint].Value } else { $null }
  $tcp = if ($serve.TCP) { $serve.TCP.PSObject.Properties[[string]$HttpsPort].Value } else { $null }
  $funnel = if ($serve.AllowFunnel) { $serve.AllowFunnel.PSObject.Properties[$endpoint].Value } else { $false }
  if ($funnel) { throw 'This port has public Funnel enabled. Choose a different private HTTPS port.' }
  if ($tcp -and (!$tcp.HTTPS -or !$web)) { throw 'This port already serves another TCP endpoint. Choose another HttpsPort.' }
  if ($web) {
    $handlers = @($web.Handlers.PSObject.Properties)
    if ($handlers.Count -ne 1 -or $handlers[0].Name -ne '/' -or $handlers[0].Value.Proxy -ne $target) {
      throw 'This HTTPS port already serves another application. Choose another HttpsPort.'
    }
  }
  if ($Attach) {
    # Never expose an unrelated process merely because it occupies this port.
    $expected = Get-Content -LiteralPath 'package.json' -Raw | ConvertFrom-Json
    $served = Invoke-WebRequest "$target/package.json" -UseBasicParsing -TimeoutSec 10
    if (($served.Content | ConvertFrom-Json).name -ne $expected.name) { throw 'The backend port belongs to a different project.' }
    $null = Invoke-WebRequest "$target/" -Headers @{ Host = $endpoint } -UseBasicParsing -TimeoutSec 10
  }
  & tailscale serve --bg "--https=$HttpsPort" $target
  if ($LASTEXITCODE -ne 0) { throw 'Tailscale Serve setup failed.' }
  Write-Output 'HTTPS proxy persists in Tailscale. Keep the PC awake and the app running; connect clients to the same tailnet.'
  if ($Attach) { return }
  $previousAllowedHosts = $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS
  try {
    $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = if ($previousAllowedHosts) { "$previousAllowedHosts,$tailHostname" } else { $tailHostname }
    if ($Preview) { & pnpm exec vite preview --host 127.0.0.1 --port $Port --strictPort }
    else { & pnpm exec vite --host 127.0.0.1 --port $Port --strictPort }
    if ($LASTEXITCODE -ne 0) { throw "Vite exited with code $LASTEXITCODE" }
  } finally {
    $env:__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = $previousAllowedHosts
  }
  return
}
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
