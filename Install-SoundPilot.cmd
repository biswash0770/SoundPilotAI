@echo off
setlocal
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python install_windows.py
) else (
  py -3 install_windows.py
)
if errorlevel 1 goto failed
echo Installation finished. Use the new SoundPilot AI 0.9.2 desktop shortcuts.
pause
popd
exit /b 0
:failed
echo Installation stopped. Read the error above and the installation log if one was created.
echo Existing databases and older installations were not deleted. Python 3.12 with Tcl/Tk is recommended.
pause
popd
exit /b 1
