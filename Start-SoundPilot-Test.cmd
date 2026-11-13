@echo off
setlocal
if defined LOCALAPPDATA (
  call "%~dp0Start-SoundPilot.cmd" --port 8769 --state-dir "%LOCALAPPDATA%\SoundPilot-v09-test"
) else (
  call "%~dp0Start-SoundPilot.cmd" --port 8769 --state-dir "%USERPROFILE%\SoundPilot-v09-test"
)
