@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" install_guard.py
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python install_guard.py
  ) else (
    py -3 install_guard.py
  )
)
if errorlevel 1 goto failed
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements-hearing.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import tkinter, numpy, sounddevice"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" selfcheck.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" install_desktop_shortcuts.py
echo Installation complete. Open your SoundPilot desktop shortcut or Start-SoundPilot-Test.cmd.
echo If shortcut creation was blocked, the Start commands still work.
pause
popd
exit /b 0
:failed
echo Installation stopped. Install a compatible Python 3 and review the error above. Existing workspace data was not deleted.
pause
popd
exit /b 1
