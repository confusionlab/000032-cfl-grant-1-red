param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectDirectory = $PSScriptRoot
$runtimeDirectory = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin'
$nodeExecutable = Join-Path $runtimeDirectory 'node.exe'
if (!(Test-Path -LiteralPath $nodeExecutable)) { $nodeExecutable = (Get-Command node -ErrorAction Stop).Source }
$viteEntry = Join-Path $projectDirectory 'node_modules\vite\bin\vite.js'
if (!(Test-Path -LiteralPath $viteEntry)) { throw 'Install dependencies with pnpm install first. See README.md.' }
$url = 'http://127.0.0.1:5173/'
$alreadyRunning = $false
try { $page = Invoke-WebRequest -Uri $url -TimeoutSec 2; $alreadyRunning = $page.Content.Contains('Custom Paint') } catch {}
if (!$alreadyRunning) {
  $logDirectory = Join-Path $projectDirectory 'local'
  New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
  Start-Process -FilePath $nodeExecutable -ArgumentList @('"'+$viteEntry+'"','--host','127.0.0.1','--port','5173','--strictPort') -WorkingDirectory $projectDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory 'server.log') -RedirectStandardError (Join-Path $logDirectory 'server-error.log')
}
$videoPort = 5176
$videoReady = $false
try { $videoState = Invoke-RestMethod -Uri "http://127.0.0.1:$videoPort/status" -TimeoutSec 2; $videoReady = $null -ne $videoState.status } catch {}
if (!$videoReady) {
  $pythonExecutable = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
  if (!(Test-Path -LiteralPath $pythonExecutable)) { $pythonExecutable = (Get-Command python -ErrorAction Stop).Source }
  $videoScript = Join-Path $projectDirectory 'tools\capture_video.py'
  $videoLogDirectory = Join-Path $projectDirectory 'local'
  New-Item -ItemType Directory -Path $videoLogDirectory -Force | Out-Null
  Start-Process -FilePath $pythonExecutable -ArgumentList @('"'+$videoScript+'"','--root','local/original-demo/video','--port',"$videoPort") -WorkingDirectory $projectDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $videoLogDirectory 'original-video-server.log') -RedirectStandardError (Join-Path $videoLogDirectory 'original-video-server-error.log')
}
if (!$NoBrowser) { Start-Process $url }
Write-Output "Custom Paint: $url"
