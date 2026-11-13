"""Native Windows acceptance tests. Skipped on other platforms; never counted as Windows proof there."""
import multiprocessing
import os
from pathlib import Path
import subprocess
import time
import pytest

pytestmark=pytest.mark.skipif(os.name!='nt',reason='Requires actual Windows; Linux tests do not establish native Windows verification')


def hold_lock(directory,ready):
    from launcher import launch_lock
    with launch_lock(directory):ready.set();time.sleep(30)


def test_windows_demo_backend_selfcheck():
    from selfcheck import run_selfcheck
    report=run_selfcheck();assert report['passed'] and report['backend_lifecycle_platform_tested']=='Windows'
    assert not report['native_gui_tested'] and not report['physical_writes_enabled']


def test_windows_msvcrt_lock_releases_after_owned_process_crash(tmp_path):
    from launcher import launch_lock
    context=multiprocessing.get_context('spawn');ready=context.Event();process=context.Process(target=hold_lock,args=(str(tmp_path),ready));process.start()
    try:
        assert ready.wait(10)
        with pytest.raises(RuntimeError):
            with launch_lock(tmp_path,timeout=.2):pass
    finally:process.terminate();process.join(timeout=5)
    with launch_lock(tmp_path,timeout=2):pass


def test_windows_shortcut_creation_handles_spaces_without_touching_real_desktop(tmp_path):
    from install_desktop_shortcuts import SCRIPT
    root=tmp_path/'App folder with spaces';python=root/'.venv'/'Scripts'/'pythonw.exe';python.parent.mkdir(parents=True);python.write_bytes(b'placeholder shortcut target, never executed')
    desktop=tmp_path/'Test Desktop';desktop.mkdir()
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SCRIPT],env=dict(os.environ,SOUNDPILOT_SHORTCUT_ROOT=str(root),SOUNDPILOT_SHORTCUT_TEST_DESKTOP=str(desktop)),capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    assert (desktop/'SoundPilot AI 0.9.1 - Safe Demo.lnk').exists()
    read=r"$s=New-Object -ComObject WScript.Shell; $l=$s.CreateShortcut((Join-Path $env:SOUNDPILOT_SHORTCUT_TEST_DESKTOP 'SoundPilot AI 0.9.1 - Safe Demo.lnk')); @{target=$l.TargetPath; args=$l.Arguments; cwd=$l.WorkingDirectory}|ConvertTo-Json"
    r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',read],env=dict(os.environ,SOUNDPILOT_SHORTCUT_TEST_DESKTOP=str(desktop)),capture_output=True,text=True,timeout=15)
    import json
    obj=json.loads(r.stdout);assert Path(obj['target'])==python and '--port 8769' in obj['args'] and 'desktop.py"' in obj['args']
