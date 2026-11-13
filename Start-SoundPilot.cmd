@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "SoundPilot AI" ".venv\Scripts\pythonw.exe" desktop.py --demo %*
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" desktop.py --demo %*
) else (
  echo SoundPilot is not installed in this folder yet.
  echo Run Install-SoundPilot.cmd once, then open this launcher again.
  pause
  popd
  exit /b 1
)
popd
