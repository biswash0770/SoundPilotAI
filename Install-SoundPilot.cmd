@echo off
setlocal
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements-hearing.txt
if errorlevel 1 goto failed
echo Installation complete. Open Start-SoundPilot.cmd to run locally.
pause
popd
exit /b 0
:failed
echo Installation stopped. Install a compatible Python 3 and review the error above. Existing workspace data was not deleted.
pause
popd
exit /b 1
