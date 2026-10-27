@echo off
cd /d "%~dp0"
set "MOTION_NODE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
if exist "%MOTION_NODE%" (
  "%MOTION_NODE%" tools\launch-motion-library.mjs %*
) else (
  node tools\launch-motion-library.mjs %*
)
if errorlevel 1 pause
