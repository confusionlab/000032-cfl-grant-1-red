@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\gvhmr\run-video.ps1" -Sample
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\gvhmr\run-video.ps1" -Video "%~1"
)
pause
