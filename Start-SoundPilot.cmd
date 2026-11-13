@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" launcher.py --demo %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python launcher.py --demo %*
  ) else (
    py -3 launcher.py --demo %*
  )
)
if errorlevel 1 (
  echo.
  echo SoundPilot could not start. Read the error above. For first-time setup run Install-SoundPilot.cmd.
  pause
)
popd
